"""Lịch sử lộ trình (chỉ đọc).

Mỗi mục là một chương trình (`PlanCheckinSeries`), cộng thêm các lộ trình chưa từng
gắn vào chương trình nào (bản chờ Expert duyệt, bản bị hủy, dữ liệu cũ).
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import NutritionPlan, PlanCheckin, PlanCheckinSeries, PlanDailyProgress, User
from app.services import goal_risk, plan_meals, plan_progress, training_tracking
from app.services.program_schedule import period_lengths

SERIES_STATUS = {"ACTIVE": "ACTIVE", "COMPLETED": "COMPLETED", "CLOSED": "CANCELLED"}
# Lộ trình lẻ chỉ được xem nội dung khi đã thực sự áp dụng: không lộ bản chưa được duyệt.
VIEWABLE_PLAN_STATUS = {"ACTIVE", "COMPLETED"}


def _num(value):
    return float(value) if value is not None else None


def _result(status: str, goal: str, start_kg, final_kg, target_kg) -> str:
    if status == "ACTIVE":
        return "IN_PROGRESS"
    if final_kg is None or target_kg is None:
        return "UNRATED"
    return "ACHIEVED" if goal_risk.goal_achieved(goal, start_kg, final_kg, target_kg) else "NOT_ACHIEVED"


def _rows_by_series(db: Session, model, user: User, order) -> dict:
    grouped: dict = {}
    for row in db.query(model).filter(model.user_id == user.id).order_by(order).all():
        grouped.setdefault(row.series_id, []).append(row)
    return grouped


def _series_item(series, checkins: list, progress: list) -> dict:
    status = SERIES_STATUS.get(str(series.status), "CANCELLED")
    total = sum(period_lengths(series))
    done = sum(1 for row in progress if row.status == "COMPLETED")
    final = _num(series.final_weight_kg)
    if final is None:
        final = next((float(c.actual_weight_kg) for c in reversed(checkins) if c.actual_weight_kg is not None), None)
    start_kg, target_kg = _num(series.start_weight_kg), _num(series.target_weight_kg)
    return {
        "id": series.id,
        "created_at": series.created_at,
        "goal": str(series.goal),
        "status": status,
        "start_date": series.started_at,
        "end_date": series.closed_at if status == "CANCELLED" and series.closed_at else series.planned_end_date,
        "duration_days": total,
        "goal_weeks": series.goal_weeks,
        "start_weight_kg": start_kg,
        "target_weight_kg": target_kg,
        "final_weight_kg": final,
        "completed_days": done,
        "completion_pct": min(100, round(done * 100 / total)) if total else 0,
        "result": _result(status, str(series.goal), start_kg, final, target_kg),
    }


def _plan_item(plan: NutritionPlan) -> dict:
    return {
        "id": plan.id,
        "created_at": plan.created_at,
        "goal": str(plan.goal),
        "status": str(plan.status),
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "duration_days": (plan.end_date - plan.start_date).days + 1,
        "goal_weeks": None,
        "start_weight_kg": None,
        "target_weight_kg": None,
        "final_weight_kg": None,
        "completed_days": 0,
        "completion_pct": 0,
        "result": "IN_PROGRESS" if str(plan.status) == "ACTIVE" else "UNRATED",
    }


def _standalone_plans(db: Session, user: User, checkins: dict) -> list[NutritionPlan]:
    used = {pid for rows in checkins.values() for c in rows for pid in (c.plan_id, c.adjusted_plan_id) if pid}
    plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id).all()
    # REVISED không thuộc chương trình nào là phiên bản trung gian, không phải một lộ trình riêng.
    return [p for p in plans if p.id not in used and str(p.status) != "REVISED"]


def list_history(db: Session, user: User) -> list[dict]:
    checkins = _rows_by_series(db, PlanCheckin, user, PlanCheckin.period_number)
    progress = _rows_by_series(db, PlanDailyProgress, user, PlanDailyProgress.progress_date)
    items = [
        _series_item(series, checkins.get(series.id, []), progress.get(series.id, []))
        for series in db.query(PlanCheckinSeries).filter(PlanCheckinSeries.user_id == user.id).all()
    ]
    items += [_plan_item(plan) for plan in _standalone_plans(db, user, checkins)]
    return sorted(items, key=lambda item: (item["created_at"], item["start_date"]), reverse=True)


def _day(index: int, period: int, day: date, template: dict, row, status: str) -> dict:
    return {
        "index": index,
        "period": period,
        "date": day,
        "status": status,
        "checked_items": list(row.checked_items or []) if row else [],
        "skipped_items": list(row.skipped_items or []) if row else [],
        "meals": template.get("meals") or [],
        "exercise": template.get("exercise"),
    }


def _series_days(db: Session, series, checkins: list, progress: list, today: date) -> list[dict]:
    """Ghép từng Đợt với đúng thực đơn đã áp dụng cho Đợt đó."""
    by_period: dict = {}
    for checkin in checkins:
        current = by_period.get(checkin.period_number)
        if current is None or checkin.status != "CANCELLED" or current.status == "CANCELLED":
            by_period[checkin.period_number] = checkin
    plan_ids = {c.plan_id for c in by_period.values()}
    plans = {p.id: p for p in db.query(NutritionPlan).filter(NutritionPlan.id.in_(plan_ids)).all()} if plan_ids else {}
    contents = {pid: plan_meals.with_nutrition(p.content or {}) for pid, p in plans.items()}
    from app.models import TrainingProgram
    training_program = db.get(TrainingProgram, series.user_id)
    training_user = db.get(User, series.user_id)
    training_cache = {}
    by_date = {row.progress_date: row for row in progress}

    days: list[dict] = []
    cursor, plan_id, index = series.started_at, None, 0
    for number, length in enumerate(period_lengths(series), start=1):
        checkin = by_period.get(number)
        if checkin is not None:
            cursor, plan_id = checkin.start_date, checkin.plan_id
            length = (checkin.period_end - checkin.start_date).days + 1
        plan = plans.get(plan_id)
        content = contents.get(plan_id) or {}
        templates = content.get("days") or []
        for offset in range(length):
            day = cursor + timedelta(days=offset)
            index += 1
            template: dict = {}
            if plan is not None and templates:
                anchor = plan.start_date if content.get("schedule_version") == 1 else series.started_at
                template = templates[(day - anchor).days % len(templates)]
            row = by_date.get(day)
            if row is not None:
                status = str(row.status)
            elif series.closed_at and str(series.status) == "CLOSED" and day >= series.closed_at:
                status = "NOT_STARTED"
            elif day > today:
                status = "UPCOMING" if str(series.status) == "ACTIVE" else "NOT_STARTED"
            else:
                status = "TODAY" if day == today and str(series.status) == "ACTIVE" else "MISSED"
            state = training_tracking.state_on(db, training_user, day, program=training_program, cache=training_cache) if training_program else None
            template = training_tracking.effective_day(template, state)
            detail = _day(index, number, day, template, row, status)
            detail["training"] = state
            if state and not state["complete"] and status == "COMPLETED":
                detail["status"] = "IN_PROGRESS"
            days.append(detail)
        cursor = cursor + timedelta(days=length)
    return days


def history_detail(db: Session, user: User, item_id) -> dict | None:
    series = db.query(PlanCheckinSeries).filter(
        PlanCheckinSeries.id == item_id, PlanCheckinSeries.user_id == user.id
    ).first()
    checkins = _rows_by_series(db, PlanCheckin, user, PlanCheckin.period_number)
    if series is not None:
        progress = _rows_by_series(db, PlanDailyProgress, user, PlanDailyProgress.progress_date)
        rows, done = checkins.get(series.id, []), progress.get(series.id, [])
        return {
            **_series_item(series, rows, done),
            "days": _series_days(db, series, rows, done, plan_progress.today_vn()),
        }

    plan = next((p for p in _standalone_plans(db, user, checkins) if p.id == item_id), None)
    if plan is None:
        return None
    days: list[dict] = []
    if str(plan.status) in VIEWABLE_PLAN_STATUS:
        templates = plan_meals.with_nutrition(plan.content or {}).get("days") or []
        days = [
            _day(i + 1, 1, plan.start_date + timedelta(days=i), template, None, "NOT_STARTED")
            for i, template in enumerate(templates)
        ]
    return {**_plan_item(plan), "days": days}
