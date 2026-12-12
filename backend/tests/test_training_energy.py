from copy import deepcopy

import pytest

from app.services import training_energy as energy


def test_chi_cong_chenh_lech_lich_moi_va_lich_cu():
    result = energy.replacement_target(2000, 700, 1050, floor=1500)
    assert result == (2050, 50)
    assert energy.replacement_target(2000, 700, 350, floor=1500) == (1950, -50)
    assert energy.replacement_target(2000, 700, 700, floor=1500) == (2000, 0)
    assert energy.replacement_target(1500, 700, 0, floor=1500) == (1500, 0)


def test_tru_phan_nghi_khoi_calo_buoi_tap():
    assert energy.net_kcal(4, 70, 30) == pytest.approx(110.25)
    assert energy.net_kcal(1, 70, 30) == 0


def test_doi_khau_phan_dong_bo_gram_va_dinh_duong_khong_doi_ban_goc():
    day = {'meals': [{'name':'Cơm [Gạo 100g]', 'kcal':500,
                     'components':[{'grams':100,'per_100g':{'energy_kcal':500}}],
                     'nutrition':{'protein_g':20,'fiber_g':None}},
                    {'name':'Trưa','kcal':700}, {'name':'Tối','kcal':800}]}
    before = deepcopy(day)
    after = energy.scale_day(day, 2100)
    assert sum(m['kcal'] for m in after['meals']) == 2100
    assert after['meals'][0]['components'][0]['grams'] == 105
    assert after['meals'][0]['nutrition']['protein_g'] == 21
    assert after['meals'][0]['nutrition']['fiber_g'] is None
    assert '105g' in after['meals'][0]['name']
    assert day == before


@pytest.fixture
def api_program(monkeypatch):
    from app.config import settings
    if not settings.DATABASE_URL.endswith(('/nutrismart_training_test', '/nutrismart_advisor_qa')):
        pytest.skip('Cần DB kiểm thử riêng cho luyện tập hoặc góp ý GVHD')
    from app.database import SessionLocal
    from app.deps import get_db, get_current_user
    from app.main import app
    from app.services import guardrails, plan_access, plan_progress
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from test_plan_progress import _create_program
    db = SessionLocal()
    user, plan, checkin = _create_program(db, started_at=plan_progress.today_vn())
    old = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    monkeypatch.setattr(guardrails, 'active_plan_safety_status', lambda *a, **k: {'allowed':True})
    monkeypatch.setattr(plan_access, 'get_plan_access', lambda *a, **k: {'can_use_current_plan':True,'can_generate':True})
    try:
        yield db, user, plan, checkin, TestClient(app)
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(old)
        db.rollback()
        db.execute(text('DELETE FROM users WHERE id=:id'), {'id':user.id})
        db.commit(); db.close()


SETTINGS = {'forms':['weight'], 'priority_groups':[], 'level':'beginner', 'days_per_week':3, 'equipment':'gym'}


def test_bat_doi_lap_tat_khong_cong_don_va_dong_bo_menu(api_program):
    db, user, plan, checkin, client = api_program
    root = '/api/v1/training'
    first = client.put(root, json=SETTINGS)
    assert first.status_code == 200, first.text
    state = first.json()['energy']
    assert state['status'] == 'APPLIED'
    after = state['applied_target']
    assert after == 2000 + state['delta_kcal']
    assert user.profile.daily_calorie_target == plan.daily_kcal_target == after
    assert sum(m['kcal'] for m in plan.content['days'][-1]['meals']) == after
    assert first.json()['exercise_meta']['train_days_per_week'] == 3
    menu = deepcopy(plan.content['days'])
    again = client.put(root, json=SETTINGS).json()['energy']
    assert again['applied_target'] == after
    assert plan.content['days'] == menu
    changed = client.put(root, json={**SETTINGS, 'days_per_week':5}).json()
    assert changed['exercise_meta']['train_days_per_week'] == 5
    assert changed['energy']['base_target'] == 2000
    assert changed['energy']['applied_target'] == 2000 + changed['energy']['delta_kcal']
    assert client.delete(root).status_code == 204
    assert plan.daily_kcal_target == user.profile.daily_calorie_target == 2000
    assert sum(m['kcal'] for m in plan.content['days'][-1]['meals']) == 2000


def test_khong_doi_luong_da_an_va_khong_cong_nhat_ky_lan_hai(api_program):
    from app.models import MealLog, ActivityLog
    from app.services.plan_progress import today_vn
    db, user, plan, checkin, client = api_program
    original = deepcopy(plan.content['days'][0])
    meal = MealLog(user_id=user.id, meal_type='BREAKFAST', quantity=1, calories_kcal=500, log_date=today_vn())
    db.add(meal); db.commit()
    first = client.put('/api/v1/training', json=SETTINGS)
    assert first.status_code == 200, first.text
    target = first.json()['energy']['applied_target']
    assert plan.content['days'][0] == original
    assert meal.calories_kcal == 500
    db.add(ActivityLog(user_id=user.id, source_type='MANUAL', duration_min=30, calories_burned=300))
    db.commit()
    row = client.get('/api/v1/tracking/summary?days=1').json()[-1]
    assert row['daily_calorie_target'] == target
    assert row['kcal_burned'] == 300
    assert row['kcal_remaining'] == target - 500


def test_ho_so_y_te_khong_tu_sua_chi_dinh(api_program, monkeypatch):
    from app.services import plan_access
    db, user, plan, checkin, client = api_program
    original = deepcopy(plan.content)
    monkeypatch.setattr(plan_access, 'is_under_medical_control', lambda *a: True)
    result = client.put('/api/v1/training', json=SETTINGS)
    assert result.status_code == 200, result.text
    assert result.json()['energy']['status'] == 'EXPERT_REVIEW_REQUIRED'
    assert user.profile.daily_calorie_target == plan.daily_kcal_target == 2000
    assert plan.content == original
    from app.models import TrainingProgram
    from app.services.plan_progress import today_vn
    program = db.get(TrainingProgram, user.id)
    energy.adopt_directive(db, user, 1980)
    user.profile.daily_calorie_target = 1980
    db.flush()
    energy.apply(db, user, program, today_vn())
    assert program.energy_state['status'] == 'DIRECTIVE_RETAINED'
    assert program.energy_state['proposed_target'] == 1980


def test_thieu_can_nang_khong_tu_tao_muc_calo(api_program, monkeypatch):
    db, user, plan, checkin, client = api_program
    monkeypatch.setattr(energy, 'latest_body_metric', lambda *a: None)
    result = client.put('/api/v1/training', json=SETTINGS)
    assert result.status_code == 200, result.text
    assert result.json()['energy']['status'] == 'MISSING_PROFILE'
    assert plan.daily_kcal_target == user.profile.daily_calorie_target == 2000


def test_nhap_moi_khong_ap_truoc_duyet_va_khong_cong_trung_sau_duyet(api_program):
    db, user, plan, checkin, client = api_program
    from app.models import TrainingProgram
    client.put('/api/v1/training', json=SETTINGS)
    program = db.get(TrainingProgram, user.id)
    before = deepcopy(program.energy_state)
    proposed = energy.preview_target(db, user, 2100)
    tagged = energy.tag_draft(db, user, {'days':[]}, proposed)
    assert program.energy_state == before
    assert user.profile.daily_calorie_target == before['applied_target']
    from types import SimpleNamespace
    approved = SimpleNamespace(content=tagged, daily_kcal_target=proposed)
    energy.adopt_approved_plan(db, user, approved)
    assert program.energy_state['base_target'] == 2100
    assert program.energy_state['applied_target'] == proposed
    from app.services.body_metrics import latest_body_metric
    latest_body_metric(db, user.id).weight_kg = 80
    db.flush()
    proposed = energy.preview_target(db, user, 2400)
    tagged = energy.tag_draft(db, user, {'days':[]}, proposed)
    energy.adopt_approved_plan(db, user, SimpleNamespace(content=tagged, daily_kcal_target=proposed))
    assert program.energy_state['base_target'] == 2400


def test_lich_su_calo_giu_nguyen_truoc_ngay_doi(api_program):
    from datetime import timedelta
    from app.services.plan_progress import today_vn
    db, user, plan, checkin, client = api_program
    yesterday = today_vn() - timedelta(days=1)
    plan.start_date = checkin.start_date = yesterday
    db.commit()
    result = client.put('/api/v1/training', json=SETTINGS)
    assert result.status_code == 200, result.text
    rows = client.get('/api/v1/tracking/summary?days=2').json()
    assert next(r for r in rows if r['day'] == yesterday.isoformat())['daily_calorie_target'] == 2000
    assert rows[-1]['daily_calorie_target'] == result.json()['energy']['applied_target']


def test_chi_ghi_van_dong_van_cap_nhat_khau_phan_hom_nay(api_program):
    from app.services import plan_progress
    from app.models import ActivityLog
    db, user, plan, checkin, client = api_program
    plan_progress.save_progress(db, user, plan.id, plan_progress.today_vn(), ['exercise'])
    db.commit()
    assert db.query(ActivityLog).filter(ActivityLog.user_id == user.id, ActivityLog.source_type == 'PLAN').count() == 1
    response = client.put('/api/v1/training', json=SETTINGS)
    assert response.status_code == 200, response.text
    assert sum(m['kcal'] for m in plan.content['days'][0]['meals']) == plan.daily_kcal_target
    assert db.query(ActivityLog).filter(ActivityLog.user_id == user.id, ActivityLog.source_type == 'PLAN').count() == 0
