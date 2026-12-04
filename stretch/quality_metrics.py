"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana).

Job batch không sống đủ lâu để Prometheus scrape, nên mẫu chuẩn là đẩy lên Pushgateway
rồi Prometheus scrape Pushgateway với honor_labels: true. Bài này viết định dạng text exposition
bằng tay để hiểu nó; khi làm thật có thể dùng prometheus-client (CollectorRegistry + push_to_gateway).
"""

from http.client import HTTPConnection, HTTPSConnection
from math import isfinite
from urllib.parse import quote, urlsplit

from lib.clock import parse_utc

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Nhận kết quả luật [{"rule_id", "dimension", "pass_rate" (0–100 hoặc None), "eligible_count"}],
    hành động của batch (PASS/WARN/QUARANTINE/HOLD) và mốc kết thúc UTC "...Z".
    Trả văn bản text exposition 0.0.4, mỗi họ metric có dòng # HELP và # TYPE gauge:
    - n20_quality_rule_pass_ratio{dimension,rule_id}: pass_rate / 100, làm tròn 4 chữ số.
      Luật có pass_rate None (không có hàng đủ điều kiện) thì bỏ qua, không phát NaN.
    - n20_quality_rule_eligible_rows{dimension,rule_id}: eligible_count (mọi luật).
    - n20_quality_batch_action_level: theo ACTION_LEVEL.
    - n20_quality_last_success_timestamp_seconds: epoch giây của finished_at, chỉ khi batch PASS hoặc WARN.
    Nhãn sắp theo tên; giá trị nhãn thoát \\ thành \\\\, " thành \\" và xuống dòng thành \\n.
    Mẫu trong cùng họ sắp theo rule_id. Văn bản kết thúc bằng một ký tự xuống dòng.
    """
    level = ACTION_LEVEL[batch_action]
    timestamp = parse_utc(finished_at).timestamp()
    ratios, counts = [], []
    for rule in sorted(rules, key=lambda item: item["rule_id"]):
        dimension = _escape_label(rule["dimension"])
        rule_id = _escape_label(rule["rule_id"])
        labels = f'{{dimension="{dimension}",rule_id="{rule_id}"}}'
        rate = rule["pass_rate"]
        if rate is not None:
            if not isfinite(rate) or not 0 <= rate <= 100:
                raise ValueError("pass_rate phải là phần trăm hữu hạn từ 0 đến 100")
            ratios.append(f"{labels} {rate / 100:.4f}")
        counts.append(f'{labels} {rule["eligible_count"]}')

    families = [
        ("rule_pass_ratio", "Fraction of eligible rows passing the rule.", ratios),
        ("rule_eligible_rows", "Number of rows eligible for the rule.", counts),
        ("batch_action_level", "Severity of the batch action.", [f" {level}"]),
    ]
    if batch_action in {"PASS", "WARN"}:
        families.append(("last_success_timestamp_seconds",
                         "Unix timestamp of the last successful batch.", [f" {timestamp}"]))

    lines = []
    for suffix, description, samples in families:
        name = f"n20_quality_{suffix}"
        lines.extend((f"# HELP {name} {description}", f"# TYPE {name} gauge"))
        lines.extend(f"{name}{sample}" for sample in samples)
    return "\n".join(lines) + "\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Tùy chọn, cần Pushgateway (compose profile obs). Gửi PUT {gateway_url}/metrics/job/{job}
    với Content-Type "text/plain; version=0.0.4". Trả mã HTTP. Chỉ chạy với địa chỉ 127.0.0.1.
    """
    url = urlsplit(gateway_url)
    if (url.hostname != "127.0.0.1" or url.scheme not in {"http", "https"}
            or url.username is not None or url.query or url.fragment):
        raise ValueError("Pushgateway phải dùng URL HTTP(S) tại 127.0.0.1")

    connection_type = HTTPSConnection if url.scheme == "https" else HTTPConnection
    connection = connection_type(url.hostname, url.port, timeout=15)
    path = f"{url.path.rstrip('/')}/metrics/job/{quote(job, safe='')}"
    try:
        connection.request(
            "PUT", path, body=text.encode("utf-8"),
            headers={"Content-Type": "text/plain; version=0.0.4"},
        )
        return connection.getresponse().status
    finally:
        connection.close()
