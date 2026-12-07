"""Kiểm tra API trên Postgres riêng, không gọi mô hình AI thật."""
import os
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database import SessionLocal
from app.models import User, PlanCheckinSeries, Food
from app.security import create_access_token
from app.services import plan_progress
from test_plan_progress import _create_program

pytestmark = pytest.mark.skipif(os.getenv('MEDICAL_TEST_ISOLATED') != '1', reason='Cần DB kiểm thử riêng')
client = TestClient(app)


@pytest.fixture
def program():
    with SessionLocal() as db:
        user, plan, checkin = _create_program(db, started_at=plan_progress.today_vn() - timedelta(days=3))
        expert = User(email=f'expert-{uuid.uuid4().hex}@test.local', password_hash='x', role='EXPERT')
        db.add(expert)
        series = db.get(PlanCheckinSeries, checkin.series_id)
        series.target_weight_kg = 70
        series.start_weight_kg = 70
        series.goal_weeks = 4
        db.commit()
        ids = [user.id, expert.id]
        headers = [{'Authorization': f'Bearer {create_access_token(str(row.id))}'} for row in [user, expert]]
        try:
            yield db, user, plan, checkin, series, headers
        finally:
            db.rollback()
            for uid in ids:
                db.execute(text('DELETE FROM audit_logs WHERE actor_id=:uid'), {'uid': uid})
            db.query(User).filter(User.id.in_(ids)).delete(synchronize_session=False)
            db.commit()


def test_finish_can_xac_nhan_va_ket_thuc_khong_nhan_doi(program):
    db, _, _, checkin, series, headers = program
    res = client.post('/api/v1/plans/programs/current/finish', headers=headers[0], json={'current_weight_kg': 75})
    assert res.status_code == 409
    res = client.post('/api/v1/plans/programs/current/finish', headers=headers[0], json={'current_weight_kg': 75, 'confirm_not_achieved': True})
    assert res.status_code == 200, res.text
    db.expire_all()
    assert series.status == 'CLOSED' and checkin.status == 'CANCELLED'
    assert client.post('/api/v1/plans/programs/current/finish', headers=headers[0], json={'current_weight_kg': 75}).status_code == 404


def test_doi_thoi_gian_duyet_chia_lai_lich_va_chan_duyet_lap(program):
    db, _, plan, checkin, series, headers = program
    res = client.post('/api/v1/plans/programs/current/change-duration', headers=headers[0], json={'current_weight_kg': 75, 'remaining_weeks': 6})
    assert res.status_code == 200, res.text
    original_end = series.planned_end_date
    assert client.post('/api/v1/plans/programs/current/change-duration', headers=headers[0], json={'current_weight_kg': 75, 'remaining_weeks': 6}).status_code == 422
    path = f'/api/v1/expert/duration-requests/{series.id}/approve'
    assert client.post(path, headers=headers[0], json={}).status_code == 403
    res = client.post(path, headers=headers[1], json={})
    assert res.status_code == 200, res.text
    db.expire_all()
    assert series.planned_end_date != original_end
    assert sum(series.period_days) == (series.planned_end_date - series.started_at).days + 1
    assert plan.end_date == series.planned_end_date
    assert checkin.due_date == checkin.period_end + timedelta(days=1)
    assert client.post(path, headers=headers[1], json={}).status_code == 409


def test_bua_phu_hien_dung_ngay_sua_nguyen_lieu_va_xoa(program):
    db, _, _, _, _, headers = program
    assert client.get('/api/v1/plans/active', headers=headers[0]).json()['diary_snacks'] == []
    res = client.post('/api/v1/tracking/meals', headers=headers[0], json={'food_name': f'Bữa phụ test {uuid.uuid4().hex[:8]}', 'calories_kcal': 200, 'meal_type': 'SNACK'})
    assert res.status_code == 200, res.text
    meal = res.json()
    try:
        res = client.patch(f"/api/v1/tracking/meals/{meal['id']}/ingredients", headers=headers[0], json={'components': [{'name': 'cơm trắng', 'grams': 100}]})
        assert res.status_code == 200, res.text
        assert res.json()['protein_g'] > 0
        snack = client.get('/api/v1/plans/active', headers=headers[0]).json()['diary_snacks'][0]
        assert snack['kcal'] == res.json()['calories_kcal']
        assert client.patch(f"/api/v1/tracking/meals/{meal['id']}/ingredients", headers=headers[1], json={'components': [{'name': 'cơm trắng', 'grams': 100}]}).status_code == 404
        assert client.delete(f"/api/v1/tracking/meals/{meal['id']}", headers=headers[0]).status_code == 204
        assert client.get('/api/v1/plans/active', headers=headers[0]).json()['diary_snacks'] == []
    finally:
        db.query(Food).filter(Food.name == meal['food_name']).delete(synchronize_session=False)
        db.commit()


@pytest.mark.parametrize('recreate', [False, True])
def test_ai_nguoi_thuong_cho_duyet_truoc_khi_ap_dung(program, monkeypatch, recreate):
    import time
    from app.models import NutritionPlan, PlanCheckin
    from app.services import plan_generator
    from test_medical_reviews import _valid_7_days
    db, user, old_plan, checkin, series, headers = program
    if not recreate:
        old_plan.status = 'COMPLETED'
        series.status = 'CLOSED'
        checkin.status = 'CANCELLED'
        db.commit()
    monkeypatch.setattr(plan_generator, 'generate_content_with_repair', lambda **kwargs: _valid_7_days(round(kwargs['target'] / 3)))
    res = client.post('/api/v1/plans/generate', headers=headers[0], json={
        'height_cm': 170, 'weight_kg': 70, 'duration_months': 1,
        'confirm_recreate': recreate, 'expected_active_plan_id': str(old_plan.id) if recreate else None})
    assert res.status_code == 202, res.text
    for _ in range(100):
        job = client.get('/api/v1/plans/generate/' + res.json()['job_id'], headers=headers[0]).json()
        if job['status'] in ('DONE', 'FAILED'):
            break
        time.sleep(.05)
    assert job['status'] == 'DONE', str(job)
    assert job['plan_status'] == 'PENDING_EXPERT_REVIEW'
    db.expire_all()
    assert user.profile.daily_calorie_target == 2000
    draft = db.get(NutritionPlan, uuid.UUID(job['plan_id']))
    assert not db.query(PlanCheckin).filter(PlanCheckin.plan_id == draft.id).first()
    visible = client.get('/api/v1/plans/active', headers=headers[0]).json()
    if recreate:
        assert visible['id'] == str(old_plan.id)
        assert old_plan.status == 'ACTIVE'
    else:
        assert visible['pending_review'] is True
        assert visible['content'] is None
        assert visible['current_checkin'] is None
    if recreate:
        # Ép UUID nháp xếp trước ACTIVE để bắt lỗi thứ tự UPDATE của unique index.
        draft.id = uuid.UUID(int=1)
        db.commit()
    path = f'/api/v1/expert/plan-reviews/{draft.id}/approve'
    assert client.post(path, headers=headers[0], json={}).status_code == 403
    res = client.post(path, headers=headers[1], json={})
    assert res.status_code == 200, res.text
    active = client.get('/api/v1/plans/active', headers=headers[0]).json()
    assert active['status'] == 'ACTIVE' and active['id'] == str(draft.id)
    assert active['current_checkin'] is not None
    assert client.post(path, headers=headers[1], json={}).status_code == 409


def test_api_truc_tiep_khong_bo_qua_muc_tieu(program):
    db, user, plan, _, _, headers = program
    user.profile.goal = 'LOSE_WEIGHT'
    db.commit()
    res = client.post('/api/v1/plans/generate', headers=headers[0], json={
        'height_cm': 170, 'weight_kg': 70, 'confirm_recreate': True, 'expected_active_plan_id': str(plan.id)})
    assert res.status_code == 422, res.text
    assert 'mục tiêu' in res.json()['detail']


def test_dieu_chinh_ai_cung_phai_duyet_va_giu_chuoi_checkin(program, monkeypatch):
    import time
    from app.models import NutritionPlan, PlanCheckin
    from app.services import plan_generator
    from test_medical_reviews import _valid_7_days
    db, user, old_plan, checkin, series, headers = program
    old_plan.content = _valid_7_days(660)
    checkin.status = 'COMPLETED'
    checkin.recommendation = 'ADJUST_PLAN'
    checkin.proposed_kcal_target = 2100
    checkin.actual_weight_kg = 70
    db.commit()
    monkeypatch.setattr(plan_generator, 'generate_content_with_repair', lambda **kwargs: _valid_7_days(700))
    res = client.post(f'/api/v1/plans/checkins/{checkin.id}/decision', headers=headers[0], json={'action': 'APPLY_ADJUSTMENT'})
    assert res.status_code == 202, res.text
    for _ in range(100):
        job = client.get('/api/v1/plans/generate/' + res.json()['job_id'], headers=headers[0]).json()
        if job['status'] in ('DONE', 'FAILED'):
            break
        time.sleep(.05)
    assert job['status'] == 'DONE', str(job)
    assert job['plan_status'] == 'PENDING_EXPERT_REVIEW'
    db.expire_all()
    assert user.profile.daily_calorie_target == 2000
    assert checkin.decision is None and old_plan.status == 'ACTIVE'
    res = client.post(f"/api/v1/expert/plan-reviews/{job['plan_id']}/approve", headers=headers[1], json={})
    assert res.status_code == 200, res.text
    db.expire_all()
    assert checkin.decision == 'APPLY_ADJUSTMENT'
    next_period = db.query(PlanCheckin).filter(PlanCheckin.previous_checkin_id == checkin.id).one()
    assert next_period.series_id == series.id
    assert db.get(NutritionPlan, uuid.UUID(job['plan_id'])).status == 'ACTIVE'
