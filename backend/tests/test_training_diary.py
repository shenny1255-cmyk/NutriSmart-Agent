from datetime import timedelta
from fastapi.testclient import TestClient
from app.main import app
from app.models import TrainingProgram
from app.services import plan_progress
from test_chat_flags import ctx,pytestmark  # noqa: F401


def test_nhat_ky_dung_ngay_chu_so_huu_va_khong_ghi_them_calo(ctx):
    from app.models import ActivityLog
    day=plan_progress.today_vn()-timedelta(days=1)
    session={'focus':'Buổi cũ','minutes':10,'kcal':40,'exercises':[{'id':'squat','name':'Squat','sets':[{'reps':'10'},{'reps':'10'}]}]}
    db=ctx['db']
    db.add(TrainingProgram(user_id=ctx['u1'].id,enabled=False,settings={},schedule_history=[
        {'date':day.isoformat(),'active':True,'settings':{}},
        {'date':(day+timedelta(days=1)).isoformat(),'active':False,'settings':{}}],
        progress={day.isoformat():{'_session':session,'squat':99,'_finalized':True}}))
    db.commit()
    count=db.query(ActivityLog).filter(ActivityLog.user_id==ctx['u1'].id).count()
    client=TestClient(app);headers={'Authorization':f"Bearer {ctx['tok1']}"}
    response=client.get(f'/api/v1/training/diary?d={day}',headers=headers)
    assert response.status_code==200,response.text
    state=response.json()['training']
    assert state['status']=='COMPLETED'
    assert state['session']['focus']=='Buổi cũ'
    assert state['session']['exercises'][0]['sets_done']==2
    assert client.get(f'/api/v1/training/diary?d={day}',headers={'Authorization':f"Bearer {ctx['tok2']}"}).json()['training'] is None
    assert client.get(f'/api/v1/training/diary?d={day+timedelta(days=2)}',headers=headers).status_code==422
    assert db.query(ActivityLog).filter(ActivityLog.user_id==ctx['u1'].id).count()==count
