"""Đổi thời lượng: cập nhật phần còn lại của CHÍNH lộ trình đang chạy.

Ngày đã qua giữ nguyên thực đơn. Khi Expert duyệt: kéo/cắt lịch theo ngày kết thúc mới và
tính lại calo ngay; thực đơn/lịch tập phần còn lại được sinh lại ở nền (AI mất vài phút).
"""
import logging
import time
from datetime import date, timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import NutritionPlan, PlanCheckin, PlanCheckinSeries, PlanDailyProgress, User
from app.services import body_metrics, calorie, guardrails, llm, plan_access, plan_generator, plan_progress
from app.services.activity_levels import get_activity_level
from app.services.nutrition_context import gather_context, tracking_summary

log = logging.getLogger(__name__)

KCAL_PER_KG = 7700
# Khoảng thâm hụt/thặng dư an toàn mỗi ngày
LOSS_RANGE = (250, 750)
GAIN_RANGE = (200, 500)


def pace_delta(goal: str, current_kg: float, target_kg: float, weeks: int) -> int:
    """Mức chênh kcal/ngày so với TDEE để đi hết quãng còn lại trong số tuần mới."""
    daily = abs(target_kg - current_kg) * KCAL_PER_KG / (weeks * 7)
    if goal == "LOSE_WEIGHT":
        return -round(min(max(daily, LOSS_RANGE[0]), LOSS_RANGE[1]))
    return round(min(max(daily, GAIN_RANGE[0]), GAIN_RANGE[1]))


def proposed_target(db: Session, user: User, series, plan: NutritionPlan) -> int:
    """Calo mới theo cân nặng hiện tại và số tuần còn lại; thiếu dữ liệu thì giữ mức cũ."""
    info = user.profile
    goal = str(series.goal)
    metric = body_metrics.latest_body_metric(db, user.id)
    weight, target_kg = series.requested_weight_kg, series.target_weight_kg
    if (goal not in {"LOSE_WEIGHT", "GAIN_WEIGHT", "GAIN_MUSCLE"} or weight is None or target_kg is None
            or not series.requested_weeks or info is None or info.gender is None or info.birth_date is None
            or info.activity_level is None or metric is None or metric.height_cm is None):
        return int(plan.daily_kcal_target)
    directive = plan_access.valid_active_directive(db, user.id)
    if directive is not None and directive.approved_kcal_target is not None:
        return int(directive.approved_kcal_target)
    maintenance = calorie.daily_calorie_target(
        gender=str(info.gender), birth_date=info.birth_date, height_cm=float(metric.height_cm),
        weight_kg=float(weight), goal="MAINTAIN",
        activity_multiplier=float(get_activity_level(db, int(info.activity_level)).calorie_multiplier),
    )
    delta = pace_delta(goal, float(weight), float(target_kg), int(series.requested_weeks))
    return int(max(maintenance + delta, guardrails.min_kcal_for(str(info.gender))))


def _template(content: dict, plan: NutritionPlan, series, day: date) -> int:
    anchor = plan.start_date if content.get("schedule_version") == 1 else series.started_at
    return (day - anchor).days % len(content["days"])


def apply_approval(db: Session, series, plan: NutritionPlan, current: PlanCheckin, today: date) -> None:
    """Trải lịch thành từng ngày tới ngày kết thúc mới và áp mức calo mới."""
    content = dict(plan.content or {})
    days = content.get("days") or []
    if not days:
        return
    row = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.series_id == series.id, PlanDailyProgress.progress_date == today
    ).first()
    recorded = row is not None and bool(row.checked_items or row.skipped_items)
    from_date = max(plan.start_date, today + timedelta(days=1) if recorded else today)

    total = (series.planned_end_date - plan.start_date).days + 1
    schedule = []
    for offset in range(total):
        day = plan.start_date + timedelta(days=offset)
        if content.get("schedule_version") == 1 and offset >= len(days):
            schedule.append(days[offset % len(days)])  # kéo dài: tạm lặp lại tới khi sinh xong
        else:
            schedule.append(days[_template(content, plan, series, day)])
    content["days"] = schedule
    content["schedule_version"] = 1

    # Lộ trình y tế đã được Expert duyệt thực đơn: không tự đổi món hay calo.
    if str(series.goal) != "MEDICAL" and from_date <= series.planned_end_date:
        user = db.query(User).filter(User.id == series.user_id).one()
        before = int(plan.daily_kcal_target)
        after = proposed_target(db, user, series, plan)
        plan.daily_kcal_target = after
        current.target_kcal_snapshot = after
        if user.profile:
            user.profile.daily_calorie_target = after
        content["meta"] = {**(content.get("meta") or {}), "duration_change": {
            "status": "UPDATING", "from_date": from_date.isoformat(),
            "kcal_before": before, "kcal_after": after,
        }}
    plan.content = content


def _pending_change(db: Session, series_id):
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == series_id).first()
    if series is None or str(series.status) != "ACTIVE":
        return None
    current = db.query(PlanCheckin).filter(PlanCheckin.series_id == series.id).order_by(PlanCheckin.period_number.desc()).first()
    if current is None:
        return None
    plan = db.query(NutritionPlan).filter(NutritionPlan.id == current.plan_id).one()
    change = ((plan.content or {}).get("meta") or {}).get("duration_change")
    if str(plan.status) != "ACTIVE" or not change or change.get("status") != "UPDATING":
        return None
    return series, plan, change


def _finish(series_id, plan_id, new_days: list | None) -> None:
    """Ghi kết quả dưới khóa người dùng; bỏ qua nếu lộ trình đã đổi trong lúc AI chạy."""
    with SessionLocal() as db:
        owner = db.query(PlanCheckinSeries.user_id).filter(PlanCheckinSeries.id == series_id).first()
        if owner is None:
            return
        db.query(User.id).filter(User.id == owner[0]).with_for_update().one()
        found = _pending_change(db, series_id)
        if found is None or found[1].id != plan_id:
            return
        _, plan, change = found
        content = dict(plan.content)
        if new_days is not None:
            start = (date.fromisoformat(change["from_date"]) - plan.start_date).days
            # Ngày người dùng kịp ghi nhận trong lúc chờ thì không thay
            touched = {
                (row.progress_date - plan.start_date).days
                for row in db.query(PlanDailyProgress).filter(PlanDailyProgress.plan_id == plan.id).all()
                if row.checked_items or row.skipped_items
            }
            days = list(content["days"])
            for offset, day in zip(range(start, len(days)), new_days):
                if offset not in touched:
                    days[offset] = day
            content["days"] = days
        content["meta"] = {**content["meta"], "duration_change": {
            **change, "status": "APPLIED" if new_days is not None else "FAILED",
        }}
        plan.content = content
        db.commit()


def regenerate(series_id) -> None:
    """Chạy nền sau khi Expert duyệt: sinh thực đơn và lịch tập cho phần còn lại."""
    with SessionLocal() as db:
        found = _pending_change(db, series_id)
        if found is None:
            return
        series, plan, change = found
        plan_id = plan.id
        user = db.query(User).filter(User.id == series.user_id).one()
        remaining = (series.planned_end_date - date.fromisoformat(change["from_date"])).days + 1
        profile_data = dict(gather_context(db, user).get("profile") or {})
        profile_data.update(daily_calorie_target=plan.daily_kcal_target, goal=str(series.goal))
        if series.requested_weight_kg is not None:
            profile_data["weight_kg"] = float(series.requested_weight_kg)
        kwargs = dict(
            program_days=max(7, remaining),
            profile_data=profile_data,
            target=int(plan.daily_kcal_target),
            note="Điều chỉnh phần còn lại của lộ trình sau khi đổi thời lượng.",
            tracking=tracking_summary(db, user.id),
            previous_meals=plan_generator.previous_meal_names(plan.content),
            exercises_catalog=plan_generator.load_exercises_catalog(db),
            user=SimpleNamespace(
                id=user.id,
                _force_medical_local=llm._requires_local_for_medical(user, db=db),
                profile=SimpleNamespace(
                    ai_local_only=bool(getattr(user.profile, "ai_local_only", False)),
                    full_name=getattr(user.profile, "full_name", None),
                ),
            ),
        )
    try:
        kwargs["deadline_monotonic"] = time.monotonic() + settings.PLAN_JOB_BUDGET_SECONDS
        new_days = plan_generator.generate_program_content(**kwargs)["days"][:remaining]
    except Exception:  # noqa: BLE001 - lỗi AI/an toàn: giữ thực đơn cũ và báo cho người dùng
        log.exception("Không sinh lại được phần còn lại của chương trình %s", series_id)
        new_days = None
    _finish(series_id, plan_id, new_days)
