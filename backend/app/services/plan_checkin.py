"""Nghiệp vụ check-in tiến độ 14 ngày.

Phần đánh giá dùng quy tắc xác định để luôn chạy được khi Ollama ngoại tuyến.
AI chỉ diễn giải kết quả đã được hệ thống tính sẵn.
"""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, cast

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    MedicalReview,
    NutritionPlan,
    ActivityLog,
    MealLog,
    PlanCheckin,
    PlanCheckinSeries,
    PlanDailyProgress,
    Notification,
    User,
)
from app.services.body_metrics import latest_body_metric, upsert_body_metric
from app.services import llm
from app.services.guardrails import min_kcal_for
from app.services.program_schedule import split_periods, period_lengths, period_start


PERIOD_DAYS = 14
PROGRAM_MONTH_DAYS = 28
GRACE_DAYS = 3
MIN_MEAL_LOG_DAYS = 7
MIN_KCAL = 1200
MAX_KCAL = 4000
KCAL_STEP = 0.10
PREDICTION_RULE_VERSION = "weight-range-v1"

logger = logging.getLogger(__name__)

RECOMMENDATION_REASONS = {
    "NEEDS_REVIEW": (
        "Vui lòng kiểm tra lại số liệu. Nếu số liệu chính xác, bạn nên trao đổi với "
        "chuyên gia y tế trước khi thay đổi lộ trình."
    ),
    "CONTINUE_AND_TRACK": "Dữ liệu theo dõi chưa đủ để đánh giá chính xác; hãy tiếp tục ghi nhật ký.",
    "IMPROVE_ADHERENCE": "Mức tuân thủ chưa đủ cao để kết luận lộ trình không phù hợp.",
    "CONTINUE": "Tiến độ đang nằm trong khoảng kỳ vọng.",
    "CONTINUE_AND_MONITOR": "Tiến độ lệch kỳ vọng lần đầu; nên theo dõi thêm một kỳ trước khi điều chỉnh.",
    "ADJUST_PLAN": "Tiến độ lệch kỳ vọng hai kỳ liên tiếp dù mức tuân thủ cao.",
}


def total_program_periods(duration_months: int) -> int:
    """Mỗi tháng chương trình có đúng hai Đợt 14 ngày."""
    if not 1 <= duration_months <= 12:
        raise ValueError("Thời gian chương trình phải từ 1 đến 12 tháng")
    return duration_months * 2


def program_end_date(start_date: date, duration_months: int) -> date:
    """Ngày cuối chương trình, với một tháng quy ước là bốn tuần."""
    return start_date + timedelta(days=duration_months * PROGRAM_MONTH_DAYS - 1)


def display_status(status: str, due_date: date, grace_until: date, today: date | None = None) -> str:
    """Suy ra trạng thái hiển thị từ trạng thái bền vững và ngày hiện tại."""
    if status != "OPEN":
        return status
    today = today or date.today()
    if today < due_date:
        return "UPCOMING"
    if today <= grace_until:
        return "DUE"
    return "OVERDUE"


def expected_weight_range(baseline_weight_kg: float, goal: str, days: int = 14) -> tuple[float, float]:
    """Tính khoảng kỳ vọng 14 ngày; các tỷ lệ phải được chuyên gia duyệt trước production."""
    weight = float(baseline_weight_kg)
    rates = {
        "LOSE_WEIGHT": (-0.02, -0.005),
        "GAIN_MUSCLE": (0.0025, 0.01),
        "GAIN_WEIGHT": (0.005, 0.015),
        "MAINTAIN": (-0.01, 0.01),
        "MEDICAL": (-0.01, 0.01),
    }
    low_rate, high_rate = rates.get(goal, rates["MAINTAIN"])
    return round(weight * (1 + low_rate * days / 14), 2), round(weight * (1 + high_rate * days / 14), 2)


def derive_data_quality(has_weight: bool, meal_log_days: int) -> str:
    if not has_weight or meal_log_days <= 0:
        return "INSUFFICIENT"
    if meal_log_days < MIN_MEAL_LOG_DAYS:
        return "PARTIAL"
    return "SUFFICIENT"


def derive_adherence(adherence_pct: int) -> str:
    if adherence_pct >= 80:
        return "HIGH"
    if adherence_pct >= 50:
        return "MEDIUM"
    return "LOW"


def derive_outcome(
    actual_weight_kg: float,
    expected_min_kg: float,
    expected_max_kg: float,
    data_quality: str,
    adherence: str,
) -> str:
    if data_quality != "SUFFICIENT" or adherence != "HIGH":
        return "NOT_EVALUATED"
    if expected_min_kg <= actual_weight_kg <= expected_max_kg:
        return "WITHIN_EXPECTED_RANGE"
    return "BELOW_EXPECTED_RANGE" if actual_weight_kg < expected_min_kg else "ABOVE_EXPECTED_RANGE"


def derive_safety_flags(
    baseline_weight_kg: float,
    actual_weight_kg: float,
    energy_level: int | None,
    hunger_level: int | None,
    sleep_quality: int | None,
    goal: str,
) -> list[str]:
    flags: list[str] = []
    baseline = float(baseline_weight_kg)
    if baseline and abs(float(actual_weight_kg) - baseline) / baseline > 0.04:
        flags.append("RAPID_WEIGHT_CHANGE")
    if energy_level is not None and energy_level <= 1:
        flags.append("LOW_ENERGY")
    if hunger_level is not None and hunger_level >= 5:
        flags.append("HIGH_HUNGER")
    if sleep_quality is not None and sleep_quality <= 1:
        flags.append("POOR_SLEEP")
    if goal == "MEDICAL":
        flags.append("MEDICAL_REVIEW")
    return flags


def derive_recommendation(
    data_quality: str,
    adherence: str,
    outcome: str,
    safety_flags: list[str],
    previous_off_track: bool,
    goal: str = "MAINTAIN",
) -> str:
    if safety_flags:
        return "NEEDS_REVIEW"
    if data_quality == "INSUFFICIENT":
        return "CONTINUE_AND_TRACK"
    if adherence in {"LOW", "MEDIUM"}:
        return "IMPROVE_ADHERENCE"
    if outcome == "WITHIN_EXPECTED_RANGE":
        return "CONTINUE"
    unfavorable = (
        (goal == "LOSE_WEIGHT" and outcome == "ABOVE_EXPECTED_RANGE")
        or (goal in {"GAIN_MUSCLE", "GAIN_WEIGHT"} and outcome == "BELOW_EXPECTED_RANGE")
    )
    if unfavorable:
        return "ADJUST_PLAN" if previous_off_track else "CONTINUE_AND_MONITOR"
    if outcome in {"BELOW_EXPECTED_RANGE", "ABOVE_EXPECTED_RANGE"}:
        return "CONTINUE_AND_MONITOR"
    return "CONTINUE_AND_TRACK"


def propose_kcal_target(current_target: int, goal: str, recommendation: str,
                        gender: str | None = None) -> int | None:
    if recommendation != "ADJUST_PLAN" or goal == "MEDICAL":
        return None
    delta = 0
    if goal == "LOSE_WEIGHT":
        delta = -round(current_target * KCAL_STEP)
    elif goal in {"GAIN_MUSCLE", "GAIN_WEIGHT"}:
        delta = round(current_target * KCAL_STEP)
    return max(min_kcal_for(gender), min(MAX_KCAL, current_target + delta))


# ---------- Truy cập dữ liệu và vòng đời kỳ check-in ----------

def checkin_to_dict(checkin: PlanCheckin, today: date | None = None) -> dict:
    """Chuyển model sang response an toàn cho frontend."""
    return {
        "id": checkin.id,
        "plan_id": checkin.plan_id,
        "period_number": checkin.period_number,
        "start_date": checkin.start_date,
        "period_end": checkin.period_end,
        "due_date": checkin.due_date,
        "grace_until": checkin.grace_until,
        "display_status": display_status(checkin.status, checkin.due_date, checkin.grace_until, today),
        "status": checkin.status,
        "baseline_weight_kg": float(checkin.baseline_weight_kg),
        "expected_weight_min_kg": float(checkin.expected_weight_min_kg),
        "expected_weight_max_kg": float(checkin.expected_weight_max_kg),
        "target_kcal_snapshot": checkin.target_kcal_snapshot,
        "goal_snapshot": checkin.goal_snapshot,
        "actual_weight_kg": float(checkin.actual_weight_kg) if checkin.actual_weight_kg is not None else None,
        "actual_waist_cm": float(checkin.actual_waist_cm) if checkin.actual_waist_cm is not None else None,
        "actual_activity_level": checkin.actual_activity_level,
        "adherence_pct": checkin.adherence_pct,
        "training_summary": getattr(checkin, "training_summary", None),
        "energy_level": checkin.energy_level,
        "hunger_level": checkin.hunger_level,
        "sleep_quality": checkin.sleep_quality,
        "notes": checkin.notes,
        "meal_log_days": checkin.meal_log_days,
        "avg_kcal_intake": float(checkin.avg_kcal_intake) if checkin.avg_kcal_intake is not None else None,
        "weight_change_kg": float(checkin.weight_change_kg) if checkin.weight_change_kg is not None else None,
        "data_quality_result": checkin.data_quality_result,
        "adherence_result": checkin.adherence_result,
        "outcome_result": checkin.outcome_result,
        "safety_flags": checkin.safety_flags or [],
        "recommendation": checkin.recommendation,
        "recommendation_reason": checkin.recommendation_reason,
        "proposed_kcal_target": checkin.proposed_kcal_target,
        "ai_feedback": checkin.ai_feedback,
        "feedback_status": checkin.feedback_status,
        "decision": checkin.decision,
        "adjusted_plan_id": checkin.adjusted_plan_id,
    }


def _latest_weight(db: Session, user: User) -> float | None:
    row = latest_body_metric(db, user.id)
    if row and row.weight_kg is not None:
        return float(row.weight_kg)
    return None


def _new_period(
    series: PlanCheckinSeries,
    user: User,
    plan: NutritionPlan,
    period_number: int,
    start_date: date,
    baseline_weight: float,
    previous_checkin_id=None,
) -> PlanCheckin:
    days = period_lengths(series)[period_number - 1]
    if getattr(series, "period_days", None):
        start_date = period_start(series, period_number)
    expected_min, expected_max = expected_weight_range(baseline_weight, str(plan.goal), days)
    return PlanCheckin(
        series_id=series.id,
        user_id=user.id,
        plan_id=plan.id,
        previous_checkin_id=previous_checkin_id,
        period_number=period_number,
        start_date=start_date,
        period_end=start_date + timedelta(days=days - 1),
        due_date=start_date + timedelta(days=days),
        grace_until=start_date + timedelta(days=days + GRACE_DAYS),
        baseline_weight_kg=baseline_weight,
        goal_snapshot=plan.goal,
        target_kcal_snapshot=plan.daily_kcal_target,
        activity_target_snapshot=user.profile.activity_level if user.profile else None,
        expected_weight_min_kg=expected_min,
        expected_weight_max_kg=expected_max,
        prediction_rule_version=PREDICTION_RULE_VERSION,
        status="OPEN",
    )


def _lock_user(db: Session, user_id) -> User | None:
    """Khóa dòng users FOR UPDATE trước các bảng lộ trình/check-in để tránh deadlock."""
    return db.query(User).filter(User.id == user_id).with_for_update(of=User).first()  # type: ignore


def _ensure_plan_safe(db: Session, user: User, plan: NutritionPlan) -> None:
    from app.services import guardrails

    safety = guardrails.active_plan_safety_status(db, user, plan)
    if not safety["allowed"]:
        raise RuntimeError(
            safety["message"] or "Lộ trình hiện tại không còn an toàn với hồ sơ; vui lòng tạo lại lộ trình mới."
        )


def _ensure_medical_access(
    db: Session,
    user: User,
    plan: NutritionPlan | None = None,
    *,
    require_current_plan: bool = True,
) -> dict[str, Any]:
    from app.services import plan_access

    access = plan_access.get_plan_access(db, user, plan=plan)
    if not access["can_generate"] or (require_current_plan and not access["can_use_current_plan"]):
        raise PermissionError(
            access["message"] or "Lộ trình đang tạm khóa theo quy trình duyệt y tế."
        )
    return access


def start_new_series(
    db: Session,
    user: User,
    plan: NutritionPlan,
    today: date | None = None,
    duration_months: int = 3,
    baseline_weight_kg: float | None = None,
    checkin_count: int | None = None,
    target_weight_kg: float | None = None,
    goal_weeks: int | None = None,
    goal_risk_level: str | None = None,
    risk_accepted: bool = False,
) -> PlanCheckin:
    """Đóng chuỗi/kỳ cũ và tạo kỳ đầu tiên cho plan vừa áp dụng."""
    _lock_user(db, user.id)
    _ensure_medical_access(db, user, plan=plan, require_current_plan=False)
    today = today or date.today()
    baseline = baseline_weight_kg if baseline_weight_kg is not None else _latest_weight(db, user)
    if baseline is None:
        raise ValueError("Cần cập nhật cân nặng trước khi tạo lộ trình")

    open_rows = db.query(PlanCheckin).filter(
        PlanCheckin.user_id == user.id, PlanCheckin.status == "OPEN"  # type: ignore
    ).all()
    for row in open_rows:
        row.status = "CANCELLED"  # type: ignore

    active_series = db.query(PlanCheckinSeries).filter(
        PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == "ACTIVE"  # type: ignore
    ).all()
    for series in active_series:
        series.status = "CLOSED"  # type: ignore
        series.closed_at = today  # type: ignore
    db.flush()

    lengths = split_periods(duration_months, checkin_count) if checkin_count is not None else None
    series = PlanCheckinSeries(
        user_id=user.id,
        goal=plan.goal,
        status="ACTIVE",
        started_at=today,
        duration_months=duration_months,
        period_days=lengths,
        planned_end_date=today + timedelta(days=sum(lengths) - 1) if lengths else program_end_date(today, duration_months),
        start_weight_kg=baseline,
        target_weight_kg=target_weight_kg,
        goal_weeks=goal_weeks,
        goal_risk_level=goal_risk_level,
        risk_accepted=risk_accepted,
    )
    db.add(series)
    db.flush()
    checkin = _new_period(series, user, plan, 1, today, baseline)
    db.add(checkin)
    plan.start_date = today  # type: ignore
    plan.end_date = series.planned_end_date  # type: ignore
    db.flush()
    return checkin


def create_next_period(
    db: Session,
    user: User,
    previous: PlanCheckin,
    plan: NutritionPlan,
    today: date | None = None,
) -> PlanCheckin | None:
    """Tạo đúng một kỳ kế tiếp, bắt đầu từ ngày ra quyết định."""
    _lock_user(db, user.id)
    _ensure_medical_access(db, user, plan=plan, require_current_plan=True)
    _ensure_plan_safe(db, user, plan)
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == previous.series_id).one()  # type: ignore
    if series.status == "COMPLETED" or previous.period_number >= len(period_lengths(series)):
        series.status = "COMPLETED"  # type: ignore
        series.closed_at = series.planned_end_date  # type: ignore
        series.completed_at = datetime.now(timezone.utc)  # type: ignore
        series.completion_reason = "DURATION_REACHED"  # type: ignore
        if plan.status == "ACTIVE":
            plan.status = "COMPLETED"  # type: ignore
        plan.end_date = series.planned_end_date  # type: ignore
        db.flush()
        return None

    existing = db.query(PlanCheckin).filter(
        PlanCheckin.user_id == user.id,
        PlanCheckin.series_id == series.id,
        PlanCheckin.status == "OPEN",  # type: ignore
    ).first()
    if existing:
        return existing
    baseline = (
        float(previous.actual_weight_kg)
        if previous.actual_weight_kg is not None
        else _latest_weight(db, user)
    )
    if baseline is None:
        raise ValueError("Cần cập nhật cân nặng trước khi bắt đầu kỳ tiếp theo")
    checkin = _new_period(
        series, user, plan, previous.period_number + 1, today or date.today(), baseline, previous.id
    )
    db.add(checkin)
    plan.end_date = series.planned_end_date  # type: ignore
    db.flush()
    return checkin


def _planned_item_count(db: Session, series: PlanCheckinSeries) -> int:
    """3 bữa chính mỗi ngày, cộng 1 mục vận động cho những ngày có buổi tập bắt buộc."""
    total_days = sum(period_lengths(series))
    latest = db.query(NutritionPlan).join(PlanCheckin, PlanCheckin.plan_id == NutritionPlan.id).filter(  # type: ignore
        PlanCheckin.series_id == series.id,
    ).order_by(PlanCheckin.period_number.desc()).first()  # type: ignore
    days = ((latest.content or {}).get("days") if latest is not None else None) or []
    if not days:
        return total_days * 4
    optional = [bool(isinstance(d.get("exercise"), dict) and d["exercise"].get("optional")) for d in days]
    from app.services import training_tracking
    from app.models import TrainingProgram
    program = db.get(TrainingProgram, series.user_id)
    user = db.get(User, series.user_id)
    cache = {}
    total = total_days * 3
    for i in range(total_days):
        day = series.started_at + timedelta(days=i)
        state = training_tracking.state_on(db, user, day, program=program, cache=cache) if program else None
        total += int(bool(state["session"])) if state else int(not optional[i % len(optional)])
    return total


def program_summary(
    db: Session,
    user: User,
    series: PlanCheckinSeries,
) -> dict:
    """Tổng hợp kết quả của một chương trình mà không làm thay đổi dữ liệu."""
    if str(series.user_id) != str(user.id):
        raise LookupError("Không tìm thấy chương trình")
    checkins = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.series_id == series.id, PlanCheckin.user_id == user.id)
        .order_by(PlanCheckin.period_number)  # type: ignore
        .all()
    )
    first = checkins[0] if checkins else None
    last_weight = next(
        (float(row.actual_weight_kg) for row in reversed(checkins) if row.actual_weight_kg is not None),
        _latest_weight(db, user),
    )
    progress_rows = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.series_id == series.id,
        PlanDailyProgress.user_id == user.id,
    ).all()
    checked_count = sum(len([key for key in cast(list[str], row.checked_items) if key != "meal:3"]) for row in progress_rows)
    planned_item_count = _planned_item_count(db, series)
    checked_count = min(checked_count, planned_item_count)

    meal_rows = db.query(
        cast(Any, MealLog.log_date),
        cast(Any, MealLog.calories_kcal),
    ).filter(
        MealLog.user_id == user.id,  # type: ignore
        cast(Any, MealLog.log_date).between(series.started_at, series.planned_end_date),
    ).all()
    activity_rows = db.query(
        func.date(func.timezone(
            "Asia/Bangkok",
            func.coalesce(ActivityLog.started_at, ActivityLog.logged_at),
        )),
        cast(Any, ActivityLog.calories_burned),
    ).filter(
        ActivityLog.user_id == user.id,  # type: ignore
        func.date(func.timezone(
            "Asia/Bangkok",
            func.coalesce(ActivityLog.started_at, ActivityLog.logged_at),
        )).between(series.started_at, series.planned_end_date),
    ).all()
    meal_days = {row[0] for row in meal_rows}
    activity_days = {row[0] for row in activity_rows}
    logged_days = meal_days | activity_days
    from app.services import training_tracking
    return {
        "training_summary": training_tracking.summary(db, user, series.started_at, series.planned_end_date),
        "series_id": series.id,
        "status": series.status,
        "duration_months": int(series.duration_months),
        "started_at": series.started_at,
        "planned_end_date": series.planned_end_date,
        "total_periods": len(period_lengths(series)),
        "period_days": period_lengths(series),
        "start_weight_kg": float(first.baseline_weight_kg) if first else None,
        "end_weight_kg": last_weight,
        "logged_days": len(logged_days),
        "completed_days": sum(row.status == "COMPLETED" for row in progress_rows),
        "checked_item_count": checked_count,
        "planned_item_count": planned_item_count,
        "completion_rate_pct": round(checked_count / planned_item_count * 100, 1)
        if planned_item_count else 0,
        "avg_kcal_intake": round(
            sum(float(row[1] or 0) for row in meal_rows) / len(meal_days), 2
        ) if meal_days else 0,
        "avg_kcal_burned": round(
            sum(float(row[1] or 0) for row in activity_rows) / len(activity_days), 2
        ) if activity_days else 0,
        "checkins": [checkin_to_dict(row) for row in checkins],
    }


def extend_program(
    db: Session,
    user: User,
    additional_months: int,
    today: date | None = None,
) -> tuple[PlanCheckinSeries, PlanCheckin]:
    """Gia hạn chương trình đã hoàn thành và tiếp tục số thứ tự Đợt hiện có."""
    if additional_months < 1:
        raise ValueError("Số tháng gia hạn phải lớn hơn 0")
    _lock_user(db, user.id)
    active_plan = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")  # type: ignore
        .order_by(NutritionPlan.version.desc())
        .first()
    )
    _ensure_medical_access(db, user, plan=active_plan, require_current_plan=active_plan is not None)
    if active_plan is not None:
        _ensure_plan_safe(db, user, active_plan)
    series = (
        db.query(PlanCheckinSeries)
        .filter(PlanCheckinSeries.user_id == user.id)
        .order_by(
            PlanCheckinSeries.started_at.desc(),  # type: ignore
            PlanCheckinSeries.created_at.desc(),  # type: ignore
        )
        .with_for_update()
        .first()
    )
    if series is None:
        raise LookupError("Không tìm thấy chương trình")
    if series.status != "COMPLETED":
        raise RuntimeError("Chỉ có thể gia hạn chương trình đã hoàn thành")
    new_duration = int(series.duration_months) + additional_months
    if new_duration > 12:
        raise ValueError("Tổng thời gian một chương trình không được vượt quá 12 tháng")
    previous = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.series_id == series.id, PlanCheckin.user_id == user.id)
        .order_by(PlanCheckin.period_number.desc())  # type: ignore
        .with_for_update()
        .first()
    )
    if previous is None:
        raise RuntimeError("Chương trình chưa có Đợt để tiếp tục")
    plan = db.query(NutritionPlan).filter(NutritionPlan.id == previous.plan_id).one()  # type: ignore

    if getattr(series, "period_days", None):
        # Recreate is safer than silently reusing a completed personalized menu.
        raise ValueError("Lộ trình tùy chỉnh đã hoàn thành. Hãy tạo lộ trình mới với số tháng và số đợt mong muốn.")
    series.duration_months = new_duration  # type: ignore
    series.planned_end_date = series.planned_end_date + timedelta(  # type: ignore
        days=additional_months * PROGRAM_MONTH_DAYS
    )
    series.status = "ACTIVE"  # type: ignore
    series.closed_at = None  # type: ignore
    series.completed_at = None  # type: ignore
    series.completion_reason = None  # type: ignore
    plan.status = "ACTIVE"  # type: ignore
    plan.end_date = series.planned_end_date  # type: ignore
    db.flush()
    next_period = create_next_period(db, user, previous, plan, today=today)
    if next_period is None:
        raise RuntimeError("Không thể mở Đợt tiếp theo sau khi gia hạn")
    return series, next_period


def simulate_due_checkin(
    db: Session,
    user: User,
    today: date | None = None,
) -> PlanCheckin:
    """Đưa kỳ đang chờ về ngày đến hạn để kiểm thử, không thay đổi ngày hệ thống."""
    today = today or date.today()
    checkin = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.user_id == user.id, PlanCheckin.status == "OPEN")  # type: ignore
        .with_for_update()
        .one_or_none()
    )
    if checkin is None:
        raise LookupError("Không có kỳ check-in đang mở")
    if display_status(checkin.status, checkin.due_date, checkin.grace_until, today) != "UPCOMING":
        raise RuntimeError("Kỳ check-in hiện tại đã đến hạn hoặc đã được xử lý")

    days = (checkin.period_end - checkin.start_date).days + 1
    checkin.start_date = today - timedelta(days=days)  # type: ignore
    checkin.period_end = today - timedelta(days=1)  # type: ignore
    checkin.due_date = today  # type: ignore
    checkin.grace_until = today + timedelta(days=GRACE_DAYS)  # type: ignore
    checkin.updated_at = datetime.now(timezone.utc)  # type: ignore
    db.flush()
    return checkin


def get_current_checkin(db: Session, user: User, today: date | None = None) -> PlanCheckin | None:
    """Lấy kỳ cần hiển thị: ưu tiên OPEN, nếu không có thì kỳ hoàn tất gần nhất."""
    reconcile_overdue_checkin(db, user, today)
    return (
        db.query(PlanCheckin)
        .filter(PlanCheckin.user_id == user.id)  # type: ignore
        .order_by(
            cast(Any, PlanCheckin.status == "OPEN").desc(),
            PlanCheckin.period_number.desc(),  # type: ignore
            PlanCheckin.start_date.desc(),  # type: ignore
        )
        .first()
    )


def reconcile_overdue_checkin(db: Session, user: User, today: date | None = None) -> PlanCheckin | None:
    """Đóng kỳ hết gia hạn và tạo kỳ mới với cùng plan; nếu lộ trình bị chặn thì chỉ ghi MISSED."""
    from app.services import guardrails, plan_access

    _lock_user(db, user.id)
    today = today or date.today()
    current = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.user_id == user.id, PlanCheckin.status == "OPEN")  # type: ignore
        .with_for_update()
        .first()
    )
    if not current or today <= current.grace_until:
        return current
    current.status = "MISSED"  # type: ignore
    current.completed_at = datetime.now(timezone.utc)  # type: ignore
    db.flush()

    if plan_access.is_under_medical_control(db, user) or str(current.goal_snapshot) == "MEDICAL":
        plan_access.create_or_update_pending_review(
            db,
            user,
            trigger_type="MISSED_CHECKIN",
            series_id=current.series_id,
            checkin_id=current.id,
            allow_replace_pending=True,
        )

    plan = db.query(NutritionPlan).filter(NutritionPlan.id == current.plan_id).one()  # type: ignore
    access = plan_access.get_plan_access(db, user, plan=plan)
    if not access["can_use_current_plan"]:
        return current
    if not guardrails.active_plan_safety_status(db, user, plan)["allowed"]:
        return current
    return create_next_period(db, user, current, plan, today)


def _tracking_metrics(db: Session, checkin: PlanCheckin) -> tuple[int, float | None]:
    row = db.execute(text("""
        SELECT COUNT(DISTINCT log_date) AS days, SUM(calories_kcal) AS total
        FROM meal_logs
        WHERE user_id = :uid AND log_date BETWEEN :start AND :end
    """), {
        "uid": str(checkin.user_id),
        "start": checkin.start_date,
        "end": checkin.period_end,
    }).mappings().first()
    days = int(row["days"] or 0) if row else 0
    avg = float(row["total"] or 0) / max(1, (checkin.period_end - checkin.start_date).days + 1) if row and days else None
    return days, round(avg, 2) if avg is not None else None


def _previous_was_off_track(db: Session, checkin: PlanCheckin) -> bool:
    previous = db.query(PlanCheckin).filter(
        PlanCheckin.series_id == checkin.series_id,
        PlanCheckin.period_number == checkin.period_number - 1,  # type: ignore
        PlanCheckin.status == "COMPLETED",  # type: ignore
    ).first()
    unfavorable = (
        (checkin.goal_snapshot == "LOSE_WEIGHT" and previous and previous.outcome_result == "ABOVE_EXPECTED_RANGE")
        or (checkin.goal_snapshot in {"GAIN_MUSCLE", "GAIN_WEIGHT"} and previous and previous.outcome_result == "BELOW_EXPECTED_RANGE")
    )
    return bool(previous and previous.data_quality_result == "SUFFICIENT"
                and previous.adherence_result == "HIGH" and unfavorable)


def _upsert_weight(db: Session, user: User, weight_kg: float, recorded_at: date) -> None:
    upsert_body_metric(db, user.id, weight_kg=weight_kg, recorded_at=recorded_at)


def submit_checkin(db: Session, user: User, checkin_id, payload, today: date | None = None) -> PlanCheckin:
    """Ghi và đánh giá check-in trong transaction do router quản lý."""
    _lock_user(db, user.id)
    today = today or date.today()
    checkin = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.id == checkin_id, PlanCheckin.user_id == user.id)  # type: ignore
        .with_for_update()
        .first()
    )
    if not checkin:
        raise LookupError("Không tìm thấy kỳ check-in")
    if checkin.status == "COMPLETED":
        return checkin
    if checkin.status != "OPEN":
        raise RuntimeError("Kỳ check-in không còn nhận dữ liệu")
    if today < checkin.due_date:
        raise RuntimeError("Chưa đến ngày check-in")
    if today > checkin.grace_until:
        raise RuntimeError("Kỳ check-in đã quá hạn")

    baseline_weight = float(checkin.baseline_weight_kg)
    if abs(payload.actual_weight_kg - baseline_weight) / baseline_weight > 0.20:
        raise ValueError(
            f"Cân nặng thay đổi quá 20% so với đầu kỳ ({baseline_weight:g} kg). "
            "Vui lòng kiểm tra và nhập lại số liệu."
        )

    meal_days, avg_kcal = _tracking_metrics(db, checkin)
    quality = derive_data_quality(True, meal_days)
    from app.services import training_tracking
    summary = training_tracking.summary(db, user, checkin.start_date, checkin.period_end)
    checkin.training_summary = summary
    adherence = derive_adherence(training_tracking.adherence(payload.adherence_pct, summary))
    outcome = derive_outcome(
        payload.actual_weight_kg,
        float(checkin.expected_weight_min_kg),
        float(checkin.expected_weight_max_kg),
        quality,
        adherence,
    )
    flags = derive_safety_flags(
        float(checkin.baseline_weight_kg),
        payload.actual_weight_kg,
        payload.energy_level,
        payload.hunger_level,
        payload.sleep_quality,
        str(checkin.goal_snapshot),
    )
    recommendation = derive_recommendation(
        quality, adherence, outcome, flags, _previous_was_off_track(db, checkin), str(checkin.goal_snapshot)
    )

    checkin.actual_weight_kg = payload.actual_weight_kg  # type: ignore
    checkin.actual_waist_cm = payload.actual_waist_cm  # type: ignore
    checkin.actual_activity_level = payload.actual_activity_level  # type: ignore
    checkin.adherence_pct = payload.adherence_pct  # type: ignore
    checkin.energy_level = payload.energy_level  # type: ignore
    checkin.hunger_level = payload.hunger_level  # type: ignore
    checkin.sleep_quality = payload.sleep_quality  # type: ignore
    checkin.notes = payload.notes.strip() if payload.notes else None  # type: ignore
    checkin.meal_log_days = meal_days  # type: ignore
    checkin.avg_kcal_intake = avg_kcal  # type: ignore
    checkin.weight_change_kg = round(payload.actual_weight_kg - float(checkin.baseline_weight_kg), 2)  # type: ignore
    checkin.data_quality_result = quality  # type: ignore
    checkin.adherence_result = adherence  # type: ignore
    checkin.outcome_result = outcome  # type: ignore
    checkin.safety_flags = flags  # type: ignore
    checkin.recommendation = recommendation  # type: ignore
    checkin.recommendation_reason = RECOMMENDATION_REASONS[recommendation]  # type: ignore
    if summary:
        checkin.recommendation_reason += (f" Luyện tập: hoàn thành {summary['completed_days']}/{summary['planned_days']} buổi, "
            f"{summary['sets_done']}/{summary['sets_total']} hiệp ({summary['completion_pct']:g}%). "
            + summary["assessment"])
    checkin.proposed_kcal_target = propose_kcal_target(  # type: ignore
        checkin.target_kcal_snapshot, str(checkin.goal_snapshot), recommendation,
        gender=user.profile.gender if user.profile else None,
    )
    checkin.feedback_status = "PENDING"  # type: ignore
    checkin.status = "COMPLETED"  # type: ignore
    checkin.submitted_at = datetime.now(timezone.utc)  # type: ignore
    checkin.completed_at = datetime.now(timezone.utc)  # type: ignore
    _upsert_weight(db, user, payload.actual_weight_kg, today)

    from app.services import plan_access

    if plan_access.is_under_medical_control(db, user) or str(checkin.goal_snapshot) == "MEDICAL":
        if "MEDICAL_REVIEW" not in (flags or []):
            flags = [*(flags or []), "MEDICAL_REVIEW"]
            checkin.safety_flags = flags  # type: ignore
        checkin.recommendation = "NEEDS_REVIEW"  # type: ignore
        checkin.recommendation_reason = RECOMMENDATION_REASONS["NEEDS_REVIEW"]  # type: ignore
        checkin.proposed_kcal_target = None  # type: ignore
        db.flush()
        plan_access.create_or_update_pending_review(
            db,
            user,
            trigger_type="CHECKIN",
            series_id=checkin.series_id,
            checkin_id=checkin.id,
            allow_replace_pending=True,
        )
    else:
        db.flush()
    return checkin


def reopen_checkin(db: Session, user: User, checkin_id) -> PlanCheckin:
    """Mở lại báo cáo chưa có quyết định để người dùng sửa số liệu nhập nhầm."""
    # Thứ tự khóa thống nhất: users FOR UPDATE -> medical_reviews -> plan_checkins
    _lock_user(db, user.id)
    linked_reviews = (
        db.query(MedicalReview)
        .filter(
            MedicalReview.user_id == user.id,  # type: ignore[arg-type]
            MedicalReview.checkin_id == checkin_id,  # type: ignore[arg-type]
            MedicalReview.status.in_(("PENDING", "APPROVED", "ADJUSTED")),  # type: ignore[attr-defined]
        )
        .with_for_update()
        .all()
    )
    checkin = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.id == checkin_id, PlanCheckin.user_id == user.id)  # type: ignore
        .with_for_update()
        .first()
    )
    if not checkin:
        raise LookupError("Không tìm thấy kỳ check-in")
    if checkin.status != "COMPLETED" or checkin.decision:
        raise RuntimeError("Chỉ có thể sửa báo cáo đã gửi nhưng chưa chọn quyết định")

    # Đóng các lượt duyệt gắn với check-in này để bắt buộc duyệt lại sau khi sửa số liệu
    for rev in linked_reviews:
        rev.status = "SUPERSEDED"  # type: ignore[assignment]

    checkin.status = "OPEN"  # type: ignore
    checkin.feedback_status = "NOT_REQUESTED"  # type: ignore
    checkin.ai_feedback = None  # type: ignore
    checkin.training_summary = None
    checkin.submitted_at = None  # type: ignore
    checkin.completed_at = None  # type: ignore
    checkin.updated_at = datetime.now(timezone.utc)  # type: ignore
    db.flush()
    return checkin


def prepare_adjustment_job_params(db: Session, user: User, checkin_id) -> dict:
    """Kiểm tra điều kiện trước khi xếp job nền APPLY_ADJUSTMENT (không lưu decision trước khi AI xong)."""
    _lock_user(db, user.id)
    checkin = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.id == checkin_id, PlanCheckin.user_id == user.id)  # type: ignore
        .with_for_update()
        .first()
    )
    if not checkin:
        raise LookupError("Không tìm thấy kỳ check-in")
    if checkin.status != "COMPLETED":
        raise RuntimeError("Kỳ check-in chưa hoàn tất")
    if checkin.decision:
        raise RuntimeError("Kỳ check-in đã có quyết định")

    plan = db.query(NutritionPlan).filter(NutritionPlan.id == checkin.plan_id).one()  # type: ignore
    _ensure_medical_access(db, user, plan=plan, require_current_plan=False)
    _ensure_plan_safe(db, user, plan)
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()  # type: ignore
    if checkin.period_number >= len(period_lengths(series)):
        raise RuntimeError("Chương trình đã đến Đợt cuối; không thể áp dụng thêm điều chỉnh")
    if checkin.recommendation != "ADJUST_PLAN" or checkin.proposed_kcal_target is None:
        raise RuntimeError("Kết quả hiện tại không cho phép điều chỉnh tự động")

    note = (
        f"Check-in kỳ {checkin.period_number}: {checkin.recommendation_reason} "
        f"Cân nặng thay đổi {float(checkin.weight_change_kg or 0):+.1f} kg."
    )
    return {
        "checkin_id": checkin.id,
        "target_kcal": int(checkin.proposed_kcal_target),
        "expected_active_plan_id": plan.id,
        "note": note,
        "expected_recommendation": str(checkin.recommendation),
        "expected_proposed_kcal": int(checkin.proposed_kcal_target),
    }


def decide_checkin(
    db: Session,
    user: User,
    checkin_id,
    action: str,
) -> tuple[PlanCheckin, PlanCheckin | None]:
    """Ghi quyết định một lần và tạo kỳ tiếp theo; adjustment tạo plan version mới."""
    _lock_user(db, user.id)
    checkin = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.id == checkin_id, PlanCheckin.user_id == user.id)  # type: ignore
        .with_for_update()
        .first()
    )
    if not checkin:
        raise LookupError("Không tìm thấy kỳ check-in")
    if checkin.status != "COMPLETED":
        raise RuntimeError("Kỳ check-in chưa hoàn tất")
    if checkin.decision:
        next_period = db.query(PlanCheckin).filter(
            PlanCheckin.previous_checkin_id == checkin.id  # type: ignore
        ).first()
        series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()  # type: ignore
        if not next_period and series.status != "COMPLETED":
            raise RuntimeError("Quyết định cũ chưa tạo được kỳ tiếp theo")
        return checkin, next_period

    plan = db.query(NutritionPlan).filter(NutritionPlan.id == checkin.plan_id).one()  # type: ignore
    _ensure_medical_access(db, user, plan=plan, require_current_plan=(action == "CONTINUE"))
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()  # type: ignore
    is_final_period = checkin.period_number >= len(period_lengths(series))
    next_plan = plan
    if action == "APPLY_ADJUSTMENT":
        if is_final_period:
            raise RuntimeError("Chương trình đã đến Đợt cuối; không thể áp dụng thêm điều chỉnh")
        if checkin.recommendation != "ADJUST_PLAN" or checkin.proposed_kcal_target is None:
            raise RuntimeError("Kết quả hiện tại không cho phép điều chỉnh tự động")
        from app.services import plan_generator

        note = (
            f"Check-in kỳ {checkin.period_number}: {checkin.recommendation_reason} "
            f"Cân nặng thay đổi {float(checkin.weight_change_kg or 0):+.1f} kg."
        )
        next_plan = plan_generator.create_plan(
            db, user, target=checkin.proposed_kcal_target, note=note
        )
        next_plan.parent_plan_id = plan.id  # type: ignore
        db.flush()
        checkin.adjusted_plan_id = next_plan.id  # type: ignore
        checkin.adjustment_applied_at = datetime.now(timezone.utc)  # type: ignore
    elif action != "CONTINUE":
        raise ValueError("Quyết định không hợp lệ")
    else:
        _ensure_plan_safe(db, user, plan)

    checkin.decision = action  # type: ignore
    checkin.decision_at = datetime.now(timezone.utc)  # type: ignore
    next_period = create_next_period(db, user, checkin, next_plan)
    db.flush()
    return checkin, next_period


def resume_after_medical_review(db: Session, user: User, today: date | None = None) -> dict[str, Any]:
    """Xử lý bước tiếp tục sau khi chuyên gia đã duyệt (idempotent, khóa `users FOR UPDATE` trước)."""
    from app.services import guardrails, plan_access

    _lock_user(db, user.id)
    today = today or date.today()

    active_plan = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")  # type: ignore[arg-type]
        .order_by(NutritionPlan.version.desc())
        .with_for_update()
        .first()
    )
    access = plan_access.get_plan_access(db, user, plan=active_plan)
    if not access["can_generate"]:
        raise PermissionError(access["message"] or "Hồ sơ chưa có phê duyệt y tế hợp lệ.")

    latest = plan_access.latest_medical_review(db, user.id)
    directive = plan_access.valid_active_directive(db, user.id)
    approved_kcal = directive.approved_kcal_target if directive is not None else None

    if latest is None or str(latest.status) == "ADJUSTED" or not access["can_use_current_plan"] or active_plan is None:
        return {
            "action": "NEED_NEW_PLAN",
            "message": "Chuyên gia đã cập nhật chỉ định mới hoặc lộ trình cũ không còn phù hợp. Hãy bấm tạo lộ trình mới.",
            "can_generate": True,
            "can_use_current_plan": False,
            "approved_kcal_target": approved_kcal,
            "checkin": None,
            "next_checkin": None,
        }

    safety = guardrails.active_plan_safety_status(db, user, active_plan)
    if not safety["allowed"]:
        return {
            "action": "NEED_NEW_PLAN",
            "message": safety["message"] or "Lộ trình hiện tại không còn an toàn với hồ sơ. Hãy tạo lộ trình mới.",
            "can_generate": True,
            "can_use_current_plan": False,
            "approved_kcal_target": approved_kcal,
            "checkin": None,
            "next_checkin": None,
        }

    series = (
        db.query(PlanCheckinSeries)
        .filter(PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == "ACTIVE")  # type: ignore[arg-type]
        .order_by(PlanCheckinSeries.created_at.desc())
        .with_for_update()
        .first()
    )
    if series is None:
        latest_series = (
            db.query(PlanCheckinSeries)
            .filter(PlanCheckinSeries.user_id == user.id)  # type: ignore[arg-type]
            .order_by(PlanCheckinSeries.created_at.desc())
            .first()
        )
        if latest_series is not None and str(latest_series.status) == "COMPLETED":
            return {
                "action": "COMPLETED_PROGRAM",
                "message": "Chương trình theo chỉ định đã hoàn tất.",
                "can_generate": True,
                "can_use_current_plan": True,
                "approved_kcal_target": approved_kcal,
                "checkin": None,
                "next_checkin": None,
            }
        opened = start_new_series(db, user, active_plan, today=today)
        return {
            "action": "OPENED_NEXT_PERIOD",
            "message": f"Đã mở Đợt {opened.period_number}.",
            "can_generate": True,
            "can_use_current_plan": True,
            "approved_kcal_target": approved_kcal,
            "checkin": None,
            "next_checkin": checkin_to_dict(opened),
        }

    latest_chk = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.series_id == series.id, PlanCheckin.user_id == user.id)  # type: ignore[arg-type]
        .order_by(PlanCheckin.period_number.desc())
        .with_for_update()
        .first()
    )
    if latest_chk is None:
        opened = start_new_series(db, user, active_plan, today=today)
        return {
            "action": "OPENED_NEXT_PERIOD",
            "message": f"Đã mở Đợt {opened.period_number}.",
            "can_generate": True,
            "can_use_current_plan": True,
            "approved_kcal_target": approved_kcal,
            "checkin": None,
            "next_checkin": checkin_to_dict(opened),
        }

    if latest_chk.status == "OPEN":
        return {
            "action": "ALREADY_RESUMED",
            "message": f"Đợt {latest_chk.period_number} đang mở sẵn.",
            "can_generate": True,
            "can_use_current_plan": True,
            "approved_kcal_target": approved_kcal,
            "checkin": None,
            "next_checkin": checkin_to_dict(latest_chk),
        }

    already_next = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.previous_checkin_id == latest_chk.id)  # type: ignore[arg-type]
        .first()
    )
    if already_next is not None:
        return {
            "action": "ALREADY_RESUMED",
            "message": f"Đợt {already_next.period_number} đã được mở trước đó.",
            "can_generate": True,
            "can_use_current_plan": True,
            "approved_kcal_target": approved_kcal,
            "checkin": checkin_to_dict(latest_chk),
            "next_checkin": checkin_to_dict(already_next),
        }

    if latest_chk.status == "COMPLETED" and latest_chk.decision is None:
        latest_chk.decision = "CONTINUE"  # type: ignore[assignment]
        latest_chk.decision_at = datetime.now(timezone.utc)  # type: ignore[assignment]
        db.flush()

    if latest_chk.status not in ("COMPLETED", "MISSED"):
        return {
            "action": "NEED_NEW_PLAN",
            "message": "Không thể tiếp tục Đợt cũ; vui lòng tạo lộ trình mới.",
            "can_generate": True,
            "can_use_current_plan": False,
            "approved_kcal_target": approved_kcal,
            "checkin": checkin_to_dict(latest_chk),
            "next_checkin": None,
        }

    next_period = create_next_period(db, user, latest_chk, active_plan, today=today)
    db.flush()
    if next_period is None:
        return {
            "action": "COMPLETED_PROGRAM",
            "message": "Đã hoàn tất Đợt cuối của chương trình.",
            "can_generate": True,
            "can_use_current_plan": True,
            "approved_kcal_target": approved_kcal,
            "checkin": checkin_to_dict(latest_chk),
            "next_checkin": None,
        }
    return {
        "action": "OPENED_NEXT_PERIOD",
        "message": f"Đã mở Đợt {next_period.period_number} sau khi được chuyên gia duyệt.",
        "can_generate": True,
        "can_use_current_plan": True,
        "approved_kcal_target": approved_kcal,
        "checkin": checkin_to_dict(latest_chk),
        "next_checkin": checkin_to_dict(next_period),
    }


# ---------- Phản hồi AI nền ----------

def _fallback_feedback(checkin: PlanCheckin) -> str:
    return (
        f"Kết quả kỳ {checkin.period_number}: {checkin.recommendation_reason} "
        "Hãy tiếp tục ghi nhật ký đều đặn và theo dõi cảm nhận cơ thể."
    )


def generate_feedback(checkin: PlanCheckin, user=None) -> tuple[str, str]:
    observations = '; '.join(f'{label}: {value}' for label,value in (
        ('năng lượng',checkin.energy_level),('đói',checkin.hunger_level),('ngủ',checkin.sleep_quality)
    ) if value is not None)
    prompt = f"""Bạn là chuyên gia dinh dưỡng. Viết tối đa 3 câu tiếng Việt, không markdown.
Chỉ diễn giải kết quả đã được hệ thống quyết định, không thay đổi recommendation và không chẩn đoán bệnh.
Mục tiêu: {checkin.goal_snapshot}; kcal: {checkin.target_kcal_snapshot};
thay đổi cân nặng: {checkin.weight_change_kg} kg; tuân thủ: {checkin.adherence_pct}%;
Luyện tập: {getattr(checkin, "training_summary", None)}. Nhận xét mức thực hiện các hiệp nếu có dữ liệu, không suy ra quan hệ nhân quả với cân nặng.
{('Cảm nhận đã ghi nhận: '+observations+'.') if observations else 'Không có dữ liệu cảm nhận cơ thể; không suy diễn về đói, ngủ hoặc năng lượng.'}
recommendation: {checkin.recommendation}; lý do: {checkin.recommendation_reason}."""
    try:
        effective_user = user if user is not None else (
            SimpleNamespace(id=checkin.user_id, profile=None) if getattr(checkin, "user_id", None) is not None else None
        )
        # Truyền user để adapter tôn trọng lựa chọn AI nội bộ / quyền riêng tư CLOUD_AI_MEDICAL
        feedback = llm.chat(
            [{"role": "user", "content": prompt}], user=effective_user, purpose="checkin_feedback",
            timeout=60.0, max_tokens=180,
        )
        return feedback, "COMPLETED"
    except Exception as exc:
        logger.warning("Không sinh được feedback check-in %s: %s", checkin.id, exc)
        return _fallback_feedback(checkin), "FAILED"


def process_pending_feedback(db: Session, limit: int = 10) -> int:
    rows = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.feedback_status == "PENDING")  # type: ignore
        .order_by(PlanCheckin.submitted_at)
        .limit(limit)
        .all()
    )
    for row in rows:
        _write_feedback(db, row)
    return len(rows)


def _write_feedback(db: Session, row: PlanCheckin) -> None:
    feedback, feedback_status = generate_feedback(row, user=db.get(User, row.user_id))
    db.refresh(row)
    # Người dùng có thể mở lại báo cáo trong lúc AI đang chạy.
    if row.status != "COMPLETED" or row.feedback_status != "PENDING":
        return
    row.ai_feedback = feedback  # type: ignore
    row.feedback_status = feedback_status  # type: ignore
    db.commit()


def process_feedback_now(bind, checkin_id) -> None:
    """Chạy nền ngay sau khi gửi check-in; job định kỳ chỉ còn để làm lại lượt bị sót."""
    with Session(bind=bind) as db:
        try:
            row = db.get(PlanCheckin, checkin_id)
            if row is not None and row.status == "COMPLETED" and row.feedback_status == "PENDING":
                _write_feedback(db, row)
        except Exception:
            db.rollback()
            logger.exception("Không sinh được nhận xét ngay cho check-in %s", checkin_id)


def create_due_notifications(db: Session, today: date | None = None) -> int:
    """Tạo nhắc hạn theo dedupe key để job chạy lặp không gửi trùng."""
    today = today or date.today()
    rows = db.query(PlanCheckin).filter(PlanCheckin.status == "OPEN").all()  # type: ignore
    created = 0
    for row in rows:
        kind = None
        title = None
        body = None
        if today == row.due_date - timedelta(days=2):
            kind = "CHECKIN_UPCOMING"
            title = "Sắp đến ngày báo cáo tiến độ"
            body = "Còn 2 ngày nữa đến kỳ check-in. Hãy tiếp tục ghi nhật ký đầy đủ."
        elif today == row.due_date:
            kind = "CHECKIN_DUE"
            title = "Đã đến ngày check-in"
            body = "Hãy cập nhật cân nặng và cảm nhận để hệ thống đánh giá tiến độ."
        elif row.due_date < today <= row.grace_until:
            kind = "CHECKIN_LATE"
            title = "Bạn chưa hoàn tất check-in"
            body = f"Bạn vẫn có thể gửi báo cáo đến hết ngày {row.grace_until}."
        if not kind:
            continue
        key = f"checkin:{row.id}:{kind}"
        exists = db.query(Notification).filter(Notification.dedupe_key == key).first()  # type: ignore
        if exists:
            continue
        db.add(Notification(
            user_id=row.user_id, type=kind, title=title, body=body, dedupe_key=key
        ))
        created += 1
    return created


async def scheduler_loop() -> None:
    """Job bền vững theo DB: reconcile kỳ quá hạn và xử lý feedback đang chờ."""
    from app.database import SessionLocal

    await asyncio.sleep(settings.PLAN_CHECKIN_DELAY_SECONDS)
    while True:
        db = SessionLocal()
        try:
            user_ids = [r[0] for r in db.query(User.id).all()]
        except Exception:
            logger.exception("Job check-in 14 ngày lỗi khi lấy danh sách user")
            user_ids = []
        finally:
            db.close()

        # Xử lý và commit từng user một để không giữ khóa nhiều user cùng lúc
        for uid in user_ids:
            u_db = SessionLocal()
            try:
                u = _lock_user(u_db, uid)
                if u is not None:
                    reconcile_overdue_checkin(u_db, u)
                u_db.commit()
            except Exception:
                u_db.rollback()
                logger.exception("Job check-in 14 ngày gặp lỗi cho user %s", uid)
            finally:
                u_db.close()

        n_db = SessionLocal()
        try:
            create_due_notifications(n_db)
            n_db.commit()
            process_pending_feedback(n_db)
        except Exception:
            n_db.rollback()
            logger.exception("Job check-in 14 ngày gặp lỗi khi tạo thông báo/feedback")
        finally:
            n_db.close()
        await asyncio.sleep(settings.PLAN_CHECKIN_INTERVAL_MINUTES * 60)
