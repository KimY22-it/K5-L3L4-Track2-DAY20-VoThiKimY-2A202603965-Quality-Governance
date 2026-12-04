import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out = Path(out)
    fields = ("order_id", "customer_id", "status", "amount_vnd", "currency")
    samples = []
    for receipt in read_jsonl(DATA / "integration/order_events.jsonl")[:50]:
        after = receipt.get("after") if isinstance(receipt, dict) else None
        if isinstance(after, dict):
            samples.append({field: type(after[field]).__name__ for field in fields if field in after})

    messages = [
        {"role": "system", "content": (
            "Trả về một tài liệu YAML ODCS v3.2.0 cho bản nháp orders, "
            "gồm apiVersion, kind: DataContract, id, version và schema. "
            "Schema là danh sách có một mục name: orders với properties, "
            "mỗi cột gồm name và logicalType cùng required, primaryKey, "
            "enum dạng danh sách {value: ...} hoặc classification khi có căn cứ. "
            "Thêm đề xuất nhãn cho cột phone. Dữ liệu mẫu chỉ mô tả kiểu đã quan sát, "
            "mọi ràng buộc suy ra đều cần được người quản trị rà soát."
        )},
        {"role": "user", "content": "Kiểu dữ liệu quan sát theo lần nhận:\n" + canonical(samples)},
    ]
    reply = draft(messages, out).strip()
    fence = re.fullmatch(r"```(?:yaml|yml)?[ \t]*\r?\n(.*?)\r?\n```", reply, re.DOTALL | re.IGNORECASE)
    if fence:
        reply = fence.group(1)
    write_text(out / "draft.odcs.yaml", reply + "\n")

    orders = load_contract(CONTRACTS / "orders.odcs.yaml")
    customers = load_contract(CONTRACTS / "customers.odcs.yaml")
    try:
        document = yaml.safe_load(reply)
        if (document["kind"] != "DataContract" or document["apiVersion"] != "v3.2.0"
                or not isinstance(document["id"], str) or not isinstance(document["version"], str)):
            raise ValueError("Sai cấu trúc tài liệu ODCS")
        schema = document["schema"]
        if not isinstance(schema, list) or len(schema) != 1 or schema[0]["name"] != "orders":
            raise ValueError("Cần một schema orders")
        properties = schema[0]["properties"]
        if (not isinstance(properties, list) or not properties
                or any(not isinstance(column["name"], str) or not isinstance(column["logicalType"], str)
                       for column in properties)
                or len({column["name"] for column in properties}) != len(properties)):
            raise ValueError("Danh sách cột không hợp lệ")
        issues = review(document, orders, customers)
    except (yaml.YAMLError, TypeError, ValueError, KeyError, AttributeError):
        issues = ["INVALID_DRAFT"]

    write_json(out / "draft_review.json", {"issues": issues, "sample_count": len(samples)})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
