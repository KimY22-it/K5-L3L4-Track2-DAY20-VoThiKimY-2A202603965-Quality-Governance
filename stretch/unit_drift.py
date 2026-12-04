from math import isfinite
from statistics import median


def classify_unit_change(base_props: list, candidate_props: list) -> list:
    """Nhận danh sách property ODCS của bản base và candidate.
    Đơn vị nằm trong customProperties với property == "unit" (ODCS 3.x không có trường unit cho cột).
    Trả [{"column", "from", "to", "change": "major"}] cho mỗi cột có mặt ở cả hai bản mà đơn vị khác nhau,
    sắp theo tên cột. Kiểu dữ liệu giữ nguyên vẫn là major vì ý nghĩa giá trị đổi (km → m).

    Khi bị kẹt, xem Track 5 Ngày 4, tình huống km → m.
    """
    def column_units(properties):
        return {
            column["name"]: next(
                (entry.get("value") for entry in column.get("customProperties", [])
                 if entry["property"] == "unit"),
                None,
            )
            for column in properties
        }

    base_units = column_units(base_props)
    candidate_units = column_units(candidate_props)
    return [
        {"column": column, "from": base_units[column], "to": candidate_units[column], "change": "major"}
        for column in sorted(base_units.keys() & candidate_units.keys())
        if base_units[column] != candidate_units[column]
    ]


def unit_drift_check(baseline: list, observed: list, low: float = 0.5, high: float = 2.0) -> dict:
    """So trung vị quan sát với trung vị nền của cùng cột.
    Trả {"median_ratio": float làm tròn 3 chữ số hoặc None, "action": "PASS" | "BLOCK" | "NO_DATA"}.
    Danh sách rỗng hoặc trung vị nền bằng 0 cho NO_DATA. Tỷ lệ ngoài [low, high] cho BLOCK.
    """
    if not isfinite(low) or not isfinite(high) or low > high:
        raise ValueError("Cần cận thấp và cao hữu hạn, theo đúng thứ tự")
    if not baseline or not observed:
        return {"median_ratio": None, "action": "NO_DATA"}
    if not all(isfinite(value) for series in (baseline, observed) for value in series):
        raise ValueError("Dữ liệu so trung vị phải hữu hạn")

    baseline_median = median(baseline)
    if baseline_median == 0:
        return {"median_ratio": None, "action": "NO_DATA"}
    ratio = median(observed) / baseline_median
    return {
        "median_ratio": round(ratio, 3),
        "action": "PASS" if low <= ratio <= high else "BLOCK",
    }
