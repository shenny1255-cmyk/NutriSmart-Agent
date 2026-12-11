import pytest
from pydantic import ValidationError
from app.schemas import TrainingSettingsIn
from app.services import training

BASE = {'forms':['weight','calisthenics'], 'level':'intermediate', 'days_per_week':5, 'equipment':'gym'}


def test_ty_le_hai_hinh_thuc_phai_dung_tong_va_dung_ten():
    assert TrainingSettingsIn(**BASE, form_weights={'weight':70,'calisthenics':30}).form_weights['weight'] == 70
    for bad in [{'weight':80,'calisthenics':30}, {'weight':100,'cardio':0}, {'weight':0,'calisthenics':100}]:
        with pytest.raises(ValidationError):
            TrainingSettingsIn(**BASE, form_weights=bad)
    with pytest.raises(ValidationError):
        TrainingSettingsIn(**{**BASE,'forms':['weight','weight']})
    with pytest.raises(ValidationError):
        TrainingSettingsIn(**{**BASE,'equipment':'none'})


def test_lich_thuc_su_thay_doi_theo_ty_le_thoi_luong():
    def share(weights):
        week = training.build_week({**BASE,'form_weights':weights}, 'GAIN_MUSCLE', set(), 70)
        mix = training.mix_summary(week, weights)
        assert all(len({m['id'] for m in d['exercises']}) == len(d['exercises']) for d in week)
        assert mix['warmup_minutes'] > 0
        return mix['actual_pct']['weight']
    assert 60 <= share({'weight':70,'calisthenics':30}) <= 80
    assert share({'weight':30,'calisthenics':70}) < 40


def test_khoi_dong_khong_tinh_vao_ty_le_bai_chinh():
    week = training.build_week({**BASE,'forms':['calisthenics'],'equipment':'none','form_weights':{'calisthenics':100}}, 'MAINTAIN', set(), 70)
    summary = training.mix_summary(week, {'calisthenics':100})
    assert summary['actual_pct']['calisthenics'] == 100
    assert all(training.exercise_data(m)['equipment'] == 'none' for d in week for m in d['exercises'])


def test_goi_y_theo_muc_tieu_va_dung_cu():
    muscle = training.recommendation('GAIN_MUSCLE', [], 'gym')
    home = training.recommendation('GAIN_WEIGHT', [], 'none')
    loss = training.recommendation('LOSE_WEIGHT', [], 'gym')
    assert muscle['form_weights']['weight'] > muscle['form_weights']['cardio']
    assert 'weight' not in home['forms']
    assert loss['form_weights']['cardio'] >= 50
    assert sum(loss['form_weights'].values()) == 100
    assert 'sources' in muscle


def test_lich_co_ty_le_van_loc_rui_ro_va_khong_failure_khi_co_benh_nen():
    risks = training.risks_from(['Tăng huyết áp', 'Thoái hóa khớp gối'])
    settings = {**BASE, 'days_per_week':7, 'form_weights':{'weight':70,'calisthenics':30}}
    week = training.build_week(settings, 'LOSE_WEIGHT', risks, 70, True)
    assert len(week) == 5
    for day in week:
        for move in day['exercises']:
            assert not (training.exercise_data(move)['avoid'] & risks)
            assert all(s['rir'] != 0 for s in move['sets'])


from test_training_energy import api_program  # noqa: E402,F401


def test_api_ty_le_va_tong_calo_ca_chuong_trinh(api_program):
    from app.models import ActivityLog
    db, user, plan, checkin, client = api_program
    payload = {**BASE,'form_weights':{'weight':70,'calisthenics':30}}
    result = client.put('/api/v1/training',json=payload)
    assert result.status_code == 200, result.text
    assert result.json()['settings']['form_weights'] == payload['form_weights']
    repeated = client.put('/api/v1/training',json=payload)
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()['exercise_totals'] == result.json()['exercise_totals']
    assert repeated.json()['energy']['applied_target'] == result.json()['energy']['applied_target']
    assert client.put('/api/v1/training',json={**payload,'form_weights':{'weight':70,'calisthenics':40}}).status_code == 422
    db.add(ActivityLog(user_id=user.id, source_type='GYM', duration_min=10, calories_burned=123))
    db.commit()
    plan_data = client.get('/api/v1/plans/active')
    assert plan_data.status_code == 200, plan_data.text
    data = plan_data.json()
    expected = sum((s.get('session') or {}).get('kcal',0) for s in data['training_days'].values())
    assert data['exercise_totals']['planned_kcal'] == expected
    assert data['exercise_totals']['logged_kcal'] == 123
    assert data['exercise_totals']['planned_sessions'] == 20
