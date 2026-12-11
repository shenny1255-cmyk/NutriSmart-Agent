"""Luyện tập nâng cao (tùy chọn): bật/tắt, lịch tuần, số hiệp đã tập, ghi buổi tập vào Nhật ký."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.deps import get_db, get_current_user
from app.models import ActivityLog, TrainingProgram, User
from app.schemas import TrainingProgressIn, TrainingSettingsIn
from app.services import training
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
    base = {"goal": goal, "conditions": conditions, "max_days": training.max_days(bool(conditions))}
    if program is None:
        return {**base, "active": False}
    week = training.build_week(program.settings, goal, training.risks_from(conditions), weight, bool(conditions))
    today = _today()
    monday = today - timedelta(days=today.weekday())
    logs = db.query(ActivityLog).filter(
        ActivityLog.user_id == user.id, ActivityLog.source_type == SOURCE,
        ActivityLog.started_at >= datetime.combine(monday, datetime.min.time(), _VN),
    ).all()
    done_days = {log.started_at.astimezone(_VN).date() for log in logs}
    return {
        **base, "active": True, "settings": program.settings, "week": week,
        "today_weekday": today.weekday(),
        "today": next((d for d in week if d["weekday"] == today.weekday()), None),
        "done": (program.progress or {}).get(today.isoformat(), {}),
        "completed_today": today in done_days,
        "done_weekdays": sorted(d.weekday() for d in done_days),
        "week_kcal": round(sum(float(log.calories_burned or 0) for log in logs)),
    }


def _required(db: Session, user: User) -> TrainingProgram:
    program = db.get(TrainingProgram, user.id)
    if program is None:
        raise HTTPException(404, "Bạn chưa bật luyện tập nâng cao.")
    return program


@router.get("")
def get_training(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _state(db, user, db.get(TrainingProgram, user.id))


@router.put("")
def save_training(payload: TrainingSettingsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    program = db.get(TrainingProgram, user.id)
    if program is None:
        program = TrainingProgram(user_id=user.id, progress={})
        db.add(program)
    program.settings = payload.model_dump()
    db.commit()
    return _state(db, user, program)


@router.delete("", status_code=204)
def stop_training(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Tắt luyện tập nâng cao; các buổi đã ghi trong Nhật ký được giữ lại."""
    program = db.get(TrainingProgram, user.id)
    if program is not None:
        db.delete(program)
        db.commit()
    return Response(status_code=204)


@router.put("/progress")
def save_progress(payload: TrainingProgressIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    program = _required(db, user)
    today = _state(db, user, program)["today"]
    move = next((m for m in (today or {}).get("exercises", []) if m["id"] == payload.exercise_id), None)
    if move is None:
        raise HTTPException(422, "Bài tập không có trong buổi hôm nay.")
    key = _today().isoformat()
    progress = dict(sorted((program.progress or {}).items())[-14:])
    progress[key] = {**progress.get(key, {}), payload.exercise_id: min(payload.sets_done, len(move["sets"]))}
    program.progress = progress
    db.commit()
    return _state(db, user, program)


@router.post("/complete")
def complete_session(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Khóa theo người dùng để bấm hai lần không ghi hai buổi
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    program = _required(db, user)
    state = _state(db, user, program)
    if state["completed_today"]:
        raise HTTPException(409, "Buổi hôm nay đã ghi vào Nhật ký.")
    today = state["today"]
    moves = (today or {}).get("exercises", [])
    total = sum(len(m["sets"]) for m in moves)
    done = sum(min(state["done"].get(m["id"], 0), len(m["sets"])) for m in moves)
    if not done:
        raise HTTPException(422, "Hãy đánh dấu ít nhất một hiệp đã tập.")
    # Thời lượng và calo tính theo phần đã tập
    minutes = max(1, round(today["minutes"] * done / total))
    _, _, weight = _profile(db, user)
    met = sum(training.CATALOG[m["id"]]["met"] for m in moves) / len(moves)
    now = datetime.now(_VN)
    db.add(ActivityLog(
        user_id=user.id, source_type=SOURCE, duration_min=minutes, started_at=now,
        calories_burned=calories_burned(met, weight, minutes),
        item_name_snapshot=f"Tập nâng cao: {today['focus']}"[:200],
    ))
    db.commit()
    return _state(db, user, program)
