"""Đánh giá rủi ro mục tiêu cân nặng: tốc độ thay đổi cân nặng theo tuần → GREEN / YELLOW / RED.

Ngưỡng (xem services/source_library.py để biết nguồn):
- Giảm cân: khuyến nghị ≤ 0,5 kg/tuần; ≤ 1 kg/tuần là mức vàng; > 1 kg/tuần là mức đỏ.
- Tăng cân: khuyến nghị ≤ 0,4 kg/tuần; ≤ 0,75 kg/tuần là mức vàng; > 0,75 kg/tuần là mức đỏ.
- Cộng thêm ngưỡng theo % trọng lượng cơ thể mỗi tuần và BMI mục tiêu.
Thời gian chọn dài hơn mức khuyến nghị luôn là GREEN.
"""
from __future__ import annotations

import math

GREEN, YELLOW, RED = "GREEN", "YELLOW", "RED"
_ORDER = {GREEN: 0, YELLOW: 1, RED: 2}

MIN_WEEKS = 1
MAX_WEEKS = 52

# (khuyến nghị, tối đa mức vàng) tính theo kg/tuần và %cân nặng/tuần
LOSS_KG = (0.5, 1.0)
LOSS_PCT = (0.75, 1.0)
GAIN_KG = (0.4, 0.75)
GAIN_PCT = (0.75, 1.0)

LOSS_GOALS = {"LOSE_WEIGHT"}
GAIN_GOALS = {"GAIN_WEIGHT", "GAIN_MUSCLE"}


class GoalRiskError(ValueError):
    """Dữ liệu mục tiêu không hợp lệ (sai hướng, ngoài khoảng cho phép)."""


def _level(value: float, limits: tuple[float, float]) -> str:
    if value <= limits[0] + 1e-9:
        return GREEN
    if value <= limits[1] + 1e-9:
        return YELLOW
    return RED


def _worst(*levels: str) -> str:
    return max(levels, key=lambda lv: _ORDER[lv])


def _bmi(weight_kg: float, height_cm: float | None) -> float | None:
    if not height_cm:
        return None
    return weight_kg / ((height_cm / 100) ** 2)


def recommended_weeks(goal: str, current_kg: float, target_kg: float) -> int:
    """Số tuần tối thiểu để vẫn ở mức GREEN."""
    delta = abs(target_kg - current_kg)
    if goal in LOSS_GOALS:
        rate = min(LOSS_KG[0], current_kg * LOSS_PCT[0] / 100)
    elif goal in GAIN_GOALS:
        rate = min(GAIN_KG[0], current_kg * GAIN_PCT[0] / 100)
    else:
        return MIN_WEEKS
    return max(MIN_WEEKS, min(MAX_WEEKS, math.ceil(delta / rate - 1e-9)))


def assess_goal(goal: str, current_kg: float, target_kg: float | None, weeks: int,
                height_cm: float | None = None) -> dict:
    if not MIN_WEEKS <= weeks <= MAX_WEEKS:
        raise GoalRiskError(f"Thời gian mục tiêu phải từ {MIN_WEEKS} đến {MAX_WEEKS} tuần.")
    if goal not in LOSS_GOALS | GAIN_GOALS:
        return {"level": GREEN, "weekly_rate_kg": 0.0, "recommended_weeks": weeks,
                "messages": [], "sources": [], "blocked": False, "requires_acceptance": False}
    if target_kg is None:
        raise GoalRiskError("Cần nhập cân nặng mục tiêu.")
    if not 20 <= target_kg <= 300:
        raise GoalRiskError("Cân nặng mục tiêu phải từ 20 đến 300 kg.")

    delta = target_kg - current_kg
    if goal in LOSS_GOALS and delta >= 0:
        raise GoalRiskError("Mục tiêu giảm cân cần cân nặng mục tiêu thấp hơn cân nặng hiện tại.")
    if goal in GAIN_GOALS and delta <= 0:
        raise GoalRiskError("Mục tiêu tăng cân cần cân nặng mục tiêu cao hơn cân nặng hiện tại.")

    kg_week = abs(delta) / weeks
    pct_week = kg_week / current_kg * 100
    losing = goal in LOSS_GOALS
    level = _worst(_level(kg_week, LOSS_KG if losing else GAIN_KG),
                   _level(pct_week, LOSS_PCT if losing else GAIN_PCT))
    messages: list[str] = []
    sources: list[str] = ["weight-loss-rate" if losing else "weight-gain-rate"]

    target_bmi = _bmi(target_kg, height_cm)
    if losing and target_bmi is not None and target_bmi < 18.5:
        level = RED
        messages.append(f"BMI mục tiêu {target_bmi:.1f} thấp hơn 18,5 (thiếu cân).")
        sources.append("bmi-classification")
    elif not losing and target_bmi is not None and target_bmi >= 30:
        level = _worst(level, YELLOW)
        messages.append(f"BMI mục tiêu {target_bmi:.1f} thuộc nhóm béo phì; nên hỏi ý kiến chuyên viên.")
        sources.append("bmi-classification")

    rec = recommended_weeks(goal, current_kg, target_kg)
    verb = "giảm" if losing else "tăng"
    if level == YELLOW:
        messages.insert(0, f"Mức {verb} {kg_week:.2f} kg/tuần ({pct_week:.1f}% cân nặng) nhanh hơn khuyến nghị; "
                           f"có thể ảnh hưởng sức khỏe. Khuyến nghị tối thiểu {rec} tuần.")
    elif level == RED:
        if losing and "WARN_RAPID_LOSS_RISK" not in sources:
            sources.insert(0, "WARN_RAPID_LOSS_RISK")
        messages.insert(0, f"Mức {verb} {kg_week:.2f} kg/tuần ({pct_week:.1f}% cân nặng) quá nguy hiểm; "
                           f"hệ thống không cho tạo lộ trình. Hãy chọn tối thiểu {rec} tuần.")
    return {
        "level": level,
        "weekly_rate_kg": round(kg_week, 2),
        "weekly_rate_pct": round(pct_week, 2),
        "recommended_weeks": rec,
        "messages": messages,
        "sources": sources,
        "blocked": level == RED,
        "requires_acceptance": level == YELLOW,
    }


def goal_achieved(goal: str, start_kg: float | None, current_kg: float, target_kg: float | None) -> bool:
    """Đã đạt mục tiêu khi cân nặng hiện tại đã chạm hoặc vượt cân nặng mục tiêu."""
    if target_kg is None:
        return True
    if goal in LOSS_GOALS:
        return current_kg <= target_kg + 1e-9
    if goal in GAIN_GOALS:
        return current_kg >= target_kg - 1e-9
    if start_kg is None:
        return True
    return abs(current_kg - target_kg) <= 1.0
