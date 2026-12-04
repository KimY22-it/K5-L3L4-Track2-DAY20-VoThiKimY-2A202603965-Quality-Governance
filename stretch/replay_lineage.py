import argparse
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.io import canonical, read_jsonl, write_json
from lib.paths import RESULTS
from lib.runevent import NAMESPACE, validate


def replay(events, url, out):
    """Nhận đường dẫn JSONL, địa chỉ API và tệp JSON kết quả.
    Trả danh sách mã HTTP đã nhận (theo thứ tự event) và ghi kèm danh sách job vào tệp out.
    Xác thực schema mỗi event trước khi gửi. Phân biệt lỗi HTTP với mã 200 hoặc 201.
    Ca full gửi 8 event. Run A nhận 8 mã HTTP 201.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch7 s75–s82.
    """
    endpoint = urlsplit(url)
    path = endpoint.path.rstrip("/")
    if endpoint.scheme not in {"http", "https"} or not endpoint.netloc or not path.endswith("/lineage"):
        raise ValueError("Địa chỉ Marquez phải là URL HTTP(S) tới endpoint /lineage")
    api = endpoint._replace(path=path.removesuffix("/lineage"), query="", fragment="").geturl()

    batch = read_jsonl(events)
    if not batch:
        raise ValueError("Tệp JSONL không có RunEvent")
    for event in batch:
        validate(event)

    codes = []
    for event in batch:
        run_id = event["run"]["runId"]
        request = Request(url, canonical(event).encode("utf-8"),
                          {"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=15) as response:
                status = response.status
        except HTTPError as error:
            raise RuntimeError(f"Marquez trả HTTP {error.code} cho run {run_id}") from error
        except URLError as error:
            raise RuntimeError(f"Không kết nối được Marquez để gửi run {run_id}: {error.reason}") from error
        if status not in (200, 201):
            raise RuntimeError(f"Marquez trả HTTP {status} cho run {run_id}, cần 200 hoặc 201")
        codes.append(status)

    namespace = quote(NAMESPACE, safe="")
    with urlopen(f"{api}/namespaces/{namespace}/jobs", timeout=15) as response:
        jobs = sorted(job["name"] for job in json.load(response)["jobs"])

    expected_runs = {
        event["run"]["runId"] for event in batch
        if event["eventType"] == "COMPLETE"
        and (event["job"]["namespace"], event["job"]["name"]) == (NAMESPACE, "normalize_orders")
    }
    matched_runs = []
    if expected_runs:
        runs_url = f"{api}/namespaces/{namespace}/jobs/normalize_orders/runs"
        with urlopen(runs_url, timeout=15) as response:
            actual_runs = {run["id"] for run in json.load(response)["runs"]}
        matched_runs = sorted(expected_runs & actual_runs)
        if expected_runs - actual_runs:
            raise RuntimeError("Marquez chưa trả đủ run ID normalize_orders từ JSONL")

    write_json(out, {"http_codes": codes, "jobs": jobs, "normalize_orders_run_ids": matched_runs})
    return codes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phát lại RunEvent vào Marquez")
    parser.add_argument("--events", type=Path, default=RESULTS / "lineage/full/events.jsonl")
    port = int(os.environ.get("LAB_PORT_BASE", 29200)) + 1
    base = os.environ.get("LAB_MARQUEZ_URL") or f"http://127.0.0.1:{port}"
    parser.add_argument("--url", default=f"{base.rstrip('/')}/api/v1/lineage")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/marquez_jobs.json")
    args = parser.parse_args()
    replay(args.events, args.url, args.out)
