"""Tổng dự kiến của cả chương trình, tách khỏi kcal đã ghi và mức cần nạp."""
from datetime import datetime, time, timedelta
from sqlalchemy import func
from app.models import ActivityLog, NutritionPlan, PlanCheckin, PlanCheckinSeries, TrainingProgram
from app.services import training_tracking


def programme(db, user, series, current_plan):
    start = series.started_at
    end = min(series.planned_end_date, series.closed_at) if series.closed_at else series.planned_end_date
    checkins = db.query(PlanCheckin).filter(PlanCheckin.series_id == series.id).order_by(PlanCheckin.created_at.desc()).all()
    ids = {c.plan_id for c in checkins} | {current_plan.id}
    plans = {p.id:p for p in db.query(NutritionPlan).filter(NutritionPlan.id.in_(ids)).all()}
    program = db.get(TrainingProgram, user.id)
    cache = {}
    normal_cache = {}
    planned = 0.0
    sessions = 0
    for offset in range(max(0, (end-start).days+1)):
        day = start + timedelta(days=offset)
        state = training_tracking.state_on(db, user, day, program=program, cache=cache) if program else None
        if state is not None:
            session = state['session']
            if session:
                sessions += 1
                planned += float(session['kcal'])
            continue
        period = next((c for c in checkins if c.start_date <= day <= c.period_end), None)
        plan = plans.get(period.plan_id, current_plan) if period else current_plan
        content = plan.content or {}
        days = content.get('days') or []
        if not days:
            continue
        anchor = plan.start_date if content.get('schedule_version') == 1 else start
        index = (day-anchor).days % len(days)
        key = (plan.id, index)
        if key not in normal_cache:
            from app.services.plan_progress import _resolve_exercise_data
            _, minutes, kcal = _resolve_exercise_data(db, user, days[index])
            normal_cache[key] = (minutes, kcal)
        minutes, kcal = normal_cache[key]
        if minutes > 0:
            sessions += 1
            planned += kcal
    at = func.coalesce(ActivityLog.started_at, ActivityLog.logged_at)
    logged = db.query(func.coalesce(func.sum(ActivityLog.calories_burned), 0)).filter(
        ActivityLog.user_id == user.id,
        at >= datetime.combine(start, time.min, training_tracking.VN),
        at < datetime.combine(end + timedelta(days=1), time.min, training_tracking.VN)).scalar()
    return {'from_date':start, 'to_date':end, 'planned_kcal':round(planned),
            'logged_kcal':round(float(logged or 0)), 'planned_sessions':sessions,
            'note':'Tổng dự kiến theo lịch đã áp dụng và lịch còn lại; thay lịch sẽ tính lại phần còn lại. Kcal Nhật ký được hiển thị riêng, không cộng vào mức cần nạp.'}


def active_programme(db, user):
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == 'ACTIVE').order_by(PlanCheckinSeries.created_at.desc()).first()
    plan = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id, NutritionPlan.status == 'ACTIVE').order_by(NutritionPlan.version.desc()).first()
    return programme(db, user, series, plan) if series and plan else None
