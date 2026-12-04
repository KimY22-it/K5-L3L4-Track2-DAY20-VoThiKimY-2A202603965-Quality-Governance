from datetime import timedelta

from lib.clock import parse_utc, utc


def validate_raci(change_raci: dict) -> dict:
    """Nhận {vai_trò: "A"|"R"|"C"|"I"}. Trả {"valid": bool, "accountable": tên vai trò A hoặc None}.
    Hợp lệ khi có đúng một A và ít nhất một R.
    """
    accountable = [role for role, assignment in change_raci.items() if assignment == "A"]
    assignments = change_raci.values()
    valid = (len(accountable) == 1 and "R" in assignments
             and all(assignment in ("A", "R", "C", "I") for assignment in assignments))
    return {"valid": valid, "accountable": accountable[0] if valid else None}


def escalation_decision(incident: dict, charter: dict) -> dict:
    """Áp charter cho một sự cố. Trả dict gồm:
    incident_id; decider và exception_approver theo severity; respond_by = detected_at + respond_minutes
    (ISO UTC, hậu tố Z); notify = id consumer đọc ít nhất một cột bị ảnh hưởng, sắp theo id;
    consulted = các vai trò "C" trong change_raci, sắp theo tên;
    evidence = ["results/gate.json", "results/ci/summary.json", "results/lineage/full/events.jsonl"].
    Severity không có trong charter thì báo ValueError.

    Khi bị kẹt, xem Track 5 Ngày 2 (charter) và Ngày 5 (leo thang).
    """
    severity = incident["severity"]
    rule = next((entry for entry in charter["escalation"] if entry["severity"] == severity), None)
    if rule is None:
        raise ValueError(f"Charter không có quy tắc cho severity {severity}")

    affected_columns = set(incident["columns"])
    deadline = parse_utc(incident["detected_at"]) + timedelta(minutes=rule["respond_minutes"])
    return {
        "incident_id": incident["id"],
        "decider": rule["decider"],
        "exception_approver": rule["exception_approver"],
        "respond_by": utc(deadline),
        "notify": sorted({
            consumer["id"] for consumer in charter["consumers"]
            if affected_columns.intersection(consumer["columns"])
        }),
        "consulted": sorted(role for role, assignment in charter["change_raci"].items() if assignment == "C"),
        "evidence": ["results/gate.json", "results/ci/summary.json", "results/lineage/full/events.jsonl"],
    }
