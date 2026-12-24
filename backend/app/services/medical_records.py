"""Quản lý tài liệu tham khảo và đánh giá đã được Expert xác nhận."""
import hashlib
import json
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy.orm import defer
from app.models import MedicalAttachment, MedicalReview, NutritionPlan, TrainingProgram
from app.services import consent, plan_access, plan_progress, training_tracking


def documents(db, user):
    return db.query(MedicalAttachment).options(defer(MedicalAttachment.content)).filter(
        MedicalAttachment.user_id == user.id).order_by(MedicalAttachment.created_at, MedicalAttachment.id).all()


def queue_upload(db, user):
    """Tệp mới hiện ngay cho Expert, kể cả mục tiêu thường và không chạy OCR."""
    row = db.query(MedicalReview).filter(MedicalReview.user_id == user.id, MedicalReview.status == 'PENDING').with_for_update().first()
    if row is None:
        from app.services import reviewed_health
        is_update = bool(reviewed_health.history(db, user.id) or plan_access.valid_active_directive(db, user.id))
        row = MedicalReview(user_id=user.id, trigger_type='INITIAL' if not is_update and plan_access.needs_medical_review(user, db=db) else 'DOCUMENT_UPLOAD', status='PENDING',
                            submitted_hash=plan_access.compute_submitted_hash(db, user),
                            created_at=plan_access._next_review_created_at(db, user.id))
        db.add(row); db.flush()
    return row


def select_documents(db, user, selected):
    rows = documents(db, user)
    if selected is None:
        return [row for row in rows if row.is_active]
    chosen = set(selected)
    if not chosen.issubset({row.id for row in rows}):
        raise HTTPException(404, 'Tài liệu không thuộc tài khoản.')
    if chosen and not consent.has_consent(db, user.id, 'MEDICAL_REVIEW'):
        raise HTTPException(403, 'Cần đồng ý sử dụng hồ sơ y tế để tham khảo.')
    for row in rows:
        row.is_active = row.id in chosen
    db.flush()
    return [row for row in rows if row.is_active]


def reference_context(db, user):
    if not consent.has_consent(db, user.id, 'MEDICAL_REVIEW'):
        return {'document_ids': [], 'expert_guidance': []}
    ids = {str(row.id) for row in documents(db, user) if row.is_active}
    guidance = []; covered = set()
    for row in db.query(MedicalReview).filter(MedicalReview.user_id == user.id).order_by(MedicalReview.created_at.desc()).all():
        result = row.document_assessment or {}
        source_ids = set(result.get('document_ids') or [])
        if result.get('published_at') and source_ids and source_ids.issubset(ids) and not source_ids.intersection(covered):
            guidance.append({key: result.get(key) for key in ('document_ids', 'nutrition_notes', 'exercise_notes', 'published_at')})
            covered.update(source_ids)
    from app.services import reviewed_health
    # Bật/tắt tệp tham khảo không xóa ràng buộc sức khỏe Expert đã xác nhận.
    return {'document_ids': sorted(ids), 'expert_guidance': guidance,
            'confirmed_profile': reviewed_health.current(db, user)}


def version_token(db, user):
    data = {'documents': [(str(d.id), d.is_active) for d in documents(db, user)],
            'reference': reference_context(db, user)}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def current_plan(db, user):
    plan = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id, NutritionPlan.status == 'ACTIVE').order_by(NutritionPlan.version.desc()).first()
    if not plan:
        return None
    items = []
    program = db.get(TrainingProgram, user.id)
    advanced = bool(program and program.enabled)
    for day_index, day in enumerate((plan.content or {}).get('days') or []):
        for slot, meal in enumerate(day.get('meals') or []):
            items.append({'item_id': f'meal:{day_index}:{slot}', 'name': str(meal.get('name') or ''), 'kind': 'meal', 'day': day_index+1})
        exercise = day.get('exercise')
        if exercise and not advanced:
            name = exercise.get('name') if isinstance(exercise, dict) else str(exercise)
            items.append({'item_id': f'exercise:{day_index}', 'name': name, 'kind': 'exercise', 'day': day_index+1})
    if advanced:
        today = plan_progress.today_vn(); cache = {}
        for offset in range(7):
            day = today + timedelta(days=offset)
            state = training_tracking.state_on(db, user, day, program=program, cache=cache)
            for index, move in enumerate(((state or {}).get('session') or {}).get('exercises') or []):
                items.append({'item_id': f'training:{day}:{index}', 'name': move.get('name', '') if isinstance(move, dict) else str(move), 'kind': 'exercise', 'date': day.isoformat()})
    payload = {'id': str(plan.id), 'items': items}
    payload['version'] = hashlib.sha256(json.dumps({'content': plan.content, 'items': items}, sort_keys=True, default=str).encode()).hexdigest()
    return payload


def published_assessments(db, user):
    active_ids = {str(d.id) for d in documents(db, user) if d.is_active}
    plan = current_plan(db, user)
    results = []
    for review in db.query(MedicalReview).filter(MedicalReview.user_id == user.id).order_by(MedicalReview.created_at.desc()).all():
        result = review.document_assessment or {}
        if result.get('published_at'):
            results.append({**result, 'review_id': str(review.id),
                            'applies_now': set(result.get('document_ids') or []) == active_ids,
                            'plan_unchanged': result.get('plan_version') == (plan or {}).get('version')})
    return results
