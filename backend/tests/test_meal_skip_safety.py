from datetime import date, timedelta
import pytest

from app.services import meal_skip_safety as safety


def test_cam_ba_do_bon_va_bua_an_ngat_chuoi():
    d=date(2026,12,15)
    events={(d,0):True,(d,1):True,(d,2):True}
    assert safety.evaluate(events)['level']=='ORANGE'
    events[(d+timedelta(days=1),0)]=True
    assert safety.evaluate(events)['blocked']
    events[(d+timedelta(days=1),1)]=False
    assert safety.evaluate(events)['level']=='NONE'


def test_khong_suy_dien_ngay_trong_va_bua_phu_khong_phai_bua_chinh():
    d=date(2026,12,15)
    assert safety.evaluate({(d,0):True,(d,2):True})['consecutive_skips']==1
    assert safety.evaluate({(d,0):True,(d,1):True,(d,3):True})['consecutive_skips']==2


def test_canh_bao_do_khong_phai_chan_doan():
    d=date(2026,12,15)
    result=safety.evaluate({(d,0):True,(d,1):True,(d,2):True,(d+timedelta(days=1),0):True})
    assert result['policy_type']=='APP_SAFETY_RULE'
    assert result['source_ids']==['skipped-meals','skip-hypoglycemia']


def test_api_chan_bua_thu_nam_nhung_cho_huy_va_ghi_bua_an():
    from test_plan_progress import _create_program, _progress_schema_up
    if not _progress_schema_up():
        pytest.skip('Cần PostgreSQL test')
    from app.database import SessionLocal
    from app.models import User
    from app.services.plan_progress import set_meal_skipped,save_progress
    db=SessionLocal();user=None
    d=date.today()-timedelta(days=1)
    try:
        user,plan,_=_create_program(db,started_at=d)
        for day,slot in [(d,0),(d,1),(d,2),(d+timedelta(days=1),0)]:
            result=set_meal_skipped(db,user,plan.id,day,slot,True,today=d+timedelta(days=1));db.commit()
        assert result['skip_safety']['level']=='RED'
        with pytest.raises(RuntimeError,match='Tạm khóa'):
            set_meal_skipped(db,user,plan.id,d+timedelta(days=1),1,True,today=d+timedelta(days=1))
        db.rollback()
        from fastapi.testclient import TestClient
        from app.main import app
        from app.security import create_access_token
        headers={'Authorization':'Bearer '+create_access_token(str(user.id))}
        client=TestClient(app)
        rejected=client.put(f'/api/v1/plans/{plan.id}/days/{d+timedelta(days=1)}/skipped',headers=headers,json={'slot':1,'skipped':True})
        assert rejected.status_code==409,rejected.text
        assert client.get('/api/v1/plans/meal-skip-safety',headers=headers).json()['level']=='RED'
        # Request lặp không tăng đếm và hủy luôn được phép.
        set_meal_skipped(db,user,plan.id,d+timedelta(days=1),0,True,today=d+timedelta(days=1));db.commit()
        result=set_meal_skipped(db,user,plan.id,d+timedelta(days=1),0,False,today=d+timedelta(days=1));db.commit()
        assert result['skip_safety']['level']=='ORANGE'
        save_progress(db,user,plan.id,d+timedelta(days=1),['meal:0'],today=d+timedelta(days=1));db.commit()
        assert safety.status(db,user,today=d+timedelta(days=1))['level']=='NONE'
    finally:
        db.rollback()
        if user is not None:
            db.query(User).filter(User.id==user.id).delete(synchronize_session=False);db.commit()
        db.close()
