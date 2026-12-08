"""Chạy với MEDICAL_TEST_ISOLATED=1 và DATABASE_URL của DB kiểm thử riêng."""
import io
import os
import time
import uuid
from datetime import date
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import User, UserProfile, MedicalAttachment, MedicalReview, NutritionPlan, Exercise, AuditLog
from app.security import create_access_token, hash_password
from app.services import consent, medical_documents, plan_jobs, plan_generator
from app.services.body_metrics import upsert_body_metric

pytestmark = pytest.mark.skipif(os.getenv('MEDICAL_TEST_ISOLATED') != '1', reason='Cần DB kiểm thử riêng và MEDICAL_TEST_ISOLATED=1')
client = TestClient(app)


@pytest.fixture
def accounts():
    made = []
    with SessionLocal() as db:
        for role in ['USER', 'USER', 'EXPERT', 'ADMIN']:
            user = User(email=f'medical_{uuid.uuid4().hex}@example.com', password_hash=hash_password('Testing123!'), role=role)
            user.profile = UserProfile(full_name='Tài khoản kiểm thử', gender='FEMALE', birth_date=date(1994, 1, 1), activity_level=2, goal='MEDICAL' if role == 'USER' else 'MAINTAIN', daily_calorie_target=1800, ai_local_only=True)
            db.add(user); db.flush()
            upsert_body_metric(db, user.id, height_cm=160, weight_kg=60)
            consent.record(db, user.id, 'MEDICAL_REVIEW', True, 'TEST')
            consent.record(db, user.id, 'HEALTH_DATA', True, 'TEST')
            made.append((user.id, {'Authorization': f'Bearer {create_access_token(str(user.id), user.token_version)}'}))
        if not db.query(Exercise).filter(Exercise.name == 'Đi bộ').first():
            db.add(Exercise(name='Đi bộ', met_value=3.5))
        db.commit()
    yield made
    from sqlalchemy import text
    with SessionLocal() as db:
        db.execute(text('DELETE FROM audit_logs WHERE actor_id = ANY(CAST(:ids AS uuid[]))'), {'ids':[str(i[0]) for i in made]})
        db.query(User).filter(User.id.in_([i[0] for i in made])).delete(synchronize_session=False)
        db.commit()


def photo():
    img=Image.new('RGB',(400,500),'white'); img.paste('black',(40,40,360,120))
    out=io.BytesIO(); img.save(out,'PNG'); return out.getvalue()


def test_upload_review_generation_and_second_approval(accounts, monkeypatch):
    owner, other, expert, admin = accounts
    monkeypatch.setattr(medical_documents, 'extract_local', lambda *a: [{'page':1,'text':'Chỉ định gốc giả lập'}])
    def generated(**kw):
        return {'schedule_version':1, 'days':[{'day':i, 'meals':[{'type':s,'name':'Cơm gà [120g cơm, 100g ức gà]','kcal':600} for s in ['Sáng','Trưa','Tối']], 'exercise':{'name':'Đi bộ','duration_min':30,'calories_kcal':105}} for i in range(1,kw.get('program_days',7)+1)]}
    monkeypatch.setattr(plan_generator,'generate_program_content',generated)
    monkeypatch.setattr(plan_generator,'generate_content_with_repair',generated)
    upload = client.post('/api/v1/medical/documents',headers=owner[1],files={'file':('scan.png',photo(),'image/png')})
    assert upload.status_code == 201,upload.text
    doc = upload.json()['id']; content=f'/api/v1/medical/documents/{doc}/content'
    assert client.get(content,headers=other[1]).status_code == 404
    assert client.get(content,headers=admin[1]).status_code == 403
    assert client.get(content,headers=expert[1]).status_code == 404
    assert client.post('/api/v1/medical/submit',headers=other[1],json={'document_ids':[doc],'confirmed':True}).status_code == 409
    assert client.post('/api/v1/medical/submit',headers=owner[1],json={'document_ids':[doc],'confirmed':False}).status_code == 422
    assert client.post(f'/api/v1/medical/documents/{doc}/extract',headers=owner[1]).json()['extraction_status']=='EXTRACTED'
    submit = client.post('/api/v1/medical/submit',headers=owner[1],json={'document_ids':[doc],'confirmed':True})
    assert submit.status_code == 200,submit.text
    review=submit.json()['review_id']; decide=f'/api/v1/expert/medical-reviews/{review}/decide'
    assert client.get(content,headers=expert[1]).status_code == 200
    assert client.delete(f'/api/v1/medical/documents/{doc}',headers=owner[1]).status_code == 409
    payload={'decision':'APPROVED','approved_kcal_target':1800,'guideline_notes':'Chỉ định kiểm thử đã xác nhận'}
    assert client.patch(decide,headers=admin[1],json=payload).status_code==403
    assert client.patch(decide,headers=expert[1],json=payload).status_code==422
    payload['documents_verified']=True
    accepted=client.patch(decide,headers=expert[1],json=payload)
    assert accepted.status_code==200,accepted.text
    with SessionLocal() as db:
        row=db.get(MedicalReview,uuid.UUID(review)); job_id=row.user_submitted.get('generation_job_id')
    assert job_id
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        job=plan_jobs.get(job_id,owner[0])
        if job.status in ('DONE','FAILED'):break
        time.sleep(.05)
    assert job.status=='DONE',(job.error_code,job.error_message)
    assert job.plan_status=='PENDING_EXPERT_REVIEW'
    with SessionLocal() as db:
        plan=db.get(NutritionPlan,job.plan_id)
        assert plan.status=='PENDING_EXPERT_REVIEW'
        assert plan.content['medical_directive_id']==accepted.json()['directive_id']
    approve=f'/api/v1/expert/plan-reviews/{job.plan_id}/approve'
    assert client.post(approve,headers=admin[1],json={}).status_code==403
    assert client.post(approve,headers=owner[1],json={}).status_code==403
    activated=client.post(approve,headers=expert[1],json={})
    assert activated.status_code==200,activated.text
    assert activated.json()['status']=='ACTIVE'
    # Đổi tài liệu cần hồ sơ mới, không cho đọc lại OCR của bản đã đóng để ghi đè.
    assert client.post(f'/api/v1/medical/documents/{doc}/extract',headers=owner[1]).status_code==409
    with SessionLocal() as db:
        consent.record(db,owner[0],'MEDICAL_REVIEW',False,'TEST');db.commit()
    assert client.get(content,headers=expert[1]).status_code==403


def test_admin_has_no_management_or_expert_routes(accounts):
    admin=accounts[3]
    for method,path in [('post','/api/v1/plans/generate'),('get','/api/v1/medical/documents')]:
        assert getattr(client,method)(path,headers=admin[1]).status_code==403,path
    assert client.get('/api/v1/admin/audit',headers=admin[1]).status_code==200
    for path in ['/api/v1/expert/documents/pending','/api/v1/expert/chat-flags','/api/v1/admin/users']:
        assert client.get(path,headers=admin[1]).status_code==200


def test_log_cannot_expose_medical_text():
    from app.routers.admin import _safe_audit_data
    assert _safe_audit_data({'status':'APPROVED','diagnosis':'private','content':'private','guideline_notes':'private'})=={'status':'APPROVED'}
