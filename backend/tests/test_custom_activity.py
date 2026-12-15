from datetime import datetime,time
import pytest
from pydantic import ValidationError
from app.schemas import ManualActivityIn


def test_bai_tap_tu_nhap_can_ten_va_kcal_khong_tu_doan_met():
    value=ManualActivityIn(exercise_name='  Bài tập riêng tại nhà  ',duration_min=30,calories_burned=120)
    assert value.exercise_name=='Bài tập riêng tại nhà'
    assert value.exercise_id is None


@pytest.mark.parametrize('body',[
    {},{'exercise_name':'   ','calories_burned':100},
    {'exercise_name':'Bài tập riêng'},
    {'exercise_id':1,'exercise_name':'Bài tập riêng','calories_burned':100},
    {'exercise_name':'Bài tập riêng','calories_burned':float('nan')},
])
def test_chan_du_lieu_bai_tap_mo_ho(body):
    with pytest.raises(ValidationError):
        ManualActivityIn(duration_min=30,**body)


def test_api_bai_tap_rieng_luu_doc_xoa_va_dong_bo_khong_tao_danh_muc():
    from test_plan_progress import _create_program,_progress_schema_up
    if not _progress_schema_up():pytest.skip('Cần Postgres test')
    from app.database import SessionLocal
    from app.models import User,Exercise,ActivityLog
    from app.services import plan_progress
    from app.main import app
    from app.security import create_access_token
    from fastapi.testclient import TestClient
    db=SessionLocal();user=None
    try:
        day=plan_progress.today_vn()
        user,plan,_=_create_program(db,started_at=day)
        total=db.query(Exercise).count()
        client=TestClient(app);headers={'Authorization':'Bearer '+create_access_token(str(user.id))}
        body={'exercise_name':'Bài tập tự nhập QA','duration_min':30,'calories_burned':180,'started_at':datetime.combine(day,time(12),plan_progress.LOCAL_TIMEZONE).isoformat()}
        response=client.post('/api/v1/tracking/activities',headers=headers,json=body)
        assert response.status_code in (200,201),response.text
        result=response.json();assert result['plan_synced']
        rows=client.get(f'/api/v1/tracking/activities?d={day}',headers=headers).json()
        assert any(r['id']==result['id'] and r['exercise_name']==body['exercise_name'] for r in rows)
        assert db.query(Exercise).count()==total
        assert db.get(ActivityLog,result['id']).exercise_id is None
        too_high=client.post('/api/v1/tracking/activities',headers=headers,json={**body,'duration_min':1,'calories_burned':100})
        assert too_high.status_code==422
        assert client.delete(f"/api/v1/tracking/activities/{result['id']}",headers=headers).status_code in (200,204)
        assert client.get(f'/api/v1/tracking/activities?d={day}',headers=headers).json()==[]
    finally:
        db.rollback()
        if user is not None:
            db.query(User).filter(User.id==user.id).delete(synchronize_session=False);db.commit()
        db.close()
