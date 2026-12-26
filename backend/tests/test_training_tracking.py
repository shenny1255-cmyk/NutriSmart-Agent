from app.services import training_tracking as tracking


SESSION = {"exercises": [{"id": "squat", "sets": [{}, {}]}, {"id": "row", "sets": [{}, {}]}]}


def test_tap_du_mot_bai_khong_bu_bai_khac():
    state = tracking.evaluate(SESSION, {"squat": 99, "row": 0, "_finalized": True}, closed=True)
    assert state["status"] == "BELOW_TARGET"
    assert not state["complete"]
    assert state["sets_done"] == 2


def test_du_hiep_can_ghi_nhat_ky_moi_hoan_thanh():
    assert tracking.evaluate(SESSION, {})["status"] == "NOT_STARTED"
    assert tracking.evaluate(SESSION, {"squat": 1})["status"] == "PARTIAL"
    assert not tracking.evaluate(SESSION, {"squat": 2, "row": 2})["complete"]
    assert tracking.evaluate(SESSION, {"squat": 2, "row": 2, "_finalized": True})["complete"]
    assert tracking.evaluate(None, {})["status"] == "REST"


def test_khong_tu_dat_ty_trong_anh_huong_danh_gia():
    assert tracking.adherence(90, None) == 90
    assert tracking.adherence(90, {"planned_days": 0}) == 90
    # Khi tự báo cáo tốt nhưng chưa tập, không coi là tuân thủ cao để tự đổi kcal.
    assert tracking.adherence(90, {"planned_days": 3, "completion_pct": 10}) == 10


def test_api_noi_tung_hiep_voi_ngay_va_nhat_ky(monkeypatch):
    import pytest
    from sqlalchemy import text
    from app.config import settings
    if not settings.DATABASE_URL.endswith(('/nutrismart_training_test', '/nutrismart_advisor_qa')):
        pytest.skip('Cần DB kiểm thử riêng cho luyện tập hoặc góp ý GVHD')
    from app.database import SessionLocal
    from app.deps import get_db, get_current_user
    from app.main import app
    from app.models import ActivityLog, TrainingProgram
    from app.services import plan_access, guardrails, plan_progress
    from fastapi.testclient import TestClient
    from test_plan_progress import _create_program

    db = SessionLocal()
    user, plan, checkin = _create_program(db, started_at=plan_progress.today_vn())
    monkeypatch.setattr(plan_access, 'get_plan_access', lambda *a, **k: {'can_use_current_plan':True,'can_generate':True})
    monkeypatch.setattr(guardrails, 'active_plan_safety_status', lambda *a, **k: {'allowed': True})
    old = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    day = plan_progress.today_vn().isoformat()
    settings_in = {'forms':['weight'], 'priority_groups':[], 'level':'beginner', 'days_per_week':7, 'equipment':'gym'}
    root = '/api/v1/training'
    plan_root = f'/api/v1/plans/{plan.id}/days/{day}'
    keys = ['meal:0','meal:1','meal:2','exercise']
    try:
        result = client.put(root, json=settings_in)
        assert result.status_code == 200, result.text
        today = result.json()['today']
        assert today
        assert client.post(root+'/complete').status_code == 422
        assert client.post(plan_root+'/complete', json={'checked_items':keys}).status_code == 409
        first = today['exercises'][0]
        assert client.put(root+'/progress',json={'exercise_id':first['id'],'sets_done':1}).status_code == 200
        partial = client.post(root+'/complete')
        assert partial.status_code == 200, partial.text
        assert not partial.json()['completed_today']
        assert partial.json()['training_status']['status'] == 'PARTIAL'
        assert client.post(plan_root+'/complete', json={'checked_items':keys}).status_code == 409
        for move in today['exercises']:
            result = client.put(root+'/progress',json={'exercise_id':move['id'],'sets_done':len(move['sets'])})
            assert result.status_code == 200, result.text
        # Đủ hiệp nhưng chưa ghi Nhật ký chưa đạt ngày.
        assert client.post(plan_root+'/complete', json={'checked_items':keys}).status_code == 409
        result = client.post(root+'/complete')
        assert result.status_code == 200 and result.json()['completed_today'], result.text
        assert client.post(root+'/complete').status_code == 409
        logs = db.query(ActivityLog).filter(ActivityLog.user_id == user.id).all()
        assert len(logs) == 1 and logs[0].source_type == 'GYM'
        result = client.post(plan_root+'/complete',json={'checked_items':keys})
        assert result.status_code == 200 and result.json()['goal_met'], result.text
        summary = tracking.summary(db, user, plan_progress.today_vn(), plan_progress.today_vn())
        assert summary['completed_days'] == 1
        checkin.due_date = plan_progress.today_vn()
        checkin.period_end = plan_progress.today_vn()
        db.commit()
        report = client.post(f'/api/v1/plans/checkins/{checkin.id}/submit', json={
            'actual_weight_kg':70, 'actual_activity_level':3, 'adherence_pct':90,
            'energy_level':3, 'hunger_level':3, 'sleep_quality':3,
        })
        assert report.status_code == 200, report.text
        assert report.json()['training_summary']['completed_days'] == 1
        assert 'Luyện tập:' in report.json()['recommendation_reason']
        reopened = client.post(f'/api/v1/plans/checkins/{checkin.id}/reopen')
        assert reopened.status_code == 200, reopened.text
        assert reopened.json()['training_summary'] is None
        # Sửa giảm số hiệp thu hồi hoàn thành, nhưng không nhân đôi log.
        client.put(root+'/progress',json={'exercise_id':first['id'],'sets_done':0})
        assert client.post(plan_root+'/complete',json={'checked_items':keys}).status_code == 409
        client.post(root+'/complete')
        assert db.query(ActivityLog).filter(ActivityLog.user_id == user.id).count() == 1
        record = dict(db.get(TrainingProgram,user.id).progress)
        assert client.delete(root).status_code == 204
        assert db.get(TrainingProgram,user.id).progress == record
        assert client.get(root).json()['active'] is False
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old)
        db.rollback()
        db.execute(text('DELETE FROM users WHERE id=:id'), {'id':user.id})
        db.commit()
        db.close()
