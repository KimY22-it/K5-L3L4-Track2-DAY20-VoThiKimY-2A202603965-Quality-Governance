from lib.types import BatchAction, RuleResult, RuleSpec


def summarize_rule(rule: RuleSpec, eligible_count: int, bad_ids: list[str]) -> RuleResult:
    """Nhận đặc tả rule, số đơn vị đủ điều kiện và danh sách ID lỗi có thể lặp.
    Trả RuleResult có ID chuẩn hóa, tỷ lệ đạt, outcome, severity và action.
    Mẫu số 0 cho NO_DATA và tỷ lệ None. Báo lỗi nếu số ID lỗi phân biệt vượt mẫu số.
    Q01 có 2/3 đơn vị lỗi, tỷ lệ đạt là 1/3. Q06 có 1/20 đơn vị lỗi vẫn đạt 0,95.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch2 s9–s19 và Ch3 s20–s31.
    """
    unique_bad_ids = sorted(set(bad_ids))
    if len(unique_bad_ids) > eligible_count:
        raise ValueError("Số đơn vị lỗi vượt số đơn vị đủ điều kiện")

    if eligible_count == 0:
        action = "WARN" if rule.severity == "WARN" else "HOLD"
        return RuleResult(rule.rule_id, 0, unique_bad_ids, None, "NO_DATA", rule.severity, action)

    passed_count = eligible_count - len(unique_bad_ids)
    meets_threshold = passed_count * 100 >= rule.threshold * eligible_count
    return RuleResult(
        rule_id=rule.rule_id,
        eligible_count=eligible_count,
        bad_ids=unique_bad_ids,
        pass_rate=passed_count / eligible_count,
        outcome="PASS" if meets_threshold else "FAIL",
        severity=rule.severity,
        action="PASS" if meets_threshold else rule.action,
    )


def decide_action(results: list[RuleResult]) -> BatchAction:
    """Nhận danh sách RuleResult của cùng lô.
    Trả BatchAction nghiêm trọng nhất theo thứ tự của rule.
    Danh sách rỗng trả PASS.
    Một kết quả WARN và một kết quả QUARANTINE cho action QUARANTINE.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch2 s9–s19 và Ch3 s20–s31.
    """
    priority = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}
    return max((result.action for result in results), key=priority.__getitem__, default="PASS")
