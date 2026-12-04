import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.harness import ci_matrix
from lib.io import read_jsonl, read_yaml, write_json
from lib.paths import CONTRACTS, FIXTURES, RESULTS, SCHEMAS


def run(out):
    """Nhận thư mục đích cho JUnit và JSON parity.
    Trả danh sách kết quả DCC và core theo ca, đồng thời ghi out/dcc_parity.json dạng
    {"cases": [{"case", "core", "breaking_exit", "ci_exit", ...}], "explanation": "..."}.
    Báo lỗi rõ nếu thiếu CLI. Ghi kết quả CLI kể cả khi phát hiện breaking.
    Ghi 3 ca đối chiếu cho 1 minor và 2 major.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s38–s44.
    """
    uv = shutil.which("uv")
    dcc = shutil.which("datacontract")
    if uv:
        command = [uv, "tool", "run", "--python", "3.12", "--from",
                   "datacontract-cli[duckdb]==1.2.12", "datacontract"]
    elif dcc:
        command = [dcc]
    else:
        raise RuntimeError("Cần uv hoặc datacontract-cli 1.2.12 có adapter DuckDB để chạy S2")

    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run([*command, "--version"], capture_output=True, text=True, encoding="utf-8")
    if probe.returncode != 0:
        raise RuntimeError(f"Không khởi động được datacontract-cli: {probe.stderr.strip() or probe.stdout.strip()}")

    fixture = FIXTURES / "cp3"
    rows = read_jsonl(fixture / "orders_v2.jsonl")
    base = CONTRACTS / "orders.odcs.yaml"
    cases = []
    with TemporaryDirectory(dir=out) as temporary:
        work = Path(temporary)
        core = ci_matrix(work)
        database = work / "orders.duckdb"
        with duckdb.connect(str(database), config={"storage_compatibility_version": "v1.4.0"}) as con:
            con.execute("""
                CREATE TABLE orders (
                    order_id VARCHAR, customer_id VARCHAR, order_status VARCHAR,
                    amount_vnd INTEGER, currency VARCHAR
                )
            """)
            con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", [
                (row["order_id"], row["customer_id"], row["order_status"],
                 row["amount_vnd"], row["currency"])
                for row in rows
            ])

        for case, result in core.items():
            variant = "minor_rename" if case == "minor_rename" else "major"
            proposed = fixture / f"{variant}.odcs.yaml"
            breaking = subprocess.run([*command, "breaking", str(base), str(proposed)], cwd=work)

            contract = read_yaml(proposed)
            for server in contract["servers"]:
                if server["server"] == "lab":
                    server["database"] = database.as_posix()
            local_contract = work / f"{case}.odcs.yaml"
            local_contract.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
            junit = work / f"{case}.xml"
            ci = subprocess.run([
                *command, "ci", str(local_contract), "--server", "lab",
                "--json-schema", str(SCHEMAS / "odcs-3.2.0.json"),
                "--output-format", "junit", "--output", str(junit),
            ], cwd=work)
            if not junit.is_file():
                raise RuntimeError(f"DCC không tạo JUnit cho {case} (exit {ci.returncode})")
            junit.replace(out / junit.name)
            cases.append({
                "case": case, "core": result.decision, "core_reason": result.reason,
                "breaking_exit": breaking.returncode, "ci_exit": ci.returncode,
                "junit": junit.name,
            })

    write_json(out / "dcc_parity.json", {
        "cases": cases,
        "explanation": (
            "DCC breaking đánh giá tương thích cấu trúc giữa hai phiên bản. "
            "DCC ci xác thực dữ liệu mẫu với hợp đồng đề xuất. "
            "Cổng CP3 còn kiểm tra mức tăng phiên bản, phê duyệt consumer gắn với SHA-256 "
            "và migration, nên có thể chặn một ứng viên dù dữ liệu mẫu qua DCC ci."
        ),
    })
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy so chéo datacontract-cli")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch")
    run(parser.parse_args().out)
