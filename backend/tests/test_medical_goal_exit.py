"""Đổi mục tiêu chỉ rút yêu cầu chưa có quyết định chuyên môn; dùng DB kiểm thử riêng."""
import os
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal
from app.main import app
from app.models import MedicalNutritionDirective, MedicalReview, NutritionPlan, User, UserProfile
from app.security import create_access_token, hash_password
from app.services import consent, plan_access, plan_generator, plan_jobs
from app.services.body_metrics import upsert_body_metric

pytestmark = pytest.mark.skipif(os.getenv('MEDICAL_TEST_ISOLATED') != '1', reason='Cần DB kiểm thử riêng')
client = TestClient(app)


@pytest.fixture
def accounts(monkeypatch):
    monkeypatch.setattr(settings, 'MEDICAL_REVIEW_MODE', 'on')
    monkeypatch.setattr(settings, 'MEDICAL_REVIEW_INCLUDE_CUSTOM', False)
    monkeypatch.setattr(settings, 'MEDICAL_REVIEW_CONDITION_IDS', '')
    made = []
    with SessionLocal() as db:
        for role in ['USER', 'EXPERT']:
            user = User(email=f'goal_exit_{uuid.uuid4().hex}@example.com', password_hash=hash_password('Testing123!'), role=role)
            user.profile = UserProfile(full_name='Kiểm thử đổi mục tiêu', gender='FEMALE', birth_date=date(1994, 1, 1), activity_level=2, goal='MEDICAL', daily_calorie_target=1800, ai_local_only=True)
            db.add(user)
            db.flush()
            upsert_body_metric(db, user.id, height_cm=160, weight_kg=60)
            consent.record(db, user.id, 'MEDICAL_REVIEW', True, 'TEST')
            consent.record(db, user.id, 'HEALTH_DATA', True, 'TEST')
            made.append((user.id, {'Authorization': f'Bearer {create_access_token(str(user.id), user.token_version)}'}))
        db.commit()
    yield made
    with SessionLocal() as db:
        ids = [str(item[0]) for item in made]
        db.execute(text('DELETE FROM audit_logs WHERE actor_id = ANY(CAST(:ids AS uuid[]))'), {'ids': ids})
        db.query(User).filter(User.id.in_([item[0] for item in made])).delete(synchronize_session=False)
        db.commit()


def seed_review(owner, *, status='PENDING', reviewer=None, age=0):
    with SessionLocal() as db:
        user = db.get(User, owner[0])
        row = MedicalReview(user_id=user.id, trigger_type='INITIAL', status=status,
                            submitted_hash=plan_access.compute_submitted_hash(db, user),
                            reviewed_by=reviewer, reviewed_at=datetime.now(timezone.utc) if reviewer else None,
                            created_at=datetime.now(timezone.utc) - timedelta(days=age))
        db.add(row)
        db.commit()
        return row.id


def medical_status(owner):
    response = client.get('/api/v1/plans/medical-status', headers=owner[1])
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize('goal', ['MAINTAIN', 'LOSE_WEIGHT', 'GAIN_MUSCLE'])
def test_withdraw_unreviewed_request_and_generate_normal_plan(accounts, monkeypatch, goal):
    owner, _ = accounts
    review_id = seed_review(owner)
    changed = client.put('/api/v1/auth/me', headers=owner[1], json={'goal': goal})
    assert changed.status_code == 200, changed.text
    status = medical_status(owner)
    assert status['access']['can_generate'] is True
    assert status['under_medical_control'] is False
    with SessionLocal() as db:
        row = db.get(MedicalReview, review_id)
        assert row.status == 'SUPERSEDED'
        assert row.reviewed_by is None
    # Đi hết luồng tạo: mọi yêu cầu AI phải tạo bản nháp chờ Expert.
    def generated(**kw):
        kcal_per_meal = round(kw['target'] / 3)
        return {'schedule_version': 1, 'days': [
            {'day': day, 'meals': [{'type': meal, 'name': 'Cơm gà [120g cơm, 100g ức gà]', 'kcal': kcal_per_meal}
                                    for meal in ['Sáng', 'Trưa', 'Tối']],
             'exercise': {'name': 'Đi bộ', 'duration_min': 30, 'calories_kcal': 105}}
            for day in range(1, kw.get('program_days', 7) + 1)]}
    monkeypatch.setattr(plan_generator, 'generate_program_content', generated)
    monkeypatch.setattr(plan_generator, 'generate_content_with_repair', generated)
    response = client.post('/api/v1/plans/generate', headers=owner[1], json={
        'height_cm': 160, 'weight_kg': 60, 'duration_months': 3, 'checkin_count': 6, 'target_weight_kg': 58 if goal == 'LOSE_WEIGHT' else 62 if goal == 'GAIN_MUSCLE' else None, 'goal_weeks': 12})
    assert response.status_code == 202, response.text
    job_id = response.json()['job_id']
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        job = plan_jobs.get(job_id, owner[0])
        if job.status in ('DONE', 'FAILED'):
            break
        time.sleep(.05)
    assert job.status == 'DONE', (job.error_code, job.error_message)
    with SessionLocal() as db:
        plan = db.get(NutritionPlan, job.plan_id)
        assert plan.status == 'PENDING_EXPERT_REVIEW'
        assert len(plan.content['days']) == 90


def test_legacy_pending_is_unblocked_read_only_and_cannot_be_approved(accounts):
    owner, expert = accounts
    review_id = seed_review(owner)
    with SessionLocal() as db:
        db.get(User, owner[0]).profile.goal = 'MAINTAIN'
        db.commit()
    status = medical_status(owner)
    assert status['access']['can_generate'] is True
    assert status['under_medical_control'] is False
    with SessionLocal() as db:
        assert db.get(MedicalReview, review_id).status == 'PENDING'
    response = client.patch(f'/api/v1/expert/medical-reviews/{review_id}/decide', headers=expert[1],
                            json={'decision': 'APPROVED', 'documents_verified': True})
    assert response.status_code == 409, response.text


@pytest.mark.parametrize('decision', ['SEE_DOCTOR', 'NEED_MORE_INFO', 'APPROVED'])
def test_previous_expert_decision_still_requires_clearance(accounts, decision):
    owner, expert = accounts
    seed_review(owner, status=decision, reviewer=expert[0], age=1)
    seed_review(owner)
    assert client.put('/api/v1/auth/me', headers=owner[1], json={'goal': 'MAINTAIN'}).status_code == 200
    status = medical_status(owner)
    assert status['under_medical_control'] is True
    assert status['access']['can_generate'] is False


def test_condition_still_requiring_review_cannot_be_bypassed(accounts, monkeypatch):
    owner, _ = accounts
    seed_review(owner)
    monkeypatch.setattr(settings, 'MEDICAL_REVIEW_INCLUDE_CUSTOM', True)
    response = client.put('/api/v1/auth/me', headers=owner[1], json={'goal': 'MAINTAIN', 'custom_conditions': ['Bệnh cần theo dõi']})
    assert response.status_code == 200, response.text
    status = medical_status(owner)
    assert status['needs_medical_review'] is True
    assert status['access']['can_generate'] is False


def test_cleared_history_allows_withdrawing_new_unreviewed_request(accounts):
    owner, expert = accounts
    seed_review(owner, status='CLEARED', reviewer=expert[0], age=1)
    seed_review(owner)
    assert client.put('/api/v1/auth/me', headers=owner[1], json={'goal': 'MAINTAIN'}).status_code == 200
    assert medical_status(owner)['access']['can_generate'] is True


def test_active_directive_without_review_history_still_blocks(accounts):
    owner, expert = accounts
    with SessionLocal() as db:
        db.add(MedicalNutritionDirective(user_id=owner[0], version=1, status='ACTIVE',
               approved_by=expert[0], expires_at=datetime.now(timezone.utc) + timedelta(days=30)))
        db.commit()
    assert client.put('/api/v1/auth/me', headers=owner[1], json={'goal': 'MAINTAIN'}).status_code == 200
    status = medical_status(owner)
    assert status['under_medical_control'] is True
    assert status['access']['can_generate'] is False
