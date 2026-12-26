"""Luyện tập nâng cao (tùy chọn): bật/tắt, lịch tuần, số hiệp đã tập, ghi buổi tập vào Nhật ký."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.deps import get_db, get_current_user
from app.models import ActivityLog, TrainingProgram, User
from app.schemas import TrainingProgressIn, TrainingSettingsIn
from app.services.diary_access import require_diary_plan
from app.services import training, training_tracking as tracking, training_energy, training_totals
from app.services.body_metrics import latest_body_metric
from app.services.calorie import calories_burned

router = APIRouter(prefix="/training", tags=["training"])
_VN = timezone(timedelta(hours=7))
SOURCE = "GYM"


def _today() -> date:
    return datetime.now(_VN).date()


def _profile(db: Session, user: User):
    info = user.profile
    conditions = [c.name for c in getattr(info, "conditions", None) or []]
    conditions += [str(c) for c in getattr(info, "custom_conditions", None) or []]
    metric = latest_body_metric(db, user.id)
    return (getattr(info, "goal", None) or "MAINTAIN"), conditions, float(metric.weight_kg) if metric and metric.weight_kg else None


def _state(db: Session, user: User, program: TrainingProgram | None) -> dict:
    goal, conditions, weight = _profile(db, user)
    base = {"goal": goal, "conditions": conditions, "max_days": training.max_days(bool(conditions)),
            "energy": program.energy_state if program else None, "exercise_totals": training_totals.active_programme(db, user), "exercise_meta": training_energy.week_meta(db, user, program),
            "recommendation": training.recommendation(goal, conditions, (program.settings or {}).get("equipment", "gym") if program else "gym"),
            "recommendations": {gear:training.recommendation(goal, conditions, gear) for gear in ("gym", "home", "none")}}
    if program is None or not program.enabled:
        return {**base, "active": False}
    week = training.build_week(program.settings, goal, training.risks_from(conditions), weight, bool(conditions))
    today = _today()
    actual_today = tracking.state_on(db, user, today, program=program)
    if actual_today and actual_today["session"]:
        week = [actual_today["session"] if d["weekday"] == today.weekday() else d for d in week]
    monday = today - timedelta(days=today.weekday())
    logs = db.query(ActivityLog).filter(
        ActivityLog.user_id == user.id, ActivityLog.source_type == SOURCE,
        ActivityLog.started_at >= datetime.combine(monday, datetime.min.time(), _VN),
    ).all()
    done_days = {day for log in logs if (day := log.started_at.astimezone(_VN).date()) <= today and (tracking.state_on(db, user, day, program=program) or {}).get("status") == "COMPLETED"}
    return {
        **base, "active": True, "settings": program.settings, "week": week,
        "today_weekday": today.weekday(),
        "today": actual_today["session"] if actual_today else None,
        "done": (program.progress or {}).get(today.isoformat(), {}),
        "completed_today": (tracking.state_on(db, user, today, program=program) or {}).get("status") == "COMPLETED",
        "training_status": tracking.state_on(db, user, today, program=program),
        "done_weekdays": sorted(d.weekday() for d in done_days),
        "week_kcal": round(sum(float(log.calories_burned or 0) for log in logs)),
    }


def _required(db: Session, user: User) -> TrainingProgram:
    program = db.get(TrainingProgram, user.id)
    if program is None or not program.enabled:
        raise HTTPException(404, "Bạn chưa bật luyện tập nâng cao.")
    return program


def _sync_day(db, user):
    try:
        tracking.sync_day(db, user, _today())
    except (PermissionError, RuntimeError, ValueError) as exc:
        db.rollback()
        code = 403 if isinstance(exc, PermissionError) else 422 if isinstance(exc, ValueError) else 409
        raise HTTPException(code, str(exc)) from exc


@router.get("")
def get_training(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _state(db, user, db.get(TrainingProgram, user.id))


@router.get('/diary')
def training_diary(d: date, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if d > _today():
        raise HTTPException(422,'Không thể đọc nhật ký luyện tập ngày tương lai.')
    program=db.get(TrainingProgram,user.id)
    state=tracking.state_on(db,user,d,program=program) if program else None
    if state and state['session']:
        record=(program.progress or {}).get(d.isoformat(),{})
        state={**state,'session':{**state['session'],'exercises':[
            {**move,'sets_done':max(0,min(int(record.get(move['id'],0)),len(move['sets'])))}
            for move in state['session']['exercises']]}}
    return {'date':d.isoformat(),'training':state}


@router.put("")
def save_training(payload: TrainingSettingsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    program = db.get(TrainingProgram, user.id)
    if program is None:
        program = TrainingProgram(user_id=user.id, progress={}, enabled=True, schedule_history=[])
        db.add(program)
    tracking.record_version(db, user, program, _today(), False)
    program.settings = payload.model_dump()
    tracking.record_version(db, user, program, _today(), True)
    db.flush()
    training_energy.apply(db, user, program, _today())
    if (program.energy_state or {}).get("status") != "EXPERT_REVIEW_REQUIRED":
        _sync_day(db, user)
    db.commit()
    return _state(db, user, program)


@router.delete("", status_code=204)
def stop_training(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Tắt luyện tập nâng cao; các buổi đã ghi trong Nhật ký được giữ lại."""
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    program = db.get(TrainingProgram, user.id)
    if program is not None and program.enabled:
        tracking.record_version(db, user, program, _today(), False)
        training_energy.apply(db, user, program, _today())
        if (program.energy_state or {}).get("status") != "EXPERT_REVIEW_REQUIRED":
            _sync_day(db, user)
        db.commit()
    return Response(status_code=204)


@router.put("/progress")
def save_progress(payload: TrainingProgressIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    program = _required(db, user)
    today = _state(db, user, program)["today"]
    move = next((m for m in (today or {}).get("exercises", []) if m["id"] == payload.exercise_id), None)
    if move is None:
        raise HTTPException(422, "Bài tập không có trong buổi hôm nay.")
    key = _today().isoformat()
    progress = dict(program.progress or {})
    progress[key] = {**progress.get(key, {}), "_session": today, "_finalized": False, payload.exercise_id: min(payload.sets_done, len(move["sets"]))}
    program.progress = progress
    db.flush()
    _sync_day(db, user)
    db.commit()
    return _state(db, user, program)


@router.post("/complete")
def complete_session(db: Session = Depends(get_db), user: User = Depends(require_diary_plan)):
    # Khóa theo người dùng để bấm hai lần không ghi hai buổi
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    program = _required(db, user)
    state = _state(db, user, program)
    if state["completed_today"]:
        raise HTTPException(409, "Buổi hôm nay đã ghi vào Nhật ký.")
    today = state["today"]
    moves = (today or {}).get("exercises", [])
    done = sum(min(state["done"].get(m["id"], 0), len(m["sets"])) for m in moves)
    if not done:
        raise HTTPException(422, "Hãy đánh dấu ít nhất một hiệp đã tập.")
    # Ước tính chỉ từ các bài đã tập, không tính bài chưa thực hiện.
    _, _, weight = _profile(db, user)
    minutes = 0.0
    kcal = 0.0
    for move in moves:
        count = min(state["done"].get(move["id"], 0), len(move["sets"]))
        duration = training.move_minutes(move) * count / len(move["sets"])
        minutes += duration
        kcal += calories_burned(training.exercise_data(move)["met"], weight, duration)
    now = datetime.now(_VN)
    begin = datetime.combine(_today(), datetime.min.time(), _VN)
    log = db.query(ActivityLog).filter(ActivityLog.user_id == user.id, ActivityLog.source_type == SOURCE,
        ActivityLog.started_at >= begin, ActivityLog.started_at < begin + timedelta(days=1)).first()
    if log is None:
        log = ActivityLog(user_id=user.id, source_type=SOURCE, started_at=now)
        db.add(log)
    log.duration_min = max(1, round(minutes))
    log.calories_burned = round(kcal, 2)
    log.item_name_snapshot = f"Tập nâng cao: {today['focus']}"[:200]
    key = _today().isoformat()
    progress = dict(program.progress or {})
    progress[key] = {**progress.get(key, {}), "_session": today, "_finalized": True}
    program.progress = progress
    db.flush()
    _sync_day(db, user)
    db.commit()
    return _state(db, user, program)
