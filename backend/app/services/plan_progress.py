"""Lưu tiến độ ngày và đồng bộ nhật ký từ lộ trình theo cách idempotent."""

from datetime import date, datetime, time, timedelta, timezone
import re
from typing import Any, cast

from sqlalchemy import func
from sqlalchemy.orm import Session, object_session

from app.config import settings
from app.services import training_tracking as training
from app.models import (
    ActivityLog,
    Exercise,
    MealLog,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    PlanDailyProgress,
    User,
)
from app.services.body_metrics import latest_body_metric
from app.services.calorie import calories_burned


ITEM_KEYS = ("meal:0", "meal:1", "meal:2", "meal:3", "exercise")
MEAL_TYPES = {
    "sáng": "BREAKFAST",
    "trưa": "LUNCH",
    "tối": "DINNER",
    "phụ": "SNACK",
}
LOCAL_TIMEZONE = timezone(timedelta(hours=7))
# Bỏ bữa chính vẫn đạt ngày nếu tổng đã ăn (gồm bữa phụ) từ mức này của mục tiêu kcal.
ENOUGH_KCAL_RATIO = 0.9
LEGACY_DURATION_PATTERN = re.compile(
    r"(?P<value>\d+(?:[.,]\d+)?)\s*(?:phút|phut|minutes?|mins?)",
    re.IGNORECASE,
)
LEGACY_CALORIES_PATTERN = re.compile(
    r"(?P<value>\d+(?:[.,]\d+)?)\s*kcal",
    re.IGNORECASE,
)


def today_vn() -> date:
    """Trả về ngày hôm nay theo giờ Việt Nam (Asia/Bangkok / UTC+7)."""
    return datetime.now(LOCAL_TIMEZONE).date()


def _ordered_items(values: list[str]) -> list[str]:
    selected = set(values)
    unknown = selected.difference(ITEM_KEYS)
    if unknown:
        raise ValueError("Mục tiến độ không hợp lệ")
    return [key for key in ITEM_KEYS if key in selected]


def _meal_type(value: str) -> str:
    normalized = value.strip().casefold()
    for label, result in MEAL_TYPES.items():
        if label in normalized:
            return result
    return "LUNCH"


def _exercise_data(day: dict) -> tuple[str, int, float]:
    exercise = day.get("exercise")
    if isinstance(exercise, dict):
        return (
            str(exercise.get("name") or "Vận động theo lộ trình"),
            int(exercise.get("duration_min") or 0),
            float(exercise.get("calories_kcal") or 0),
        )
    if not exercise:
        return "Vận động theo lộ trình", 0, 0.0

    text = str(exercise).strip()
    duration_match = LEGACY_DURATION_PATTERN.search(text)
    calories_match = LEGACY_CALORIES_PATTERN.search(text)
    duration = int(float(duration_match.group("value").replace(",", "."))) if duration_match else 0
    calories = float(calories_match.group("value").replace(",", ".")) if calories_match else 0.0
    metric_starts = [
        match.start() for match in (duration_match, calories_match) if match is not None
    ]
    name = text[:min(metric_starts)].rstrip(" ---·,:") if metric_starts else text
    return name or "Vận động theo lộ trình", duration, calories


def _resolve_exercise_data(
    db: Session,
    user: User,
    day: dict,
) -> tuple[str, int, float]:
    """Bóc tách thông tin bài tập và tự ước tính kcal từ MET nếu dữ liệu thiếu calo."""
    name, duration, calories = _exercise_data(day)
    if calories > 0 or duration <= 0:
        return name, duration, calories

    # Tìm MET phù hợp theo tên bài tập
    met: float = 3.5  # Mặc định mức vận động vừa phải (đi bộ vừa)
    normalized_name = name.strip().casefold()
    exercise_row = (
        db.query(Exercise)
        .filter(func.lower(Exercise.name) == normalized_name)
        .first()
    )
    if exercise_row is None:
        all_exercises = db.query(Exercise).all()
        for ex in all_exercises:
            ex_name = (ex.name or "").casefold()
            if ex_name and (ex_name in normalized_name or normalized_name in ex_name):
                exercise_row = ex
                break

    if exercise_row is not None and exercise_row.met_value:
        met = float(exercise_row.met_value)

    # Lấy cân nặng người dùng
    metric = latest_body_metric(db, user.id)
    weight_kg = (
        float(metric.weight_kg)
        if metric and metric.weight_kg is not None
        else 60.0
    )

    computed_kcal = calories_burned(met, weight_kg, duration)
    return name, duration, computed_kcal


def _context(
    db: Session,
    user: User,
    plan_id,
    progress_date: date,
    today: date,
    *,
    lock_plan: bool = False,
) -> tuple[NutritionPlan, PlanCheckin, PlanCheckinSeries, dict, int]:
    if progress_date > today:
        raise ValueError("Không thể cập nhật tiến độ ngày tương lai")

    query = db.query(NutritionPlan).filter(
        NutritionPlan.id == plan_id,  # type: ignore
        NutritionPlan.user_id == user.id,  # type: ignore
    )
    if lock_plan:
        query = query.populate_existing().with_for_update()
    plan = query.first()
    if plan is None:
        raise LookupError("Không tìm thấy lộ trình")

    from app.services import guardrails, plan_access
    access = plan_access.get_plan_access(db, user, plan=plan)
    if not access["can_use_current_plan"]:
        raise PermissionError(access["message"] or "Lộ trình hiện tại đang bị khóa theo quy trình duyệt y tế.")
    safety = guardrails.active_plan_safety_status(db, user, plan)
    if not safety["allowed"]:
        raise RuntimeError(safety["message"] or "Lộ trình hiện tại không còn an toàn với hồ sơ; vui lòng tạo lại lộ trình mới.")

    checkin = db.query(PlanCheckin).filter(
        PlanCheckin.user_id == user.id,
        PlanCheckin.plan_id == plan.id,
        PlanCheckin.start_date <= progress_date,  # type: ignore
        PlanCheckin.period_end >= progress_date,  # type: ignore
    ).order_by(PlanCheckin.period_number.desc()).first()  # type: ignore
    if checkin is None:
        raise ValueError("Ngày này không thuộc Đợt hiện tại của lộ trình")
    if checkin.status != "OPEN":
        raise RuntimeError("Đợt này đã khóa và không còn nhận thay đổi")

    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()  # type: ignore
    if series.status != "ACTIVE":
        raise RuntimeError("Chương trình không còn hoạt động")

    days = (plan.content or {}).get("days") or []
    if not days:
        raise ValueError("Lộ trình không có thực đơn")
    template_index = (progress_date - (plan.start_date if (plan.content or {}).get("schedule_version") == 1 else series.started_at)).days % len(days)
    return plan, checkin, series, training.overlay(db, user, progress_date, days[template_index]), template_index


def _source_logs(db: Session, progress_id) -> tuple[list[MealLog], list[ActivityLog]]:
    meals = db.query(MealLog).filter(
        MealLog.source_type == "PLAN",  # type: ignore
        MealLog.source_progress_id == progress_id,
    ).all()
    activities = db.query(ActivityLog).filter(
        ActivityLog.source_type == "PLAN",  # type: ignore
        ActivityLog.source_progress_id == progress_id,
    ).all()
    return meals, activities


def _actual_activity_totals_for_date(
    db: Session,
    user: User,
    progress_date: date,
) -> tuple[float, int]:
    """Tổng kcal và thời gian vận động thực tế trong ngày (MANUAL + MOBILE, trừ log PLAN)."""
    local_start = datetime.combine(progress_date, time.min, tzinfo=LOCAL_TIMEZONE)
    local_end = local_start + timedelta(days=1)
    row = db.query(
        func.coalesce(func.sum(ActivityLog.calories_burned), 0),
        func.coalesce(func.sum(ActivityLog.duration_min), 0),
    ).filter(
        ActivityLog.user_id == user.id,  # type: ignore[arg-type]
        (ActivityLog.source_type != "PLAN") | (ActivityLog.source_type.is_(None)),  # type: ignore[arg-type]
        func.coalesce(ActivityLog.started_at, ActivityLog.logged_at) >= local_start,
        func.coalesce(ActivityLog.started_at, ActivityLog.logged_at) < local_end,
    ).one()
    return float(row[0] or 0), int(row[1] or 0)


def _mobile_activity_for_date(
    db: Session,
    user: User,
    progress_date: date,
) -> ActivityLog | None:
    """Lấy log App của ngày thực tế; log này được giữ lại dù người dùng bỏ tick."""
    local_start = datetime.combine(progress_date, time.min, tzinfo=LOCAL_TIMEZONE)
    local_end = local_start + timedelta(days=1)
    return db.query(ActivityLog).filter(
        ActivityLog.user_id == user.id,  # type: ignore[arg-type]
        ActivityLog.source_type == "MOBILE",  # type: ignore[arg-type]
        func.coalesce(ActivityLog.started_at, ActivityLog.logged_at) >= local_start,
        func.coalesce(ActivityLog.started_at, ActivityLog.logged_at) < local_end,
    ).order_by(ActivityLog.id.desc()).first()  # type: ignore[arg-type]


def _manual_activities_for_date(
    db: Session,
    user: User,
    progress_date: date,
) -> list[ActivityLog]:
    """Buổi tập tự ghi, gồm bài có sẵn và bài tự nhập, theo giờ Việt Nam."""
    local_start = datetime.combine(progress_date, time.min, tzinfo=LOCAL_TIMEZONE)
    local_end = local_start + timedelta(days=1)
    return db.query(ActivityLog).filter(
        ActivityLog.user_id == user.id,  # type: ignore[arg-type]
        ActivityLog.source_type == "MANUAL",  # type: ignore[arg-type]
        func.coalesce(ActivityLog.started_at, ActivityLog.logged_at) >= local_start,
        func.coalesce(ActivityLog.started_at, ActivityLog.logged_at) < local_end,
    ).all()


def _mobile_plan_context(
    db: Session,
    user: User,
    progress_date: date,
    *,
    lock_plan: bool = False,
) -> tuple[NutritionPlan, PlanCheckin, PlanCheckinSeries, dict] | None:
    # Ưu tiên kỳ OPEN thuộc chương trình ACTIVE (tránh lấy nhầm kỳ cũ đã CANCELLED khi tạo lại lộ trình cùng ngày)
    checkin = (
        db.query(PlanCheckin)
        .join(PlanCheckinSeries, PlanCheckinSeries.id == PlanCheckin.series_id)  # type: ignore[arg-type]
        .filter(
            PlanCheckin.user_id == user.id,
            PlanCheckin.status == "OPEN",  # type: ignore[arg-type]
            PlanCheckinSeries.status == "ACTIVE",  # type: ignore[arg-type]
            PlanCheckin.start_date <= progress_date,  # type: ignore[arg-type]
            PlanCheckin.period_end >= progress_date,  # type: ignore[arg-type]
        )
        .order_by(PlanCheckin.created_at.desc(), PlanCheckin.period_number.desc())  # type: ignore[arg-type]
        .first()
    )
    if checkin is None:
        checkin = db.query(PlanCheckin).filter(
            PlanCheckin.user_id == user.id,
            PlanCheckin.start_date <= progress_date,  # type: ignore[arg-type]
            PlanCheckin.period_end >= progress_date,  # type: ignore[arg-type]
        ).order_by(PlanCheckin.created_at.desc(), PlanCheckin.period_number.desc()).first()  # type: ignore[arg-type]
    if checkin is None:
        return None

    series = db.query(PlanCheckinSeries).filter(
        PlanCheckinSeries.id == cast(Any, checkin.series_id)
    ).first()
    query = db.query(NutritionPlan).filter(
        NutritionPlan.id == cast(Any, checkin.plan_id),
        NutritionPlan.user_id == user.id,
    )
    if lock_plan:
        query = query.populate_existing().with_for_update()
    plan = query.first()
    if series is None or plan is None:
        return None

    days = (plan.content or {}).get("days") or []
    if not days:
        return None
    template_index = (progress_date - (plan.start_date if (plan.content or {}).get("schedule_version") == 1 else series.started_at)).days % len(days)
    return plan, checkin, series, days[template_index]


def mobile_exercise_status(
    db: Session,
    user: User,
    progress_date: date,
    actual_kcal: float,
    *,
    auto_checked: bool = False,
) -> dict | None:
    """Trả trạng thái mục vận động để App hiển thị, không tự ghi dữ liệu."""
    context = _mobile_plan_context(db, user, progress_date)
    if context is None:
        return None
    plan, checkin, series, day = context
    if training.state_on(db, user, progress_date) is not None:
        return None
    from app.services import guardrails, plan_access
    if not plan_access.get_plan_access(db, user, plan=plan)["can_use_current_plan"]:
        return None
    if not guardrails.active_plan_safety_status(db, user, plan)["allowed"]:
        return None
    exercise_name, _, plan_kcal = _resolve_exercise_data(db, user, day)
    required_kcal = max(float(settings.MOBILE_EXERCISE_MIN_KCAL), plan_kcal)

    progress = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.user_id == user.id,
        PlanDailyProgress.plan_id == plan.id,
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == progress_date,  # type: ignore[arg-type]
    ).first()
    checked = bool(progress and "exercise" in (progress.checked_items or []))
    source: str | None = None
    if progress is not None and checked:
        linked_mobile = db.query(ActivityLog).filter(
            ActivityLog.source_type == "MOBILE",  # type: ignore[arg-type]
            ActivityLog.source_progress_id == progress.id,
            ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
        ).first()
        source = "MOBILE" if linked_mobile is not None else "PLAN"

    eligible = checkin.status == "OPEN" and series.status == "ACTIVE"
    if series.status != "ACTIVE":
        reason = "PROGRAM_INACTIVE"
    elif checkin.status != "OPEN":
        reason = "CHECKIN_CLOSED"
    elif auto_checked:
        reason = "AUTO_CHECKED"
    elif checked:
        reason = "ALREADY_CHECKED"
    elif actual_kcal >= required_kcal:
        reason = "TARGET_REACHED"
    else:
        reason = "BELOW_TARGET"

    return {
        "exercise_name": exercise_name,
        "required_kcal": round(required_kcal, 1),
        "plan_kcal": round(plan_kcal, 1),
        "actual_kcal": round(actual_kcal, 1),
        "remaining_kcal": round(max(required_kcal - actual_kcal, 0), 1),
        "progress_date": progress_date,
        "checked": checked,
        "auto_checked": auto_checked,
        "eligible": eligible,
        "reason": reason,
        "source": source,
    }


def sync_mobile_exercise(
    db: Session,
    user: User,
    mobile_log: ActivityLog,
    progress_date: date,
    *,
    allow_uncheck: bool = False,
) -> dict | None:
    """Dùng kcal App làm bằng chứng và tự tick khi đạt ngưỡng, trong transaction caller."""
    initial = mobile_exercise_status(
        db, user, progress_date, float(mobile_log.calories_burned or 0)
    )
    if initial is None or not initial["eligible"]:
        return initial

    should_auto_check = (
        not initial["checked"]
        and initial["actual_kcal"] >= initial["required_kcal"]
    )
    threshold_kcal = float(initial.get("plan_kcal") or initial["required_kcal"])
    should_uncheck_mobile = (
        allow_uncheck
        and initial["checked"]
        and initial.get("source") == "MOBILE"
        and initial["actual_kcal"] < threshold_kcal
    )
    if initial["checked"] or should_auto_check or should_uncheck_mobile:
        context = _mobile_plan_context(db, user, progress_date)
        if context is None:
            return initial
        plan, checkin, _, _ = context
        progress = db.query(PlanDailyProgress).filter(
            PlanDailyProgress.checkin_id == checkin.id,
            PlanDailyProgress.progress_date == progress_date,  # type: ignore[arg-type]
        ).with_for_update().first()
        checked_items = (
            list(cast(list[str], progress.checked_items))
            if progress is not None else []
        )
        if should_auto_check and "exercise" not in checked_items:
            checked_items.append("exercise")
        elif should_uncheck_mobile and "exercise" in checked_items:
            checked_items = [k for k in checked_items if k != "exercise"]
        save_progress(
            db,
            user,
            plan.id,
            progress_date,
            checked_items,
            today=progress_date,
        )

    return mobile_exercise_status(
        db,
        user,
        progress_date,
        float(mobile_log.calories_burned or 0),
        auto_checked=should_auto_check,
    )


def _diary_items(progress: PlanDailyProgress) -> list[str]:
    """Ô bữa ăn được tick nhờ món người dùng tự ghi trong Nhật ký (không phải bản ghi tạo từ Lộ trình)."""
    session = object_session(progress)
    if session is None or progress.id is None:
        return []
    keys = session.query(MealLog.source_item_key).filter(
        MealLog.source_progress_id == progress.id,  # type: ignore[arg-type]
        MealLog.source_type != "PLAN",  # type: ignore[arg-type]
        MealLog.source_item_key.isnot(None),  # type: ignore[union-attr]
    ).distinct().all()
    activity_keys = session.query(ActivityLog.source_item_key).filter(
        ActivityLog.source_progress_id == progress.id,  # type: ignore[arg-type]
        ActivityLog.source_type == "MANUAL",  # type: ignore[arg-type]
        ActivityLog.source_item_key.isnot(None),  # type: ignore[union-attr]
    ).distinct().all()
    return sorted({k for (k,) in keys} | {k for (k,) in activity_keys})


def _to_dict(
    progress: PlanDailyProgress,
    *,
    kcal_intake_delta: float = 0,
    kcal_burned_delta: float = 0,
) -> dict:
    return {
        "id": progress.id,
        "plan_id": progress.plan_id,
        "checkin_id": progress.checkin_id,
        "progress_date": progress.progress_date,
        "template_day_index": progress.template_day_index,
        "checked_items": progress.checked_items or [],
        "skipped_items": getattr(progress, "skipped_items", None) or [],
        "diary_items": _diary_items(progress),
        "status": progress.status,
        "kcal_intake_delta": round(kcal_intake_delta, 2),
        "kcal_burned_delta": round(kcal_burned_delta, 2),
    }


def save_progress(
    db: Session,
    user: User,
    plan_id,
    progress_date: date,
    checked_items: list[str],
    *,
    today: date | None = None,
) -> dict:
    """Upsert tiến độ và biến đổi log tương ứng trong transaction của caller."""
    today = today or today_vn()
    plan, checkin, series, day, template_index = _context(
        db, user, plan_id, progress_date, today, lock_plan=True
    )
    desired = _ordered_items(checked_items)
    if "meal:3" in desired and len(day.get("meals") or []) < 4:
        raise ValueError("Ngày này không có bữa phụ trong lộ trình.")

    progress = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == progress_date,  # type: ignore
    ).with_for_update().first()
    if progress is None:
        progress = PlanDailyProgress(
            user_id=user.id,
            series_id=series.id,
            checkin_id=checkin.id,
            plan_id=plan.id,
            progress_date=progress_date,
            template_day_index=template_index,
            checked_items=[],
            status="IN_PROGRESS",
        )
        db.add(progress)
        db.flush()
    advanced = day.get("training")
    if advanced is not None:
        desired = [key for key in desired if key != "exercise"]
        if advanced["session"] and advanced["complete"]:
            desired.append("exercise")
        progress.status = "IN_PROGRESS"
        progress.completed_at = None
    old_meals, old_activities = _source_logs(db, progress.id)
    old_intake = sum(float(row.calories_kcal or 0) for row in old_meals)
    old_burned = sum(float(row.calories_burned or 0) for row in old_activities)
    meal_by_key = {str(row.source_item_key): row for row in old_meals}
    activity_by_key = {str(row.source_item_key): row for row in old_activities}

    desired_set = set(desired)
    linked_mobile = db.query(ActivityLog).filter(
        ActivityLog.source_type == "MOBILE",  # type: ignore[arg-type]
        ActivityLog.source_progress_id == progress.id,
        ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
    ).first()
    if "exercise" not in desired_set and linked_mobile is not None:
        setattr(linked_mobile, "source_progress_id", None)
        linked_mobile.source_item_key = None
    manual_activities = _manual_activities_for_date(db, user, progress_date)
    if "exercise" not in desired_set:
        for manual in manual_activities:
            if getattr(manual, "source_progress_id", None) == progress.id:
                setattr(manual, "source_progress_id", None)
                manual.source_item_key = None
    for row in old_meals:
        if row.source_item_key not in desired_set:
            db.delete(row)
    for row in old_activities:
        if advanced is not None or row.source_item_key not in desired_set:
            db.delete(row)

    meals = day.get("meals") or []
    for index, meal in enumerate(meals[:4]):
        key = f"meal:{index}"
        mtype = _meal_type(str(meal.get("type") or ""))
        actual_meals = (
            db.query(MealLog)
            .filter(
                MealLog.user_id == user.id,
                MealLog.log_date == progress_date,  # type: ignore[arg-type]
                MealLog.meal_type == mtype,
                MealLog.source_type != "PLAN",
            )
            .all()
        )
        existing_plan_meal = meal_by_key.get(key)

        if key not in desired_set:
            for am in actual_meals:
                if getattr(am, "source_progress_id", None) == progress.id:
                    setattr(am, "source_progress_id", None)
                    am.source_item_key = None
            continue

        if actual_meals:
            if existing_plan_meal is not None:
                db.delete(existing_plan_meal)
            for am in actual_meals:
                setattr(am, "source_progress_id", progress.id)
                am.source_item_key = key
        elif existing_plan_meal is None:
            db.add(MealLog(
                user_id=user.id,
                meal_type=mtype,
                quantity=1,
                calories_kcal=float(meal.get("kcal") or 0),
                log_date=progress_date,
                source_type="PLAN",
                source_progress_id=progress.id,
                source_item_key=key,
                item_name_snapshot=str(meal.get("name") or "Bữa ăn theo lộ trình"),
            ))

    if "exercise" in desired_set and advanced is None:
        name, duration, calories = _resolve_exercise_data(db, user, day)
        started_at = datetime.combine(progress_date, time(hour=12), tzinfo=LOCAL_TIMEZONE)
        existing_activity = activity_by_key.get("exercise")
        mobile_activity = _mobile_activity_for_date(db, user, progress_date)
        actual_kcal, _ = _actual_activity_totals_for_date(db, user, progress_date)
        if actual_kcal >= calories and calories > 0:
            if existing_activity is not None:
                db.delete(existing_activity)
            for real_log in ([mobile_activity] if mobile_activity is not None else []) + manual_activities:
                setattr(real_log, "source_progress_id", progress.id)
                real_log.source_item_key = "exercise"
        else:
            for real_log in ([mobile_activity] if mobile_activity is not None else []) + manual_activities:
                if getattr(real_log, "source_progress_id", None) == progress.id:
                    setattr(real_log, "source_progress_id", None)
                    real_log.source_item_key = None

            top_up_kcal = max(round(calories - actual_kcal, 1), 0.0)
            if top_up_kcal > 0:
                if existing_activity is not None:
                    existing_activity.duration_min = duration
                    existing_activity.calories_burned = top_up_kcal
                    existing_activity.item_name_snapshot = name
                    setattr(
                        existing_activity,
                        "ended_at",
                        started_at + timedelta(minutes=duration) if duration else None,
                    )
                else:
                    db.add(ActivityLog(
                        user_id=user.id,
                        duration_min=duration,
                        calories_burned=top_up_kcal,
                        started_at=started_at,
                        ended_at=started_at + timedelta(minutes=duration) if duration else None,
                        source_type="PLAN",
                        source_progress_id=progress.id,
                        source_item_key="exercise",
                        item_name_snapshot=name,
                    ))
            elif existing_activity is not None:
                db.delete(existing_activity)
    else:
        mobile_activity = _mobile_activity_for_date(db, user, progress_date)
        for real_log in ([mobile_activity] if mobile_activity is not None else []) + manual_activities:
            if getattr(real_log, "source_progress_id", None) == progress.id:
                setattr(real_log, "source_progress_id", None)
                real_log.source_item_key = None

    progress.checked_items = desired  # type: ignore
    # Bữa đã tick thì không còn là bữa bỏ
    progress.skipped_items = [k for k in (getattr(progress, "skipped_items", None) or []) if k not in desired]  # type: ignore
    progress.updated_at = datetime.now(timezone.utc)  # type: ignore
    db.flush()
    new_meals, new_activities = _source_logs(db, progress.id)
    new_intake = sum(float(row.calories_kcal or 0) for row in new_meals)
    new_burned = sum(float(row.calories_burned or 0) for row in new_activities)
    return _to_dict(
        progress,
        kcal_intake_delta=new_intake - old_intake,
        kcal_burned_delta=new_burned - old_burned,
    )


def set_meal_skipped(
    db: Session,
    user: User,
    plan_id,
    progress_date: date,
    slot: int,
    skipped: bool,
    *,
    today: date | None = None,
) -> dict:
    """Đánh dấu bỏ/không bỏ một bữa chính. Bữa đã hoàn thành thì không bỏ được."""
    today = today or today_vn()
    # Khóa chung theo người dùng: đổi plan hoặc gửi song song không vượt giới hạn.
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    plan, checkin, series, _day, template_index = _context(db, user, plan_id, progress_date, today, lock_plan=True)
    if slot not in (0, 1, 2):
        raise ValueError("Chỉ có thể bỏ ba bữa chính.")
    key = f"meal:{slot}"
    progress = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == progress_date,  # type: ignore
    ).with_for_update().first()
    if progress is None:
        progress = PlanDailyProgress(
            user_id=user.id, series_id=series.id, checkin_id=checkin.id, plan_id=plan.id,
            progress_date=progress_date, template_day_index=template_index,
            checked_items=[], skipped_items=[], status="IN_PROGRESS",
        )
        db.add(progress)
        db.flush()
    if skipped and key in (progress.checked_items or []):
        raise RuntimeError("Bữa này đã hoàn thành nên không thể đánh dấu bỏ bữa.")
    from app.services import meal_skip_safety
    if skipped and key not in (progress.skipped_items or []):
        events = meal_skip_safety.events_for(db, user, today)
        if events.get((progress_date,slot)) is False:
            raise RuntimeError('Bữa này đã có thực phẩm trong Nhật ký. Hãy kiểm tra dữ liệu thực tế trước khi đánh dấu bỏ bữa.')
        current_safety = meal_skip_safety.evaluate(events)
        events[(progress_date,slot)] = True
        projected = meal_skip_safety.evaluate(events)
        if current_safety['blocked'] or projected['maximum_streak'] > max(4,current_safety['maximum_streak']):
            raise RuntimeError('Tạm khóa bỏ thêm bữa do chuỗi bỏ bữa liên tiếp. Bạn vẫn có thể hủy dấu bỏ bữa hoặc ghi thực phẩm đã ăn trong Nhật ký; hãy liên hệ chuyên viên nếu khó duy trì bữa ăn.')
    current = [k for k in (progress.skipped_items or []) if k != key]
    progress.skipped_items = sorted({*current, key}) if skipped else current  # type: ignore
    db.flush()
    result = _to_dict(progress)
    result['skip_safety'] = meal_skip_safety.status(db,user,today=today)
    result["warning"] = (
        (result['skip_safety']['message'] or "Bạn đã bỏ bữa. Ngày hôm nay chỉ được tính hoàn thành nếu bữa phụ bù đủ năng lượng.") if skipped else None
    )
    return result


def exercise_required(day: dict) -> bool:
    exercise = day.get("exercise")
    return bool(exercise) and not (isinstance(exercise, dict) and exercise.get("optional"))


def day_goal_met(day: dict, checked: list[str], eaten_kcal: float, target_kcal: float) -> bool:
    """Buổi tập chính bắt buộc (ngày nghỉ/tập nhẹ thì không); ăn đủ 3 bữa chính hoặc đủ năng lượng."""
    if day.get("training") and not day["training"]["complete"]:
        return False
    if exercise_required(day) and "exercise" not in checked:
        return False
    mains = [f"meal:{i}" for i in range(min(3, len(day.get("meals") or [])))]
    if mains and all(key in checked for key in mains):
        return True
    return target_kcal > 0 and eaten_kcal >= target_kcal * ENOUGH_KCAL_RATIO


def complete_progress(
    db: Session,
    user: User,
    plan_id,
    progress_date: date,
    checked_items: list[str],
    *,
    today: date | None = None,
) -> dict:
    result = save_progress(
        db, user, plan_id, progress_date, checked_items, today=today
    )
    progress = db.query(PlanDailyProgress).filter(PlanDailyProgress.id == result["id"]).one()  # type: ignore
    plan, _, _, day, _ = _context(db, user, plan_id, progress_date, today or today_vn())
    eaten = sum(float(row[0] or 0) for row in db.query(MealLog.calories_kcal).filter(
        MealLog.user_id == user.id, MealLog.log_date == progress_date).all())  # type: ignore
    target = float(plan.daily_kcal_target or sum(float(m.get("kcal") or 0) for m in (day.get("meals") or [])[:3]))
    goal_met = day_goal_met(day, result["checked_items"], eaten, target)
    if day.get("training") and not goal_met:
        raise RuntimeError("Cần đạt tiêu chí ăn uống và hoàn thành đủ mọi hiệp của buổi tập nâng cao để hoàn thành ngày.")
    progress.status = "COMPLETED"
    progress.completed_at = datetime.now(timezone.utc)
    progress.updated_at = datetime.now(timezone.utc)
    db.flush()
    return {**result, "status": "COMPLETED", "goal_met": goal_met}


def reset_progress(
    db: Session,
    user: User,
    plan_id,
    progress_date: date,
    *,
    today: date | None = None,
) -> dict:
    today = today or today_vn()
    plan, checkin, series, _, template_index = _context(db, user, plan_id, progress_date, today, lock_plan=True)
    progress = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == progress_date,  # type: ignore
    ).with_for_update().first()
    if progress is None:
        progress = PlanDailyProgress(
            user_id=user.id,
            series_id=series.id,
            checkin_id=checkin.id,
            plan_id=plan.id,
            progress_date=progress_date,
            template_day_index=template_index,
            checked_items=[],
            status="IN_PROGRESS",
        )
        db.add(progress)
        db.flush()
        return _to_dict(progress)
    meals, activities = _source_logs(db, progress.id)
    linked_mobile = db.query(ActivityLog).filter(
        ActivityLog.source_type == "MOBILE",  # type: ignore[arg-type]
        ActivityLog.source_progress_id == progress.id,
        ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
    ).first()
    intake = sum(float(row.calories_kcal or 0) for row in meals)
    burned = sum(float(row.calories_burned or 0) for row in activities)
    for row in [*meals, *activities]:
        db.delete(row)
    if linked_mobile is not None:
        setattr(linked_mobile, "source_progress_id", None)
        linked_mobile.source_item_key = None
    progress.checked_items = []  # type: ignore
    progress.status = "IN_PROGRESS"  # type: ignore
    progress.completed_at = None  # type: ignore
    progress.updated_at = datetime.now(timezone.utc)  # type: ignore
    db.flush()
    return _to_dict(
        progress,
        kcal_intake_delta=-intake,
        kcal_burned_delta=-burned,
    )


def list_progress(db: Session, user: User, checkin: PlanCheckin) -> list[dict]:
    rows = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.user_id == user.id,
        PlanDailyProgress.checkin_id == checkin.id,
    ).order_by(PlanDailyProgress.progress_date).all()  # type: ignore
    return [_to_dict(row) for row in rows]


def program_days(db: Session, user: User, series_id) -> list[dict]:
    """Tiến độ gọn của mọi ngày trong cả chương trình (mọi Đợt) cho màn hình toàn bộ lộ trình."""
    rows = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.user_id == user.id,
        PlanDailyProgress.series_id == series_id,
    ).order_by(PlanDailyProgress.progress_date).all()  # type: ignore
    return [
        {
            "progress_date": row.progress_date,
            "count": len([key for key in (row.checked_items or []) if key != "meal:3"]),
            "status": row.status,
        }
        for row in rows
    ]


def get_progress(
    db: Session,
    user: User,
    plan_id,
    progress_date: date,
    *,
    today: date | None = None,
) -> dict:
    today = today or today_vn()
    plan, checkin, _, _, template_index = _context(db, user, plan_id, progress_date, today)
    row = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.user_id == user.id,
        PlanDailyProgress.plan_id == plan.id,
        PlanDailyProgress.checkin_id == checkin.id,
        PlanDailyProgress.progress_date == progress_date,  # type: ignore
    ).first()
    if row is not None:
        return _to_dict(row)
    return {
        "id": None,
        "plan_id": plan.id,
        "checkin_id": checkin.id,
        "progress_date": progress_date,
        "template_day_index": template_index,
        "checked_items": [],
        "skipped_items": [],
        "diary_items": [],
        "status": "IN_PROGRESS",
        "kcal_intake_delta": 0,
        "kcal_burned_delta": 0,
    }


def sync_meal_log_with_plan(
    db: Session,
    user: User,
    meal_log: MealLog,
    progress_date: date | None = None,
) -> dict | None:
    """Tự động tick mục bữa ăn tương ứng trong Lộ trình khi người dùng lưu món ăn."""
    pdate = progress_date or meal_log.log_date or today_vn()
    mtype = str(meal_log.meal_type or "").upper()
    type_to_key = {
        "BREAKFAST": "meal:0",
        "LUNCH": "meal:1",
        "DINNER": "meal:2",
        "SNACK": "meal:3",
    }
    target_key = type_to_key.get(mtype)
    if not target_key:
        return None

    context = _mobile_plan_context(db, user, pdate, lock_plan=True)
    if context is None:
        return None

    plan, checkin, series, current_day = context
    if series.status != "ACTIVE" or checkin.status != "OPEN":
        return None
    # Lộ trình mới có 3 bữa chính; món phụ hiện trong danh sách Nhật ký, không tick ô không tồn tại.
    if mtype == "SNACK" and len(current_day.get("meals") or []) < 4:
        return None
    from app.services import guardrails, plan_access
    if not plan_access.get_plan_access(db, user, plan=plan)["can_use_current_plan"]:
        return None
    if not guardrails.active_plan_safety_status(db, user, plan)["allowed"]:
        return None

    progress = (
        db.query(PlanDailyProgress)
        .filter(
            PlanDailyProgress.checkin_id == checkin.id,
            PlanDailyProgress.progress_date == pdate,  # type: ignore[arg-type]
        )
        .with_for_update()
        .first()
    )

    checked_items = (
        list(cast(list[str], progress.checked_items))
        if progress is not None else []
    )
    already_checked = target_key in checked_items
    if not already_checked:
        checked_items.append(target_key)

    save_progress(
        db,
        user,
        plan.id,
        pdate,
        checked_items,
        today=pdate,
    )

    return {
        "plan_id": plan.id,
        "item_key": target_key,
        "auto_checked": not already_checked,
        "progress_date": str(pdate),
    }


def sync_activity_log_with_plan(
    db: Session,
    user: User,
    activity_date: date | None = None,
) -> dict | None:
    """Đồng bộ tiến độ mục vận động từ tổng kcal/phút cộng dồn trong ngày của Nhật ký.

    - Nhật ký đạt ngưỡng → tự tick.
    - Tick do người dùng tự bấm (còn log PLAN bù kcal) → giữ tick, chỉ tính lại phần bù
      để tổng tiêu hao không bị đếm trùng.
    - Tick do Nhật ký mà tổng tụt dưới ngưỡng (xóa bớt buổi tập) → bỏ tick.
    - Ngày tương lai → bỏ qua, không tick trước.
    """
    today = today_vn()
    pdate = activity_date or today
    if pdate > today:
        return None
    context = _mobile_plan_context(db, user, pdate)
    if context is None:
        return None

    plan, checkin, series, day = context
    if training.state_on(db, user, pdate) is not None:
        return None
    if series.status != "ACTIVE" or checkin.status != "OPEN":
        return None
    from app.services import guardrails, plan_access
    if not plan_access.get_plan_access(db, user, plan=plan)["can_use_current_plan"]:
        return None
    if not guardrails.active_plan_safety_status(db, user, plan)["allowed"]:
        return None

    if isinstance(day.get("exercise"), dict) and day["exercise"].get("type") == "REST":
        return None
    _, target_minutes, target_kcal = _resolve_exercise_data(db, user, day)
    total_burned_kcal, total_minutes = _actual_activity_totals_for_date(db, user, pdate)

    if target_kcal > 0:
        achieved = total_burned_kcal >= target_kcal
    elif target_minutes > 0:
        achieved = total_minutes >= target_minutes
    else:
        achieved = total_burned_kcal > 0

    progress = (
        db.query(PlanDailyProgress)
        .filter(
            PlanDailyProgress.checkin_id == checkin.id,
            PlanDailyProgress.progress_date == pdate,  # type: ignore[arg-type]
        )
        .with_for_update()
        .first()
    )
    checked_items = (
        list(cast(list[str], progress.checked_items))
        if progress is not None else []
    )
    was_checked = "exercise" in checked_items
    manual_tick = progress is not None and was_checked and db.query(ActivityLog.id).filter(
        ActivityLog.source_type == "PLAN",  # type: ignore[arg-type]
        ActivityLog.source_progress_id == progress.id,
        ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
    ).first() is not None

    if achieved and not was_checked:
        checked_items.append("exercise")
        save_progress(db, user, plan.id, pdate, checked_items, today=today)
    elif manual_tick:
        # Giữ nguyên tick tay; save_progress tính lại kcal bù = mục tiêu - nhật ký (hoặc bỏ bù nếu đã đủ)
        save_progress(db, user, plan.id, pdate, checked_items, today=today)
    elif not achieved and not manual_tick and progress is not None:
        if was_checked:
            checked_items = [k for k in checked_items if k != "exercise"]
            save_progress(db, user, plan.id, pdate, checked_items, today=today)
        else:
            db.query(ActivityLog).filter(
                ActivityLog.source_progress_id == progress.id,
                ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
            ).update({"source_progress_id": None, "source_item_key": None}, synchronize_session=False)

    return {
        "plan_id": plan.id,
        "item_key": "exercise",
        "achieved": achieved,
        "checked": achieved or manual_tick,
        "auto_checked": achieved and not was_checked,
        "manual_tick": manual_tick,
        "total_burned_kcal": round(total_burned_kcal, 1),
        "target_kcal": round(float(target_kcal), 1),
        "plan_kcal": round(float(target_kcal), 1),
        "actual_kcal": round(total_burned_kcal, 1),
        "remaining_kcal": round(max(float(target_kcal) - total_burned_kcal, 0.0), 1),
        "total_minutes": total_minutes,
        "target_minutes": target_minutes,
        "progress_date": str(pdate),
    }


def sync_manual_exercise(
    db: Session,
    user: User,
    progress_date: date,
) -> dict | None:
    """Alias tương thích cho sync_activity_log_with_plan."""
    return sync_activity_log_with_plan(db, user, progress_date)


def exercise_targets(db: Session, user: User, plan: NutritionPlan) -> list[float]:
    """Ngưỡng kcal vận động của 7 ngày mẫu - cùng con số logic tự tick dùng (kể cả khi ước tính MET)."""
    days = (plan.content or {}).get("days") or []
    return [
        round(float(_resolve_exercise_data(db, user, day)[2]), 1) if isinstance(day, dict) else 0.0
        for day in days
    ]
