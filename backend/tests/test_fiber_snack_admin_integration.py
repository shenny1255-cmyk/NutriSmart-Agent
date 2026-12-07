"""Chỉ chạy khi MEDICAL_TEST_ISOLATED=1, trên cơ sở dữ liệu kiểm thử riêng."""
import os
import uuid
import pytest
from sqlalchemy import text
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Food, MealLog, User
from app.services import plan_progress
from test_medical_document_workflow import accounts
from test_plan_progress import _create_program

pytestmark=pytest.mark.skipif(os.getenv('MEDICAL_TEST_ISOLATED')!='1',reason='Cần DB kiểm thử riêng')
client=TestClient(app)


def test_manual_fiber_survives_save_read_and_quantity(accounts):
    owner=accounts[0]
    name=f'Món kiểm thử chất xơ {uuid.uuid4().hex[:8]}'
    response=client.post('/api/v1/tracking/meals',headers=owner[1],json={
        'food_name':name,'calories_kcal':200,'fiber_g':4,'quantity':1.5,'meal_type':'SNACK'})
    try:
        assert response.status_code==200,response.text
        assert response.json()['fiber_g']==6
        rows=client.get('/api/v1/tracking/meals',headers=owner[1]).json()
        assert next(row for row in rows if row['food_name']==name)['fiber_g']==6
    finally:
        with SessionLocal() as db:
            food=db.query(Food).filter(Food.name==name).first()
            if food:
                db.query(MealLog).filter(MealLog.food_id==food.id).delete()
                db.delete(food);db.commit()


def test_snack_does_not_affect_completion_but_logs_nutrients():
    with SessionLocal() as db:
        user,plan,_=_create_program(db,started_at=plan_progress.today_vn())
        try:
            plan.content={**plan.content,'days':[{**day,'meals':[*day['meals'],
                {'type':'Phụ','name':'Chuối [100g]','kcal':100,'optional':True}]} for day in plan.content['days']]}
            db.commit()
            date=plan_progress.today_vn()
            required=['meal:0','meal:1','meal:2','exercise']
            result=plan_progress.complete_progress(db,user,plan.id,date,required,today=date)
            assert result['status']=='COMPLETED'
            plan_progress.save_progress(db,user,plan.id,date,[*required,'meal:3'],today=date)
            db.flush()
            snacks=db.query(MealLog).filter(MealLog.user_id==user.id,MealLog.meal_type=='SNACK').all()
            assert len(snacks)==1 and float(snacks[0].calories_kcal)==100
            plan_progress.save_progress(db,user,plan.id,date,required,today=date)
            assert not db.query(MealLog).filter(MealLog.user_id==user.id,MealLog.meal_type=='SNACK').all()
        finally:
            db.rollback()
            db.execute(text('DELETE FROM audit_logs WHERE actor_id=:id'),{'id':user.id})
            db.query(User).filter(User.id==user.id).delete(synchronize_session=False)
            db.commit()


def test_admin_moderates_content_but_cannot_review_medical(accounts):
    owner,_,expert,admin=accounts
    for path in ['/api/v1/admin/users','/api/v1/expert/documents/pending','/api/v1/expert/chat-flags']:
        response=client.get(path,headers=admin[1])
        assert response.status_code==200,response.text
    fake=uuid.uuid4()
    for path in [f'/api/v1/expert/documents/{fake}/review',f'/api/v1/expert/chat-flags/{fake}/resolve']:
        assert client.patch(path,headers=admin[1],json={}).status_code==422
        assert client.patch(path,headers=expert[1],json={}).status_code==403
    assert client.get('/api/v1/expert/medical-reviews',headers=admin[1]).status_code==403
    response=client.patch(f'/api/v1/admin/users/{owner[0]}/role',headers=admin[1],json={'role':'EXPERT'})
    assert response.status_code==200,response.text
    assert response.json()['role']=='EXPERT'
    assert client.get('/api/v1/auth/me',headers=owner[1]).status_code==401
    assert client.get('/api/v1/admin/users',headers=expert[1]).status_code==403
