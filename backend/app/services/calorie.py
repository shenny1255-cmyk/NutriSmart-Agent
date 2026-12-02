from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any


GOAL_ADJUST = {
    "LOSE_WEIGHT": -500,   # thâm hụt ~0.5kg/tuần
    "MAINTAIN":       0,
    "GAIN_MUSCLE":  300,
    "MEDICAL":        0,   # cần chuyên gia can thiệp
}

# Mức calo tối thiểu/ngày theo giới tính (AHA/ACC/TOS 2013): 1200 kcal (nữ), 1500 kcal (nam).
MIN_KCAL_BY_GENDER = {"FEMALE": 1200, "MALE": 1500}
MIN_KCAL_DEFAULT = 1200
MAX_KCAL = 4000


def min_kcal_for(gender: str | None) -> int:
    """Ngưỡng sàn calo an toàn theo giới tính; không rõ giới tính dùng 1200."""
    return MIN_KCAL_BY_GENDER.get((gender or "").upper(), MIN_KCAL_DEFAULT)


class CalorieSafetyError(ValueError):
    """Lỗi chặn tạo/điều chỉnh lộ trình khi calo mục tiêu thấp hơn ngưỡng sàn an toàn."""

    def __init__(
        self,
        calculated_kcal: int,
        minimum_kcal: int,
        gender: str | None = None,
        *,
        code: str = "TARGET_BELOW_SAFE_FLOOR",
        message: str | None = None,
    ) -> None:
        self.calculated_kcal = int(calculated_kcal)
        self.minimum_kcal = int(minimum_kcal)
        self.gender = gender
        self.code = code
        self.message = message or (
            f"Mức calo mục tiêu tính toán ({self.calculated_kcal} kcal/ngày) thấp hơn "
            f"ngưỡng tối thiểu an toàn ({self.minimum_kcal} kcal/ngày). "
            "Hệ thống không tự động nâng mức calo và tạm chặn tạo lộ trình; "
            "vui lòng gặp bác sĩ hoặc chuyên gia dinh dưỡng để được tư vấn cụ thể."
        )
        super().__init__(self.message)


@dataclass(frozen=True)
class MedicalCalorieDirective:
    """Hook cho chỉ định dinh dưỡng y tế đã duyệt ở Pha 1."""

    approved_kcal_target: int
    expires_at: datetime | None = None
    approved: bool = True
    status: str = "ACTIVE"
    directive_id: Any = None


def _directive_field(directive: Any, name: str, default: Any = None) -> Any:
    if isinstance(directive, dict):
        return directive.get(name, default)
    return getattr(directive, name, default)


def _extract_valid_directive_kcal(
    directive: Any,
    *,
    now: datetime | None = None,
) -> int | None:
    """Chỉ nhận chỉ định đã duyệt, trạng thái ACTIVE và còn hạn (expires_at > now)."""
    if directive is None:
        return None

    approved = _directive_field(directive, "approved", True)
    if approved is not True:
        return None

    status = _directive_field(directive, "status", "ACTIVE")
    if status is not None and str(status).upper() != "ACTIVE":
        return None

    expires_at = _directive_field(directive, "expires_at", None)
    if expires_at is not None:
        current_now = now or datetime.now(timezone.utc)
        if current_now.tzinfo is None:
            current_now = current_now.replace(tzinfo=timezone.utc)
        if isinstance(expires_at, date) and not isinstance(expires_at, datetime):
            if expires_at <= current_now.date():
                return None
        elif isinstance(expires_at, datetime):
            exp_dt = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=timezone.utc)
            if exp_dt <= current_now:
                return None

    kcal = _directive_field(directive, "approved_kcal_target", None)
    if kcal is None:
        return None
    try:
        parsed = int(round(float(kcal)))
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def calc_age(birth_date: date) -> int:
    today = date.today()
    return today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )


def calories_burned(met: float | None, weight_kg: float | None, minutes: int | None) -> float:
    """Calo tiêu hao của một buổi tập: MET × 3.5 × cân nặng / 200 × số phút.

    Thiếu bất kỳ dữ liệu nào (bài tập chưa có MET, hồ sơ chưa có cân nặng) → 0,
    lúc đó người dùng tự nhập số calo.
    """
    if not met or not weight_kg or not minutes:
        return 0.0
    return round(float(met) * 3.5 * float(weight_kg) / 200 * int(minutes), 2)


def manual_calories_limit(
    met: float | None,
    weight_kg: float | None,
    minutes: int,
) -> tuple[float, float]:
    """Trả kcal dự kiến và trần rộng để kiểm tra số liệu nhập từ thiết bị.

    Trần cho phép sai số lớn so với công thức MET nhưng không vượt quá 30 kcal/phút.
    Khi thiếu cân nặng, giới hạn theo thời gian vẫn ngăn các giá trị phi thực tế rõ ràng.
    """
    expected = calories_burned(met, weight_kg, minutes)
    time_limit = float(minutes * 30)
    if expected <= 0:
        return expected, time_limit
    return expected, min(expected * 3 + 10, time_limit)


def calculate_raw_calorie_target(
    gender: str,
    birth_date: date,
    height_cm: float,
    weight_kg: float,
    activity_multiplier: float,
    goal: str,
) -> int:
    """Tính mức calo mục tiêu thô (Mifflin-St Jeor + GOAL_ADJUST), không tự nâng lên sàn."""
    age = calc_age(birth_date)
    bmr = 10 * float(weight_kg) + 6.25 * float(height_cm) - 5 * age
    bmr += 5 if str(gender).upper() == "MALE" else -161
    tdee = bmr * float(activity_multiplier)
    return int(tdee + GOAL_ADJUST.get(goal, 0))


def daily_calorie_target(
    gender: str, birth_date: date, height_cm: float,
    weight_kg: float, activity_multiplier: float, goal: str,
) -> int:
    """Hàm tính truyền thống giữ tương thích cho các caller/test cũ."""
    target = calculate_raw_calorie_target(
        gender=gender,
        birth_date=birth_date,
        height_cm=height_cm,
        weight_kg=weight_kg,
        activity_multiplier=activity_multiplier,
        goal=goal,
    )
    floor = min_kcal_for(gender)
    return int(max(target, floor))


def resolve_calorie_target(
    gender: str | None = None,
    birth_date: date | None = None,
    height_cm: float | None = None,
    weight_kg: float | None = None,
    activity_multiplier: float | None = None,
    goal: str | None = None,
    *,
    override_kcal: int | None = None,
    db: Any = None,
    user: Any = None,
    approved_directive: Any = None,
    directive_resolver: Callable[[Any, Any], Any] | None = None,
    enforce_floor: bool = True,
    now: datetime | None = None,
) -> int:
    """Điểm thống nhất tính mức calo mục tiêu cho mọi luồng (đăng ký, hồ sơ, tạo lộ trình, check-in, demo).

    - Ưu tiên chỉ định y tế đã duyệt và còn hạn (hook sẵn cho Pha 1).
    - Không tự động nâng khống lên ngưỡng sàn 1500/1200: khi target < min_kcal_for(gender)
      và enforce_floor=True sẽ ném CalorieSafetyError kèm khuyến nghị gặp bác sĩ.
    """
    profile = getattr(user, "profile", None) if user is not None else None
    effective_gender = gender if gender is not None else getattr(profile, "gender", None)
    effective_birth_date = birth_date if birth_date is not None else getattr(profile, "birth_date", None)
    effective_goal = goal if goal is not None else (getattr(profile, "goal", None) or "MAINTAIN")

    directive = approved_directive
    if directive is None and directive_resolver is not None:
        directive = directive_resolver(db, user)
    directive_kcal = _extract_valid_directive_kcal(directive, now=now)

    if directive_kcal is not None:
        target = directive_kcal
    elif override_kcal is not None:
        target = min(MAX_KCAL, int(override_kcal))
    else:
        if (
            effective_gender is None
            or effective_birth_date is None
            or height_cm is None
            or weight_kg is None
            or activity_multiplier is None
        ):
            raise ValueError("Thiếu dữ liệu hồ sơ để tính mức calo mục tiêu.")
        target = calculate_raw_calorie_target(
            gender=str(effective_gender),
            birth_date=effective_birth_date,
            height_cm=float(height_cm),
            weight_kg=float(weight_kg),
            activity_multiplier=float(activity_multiplier),
            goal=str(effective_goal),
        )

    floor = min_kcal_for(effective_gender)
    if target < floor:
        if enforce_floor:
            raise CalorieSafetyError(target, floor, effective_gender)
        return int(target)
    return int(target)
