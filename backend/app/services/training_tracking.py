"""Nối lịch từng hiệp với lộ trình ăn uống; giữ lịch đã áp dụng khi đổi thiết lập."""
from datetime import date, datetime, timedelta, timezone

from app.models import ActivityLog, PlanCheckin, PlanDailyProgress, TrainingProgram
from app.services import training
from app.services.body_metrics import latest_body_metric

VN = timezone(timedelta(hours=7))
LABELS = {"COMPLETED": "Hoàn thành", "PARTIAL": "Hoàn thành một phần", "BELOW_TARGET": "Thiếu chỉ tiêu", "NOT_STARTED": "Chưa làm", "REST": "Ngày nghỉ"}


def profile(db, user):
    info = user.profile
    conditions = [c.name for c in getattr(info, "conditions", None) or []]
    conditions += [str(c) for c in getattr(info, "custom_conditions", None) or []]
    metric = latest_body_metric(db, user.id)
    return {"goal": getattr(info, "goal", None) or "MAINTAIN", "conditions": conditions,
            "weight": float(metric.weight_kg) if metric and metric.weight_kg else None}


def evaluate(session, progress, *, closed=False):
    moves = (session or {}).get("exercises", [])
    total = sum(len(m["sets"]) for m in moves)
    done = sum(max(0, min(int(progress.get(m["id"], 0)), len(m["sets"]))) for m in moves)
    complete = bool(total and done == total and progress.get("_finalized"))
    status = "REST" if not total else "COMPLETED" if complete else "NOT_STARTED" if not done else "BELOW_TARGET" if closed else "PARTIAL"
    return {"status": status, "label": LABELS[status], "complete": complete or not total,
            "sets_done": done, "sets_total": total, "completion_pct": round(done / total * 100, 1) if total else 100}


def version_on(program, day):
    if program is None:
        return None
    versions = program.schedule_history or []
    if not versions:
        return {"active": bool(program.enabled), "settings": program.settings} if day >= program.created_at.astimezone(VN).date() else None
    return next((v for v in reversed(versions) if v["date"] <= day.isoformat()), None)


def session_on(db, user, program, day, cache=None):
    version = version_on(program, day)
    if not version or not version["active"]:
        return None, False
    record = (program.progress or {}).get(day.isoformat(), {})
    if "_session" in record:
        return record["_session"], True
    cache = cache if cache is not None else {}
    info = version.get("profile") if day < datetime.now(VN).date() else None
    if info is None:
        if "profile" not in cache:
            cache["profile"] = profile(db, user)
        info = cache["profile"]
    key = str((version["settings"], info))
    if key not in cache:
        cache[key] = training.build_week(version["settings"], info["goal"], training.risks_from(info["conditions"]), info["weight"], bool(info["conditions"]))
    week = cache[key]
    return next((d for d in week if d["weekday"] == day.weekday()), None), True


def state_on(db, user, day, *, program=None, cache=None):
    program = program if program is not None else db.get(TrainingProgram, user.id)
    session, active = session_on(db, user, program, day, cache)
    if not active:
        return None
    record = (program.progress or {}).get(day.isoformat(), {})
    result = evaluate(session, record, closed=day < datetime.now(VN).date())
    return {**result, "date": day.isoformat(), "session": session, "logged": bool(record.get("_finalized")),
            "sources": ["pa-moh-vn", "pa-who", "pa-strength"],
            "replacement_notice": "Luyện tập nâng cao thay thế vận động thường. Cần hoàn thành đủ các hiệp của từng bài và ghi buổi tập vào Nhật ký để đạt phần luyện tập của ngày."}


def overlay(db, user, day, template):
    state = state_on(db, user, day)
    return effective_day(template, state)


def effective_day(template, state):
    if state is None:
        return template
    session = state["session"]
    return {**template, "training": state, "exercise": {"name": f"Tập nâng cao: {session['focus']}", "duration_min": session["minutes"], "calories_kcal": session["kcal"], "optional": False} if session else None}


def record_version(db, user, program, today, active):
    versions = list(program.schedule_history or [])
    # Nâng dữ liệu cũ: lịch sử bắt đầu từ ngày thực tế tạo, không tính lùi trước đó.
    if not versions and program.created_at:
        versions.append({"date": program.created_at.astimezone(VN).date().isoformat(), "active": bool(program.enabled), "settings": program.settings, "profile": profile(db, user)})
    versions.append({"date": today.isoformat(), "active": active, "settings": program.settings, "profile": profile(db, user)})
    program.schedule_history = versions
    program.enabled = active


def sync_day(db, user, day):
    from app.services import plan_progress
    context = plan_progress._mobile_plan_context(db, user, day, lock_plan=True)
    if not context:
        return
    plan, checkin, series, template = context
    if checkin.status != "OPEN" or series.status != "ACTIVE":
        return
    state = state_on(db, user, day)
    row = db.query(PlanDailyProgress).filter(PlanDailyProgress.checkin_id == checkin.id, PlanDailyProgress.progress_date == day).with_for_update().first()
    if row is None:
        # Tạo hàng bằng logic chuẩn (kiểm tra quyền và an toàn); không tự ghi bữa ăn.
        if not state:
            return
        plan_progress.save_progress(db, user, plan.id, day, [], today=day)
        row = db.query(PlanDailyProgress).filter(PlanDailyProgress.checkin_id == checkin.id, PlanDailyProgress.progress_date == day).one()
    keys = [k for k in (row.checked_items or []) if k != "exercise"]
    if state and state["session"] and state["complete"]:
        keys.append("exercise")
    row.checked_items = keys
    row.status = "IN_PROGRESS"
    row.completed_at = None
    # Xóa log tự sinh từ vận động thường; giữ log thực tế ghi tay/đồng hồ.
    for log in db.query(ActivityLog).filter(ActivityLog.source_progress_id == row.id, ActivityLog.source_type == "PLAN").all():
        db.delete(log)
    db.flush()


def summary(db, user, start, end):
    program = db.get(TrainingProgram, user.id)
    if not program:
        return None
    today = datetime.now(VN).date()
    cache = {}
    states = [state_on(db, user, start + timedelta(days=i), program=program, cache=cache)
              for i in range(max(0, (min(end, today) - start).days + 1))]
    states = [s for s in states if s and s["sets_total"]]
    if not states:
        return None
    total = sum(s["sets_total"] for s in states)
    done = sum(s["sets_done"] for s in states)
    counts = {key: sum(s["status"] == key for s in states) for key in LABELS if key != "REST"}
    return {"planned_days": len(states), "completed_days": counts["COMPLETED"], "sets_done": done, "sets_total": total,
            "completion_pct": round(done / total * 100, 1), "counts": counts,
            "sources": ["pa-moh-vn", "pa-who", "pa-strength"],
            "assessment": "Đánh giá mức thực hiện các hiệp đã ghi, không suy ra tăng cơ hoặc giảm mỡ chỉ từ việc hoàn thành bài tập."}


def adherence(nutrition_pct, result):
    # Khi chưa đạt tập luyện, tránh coi tuân thủ cao để tự động thay đổi khẩu phần.
    return min(nutrition_pct, round(result["completion_pct"])) if result and result["planned_days"] else nutrition_pct
