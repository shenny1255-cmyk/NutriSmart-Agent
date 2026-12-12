import uuid
import pytest
from test_expert_medical_assistance import medical_api  # noqa: F401
from test_training_energy import api_program  # noqa: F401


def upload(db, user, client):
    from app.services import consent
    from test_medical_attachments import image_bytes
    consent.record(db, user.id, 'MEDICAL_REVIEW', True, 'TEST'); db.commit()
    response = client.post('/api/v1/medical/documents', files={'file': ('record.png', image_bytes(), 'image/png')})
    assert response.status_code == 201, response.text
    return response.json()


def test_muc_tieu_thuong_tai_tep_la_expert_xem_ngay_khong_can_ai(medical_api, monkeypatch):
    from app.config import settings
    from app.models import MedicalReview
    db, user, _, _, client = medical_api
    monkeypatch.setattr(settings, 'MEDICAL_REVIEW_MODE', 'off')
    doc = upload(db, user, client)
    assert doc['review_id']
    assert doc['is_active'] is True
    assert db.get(MedicalReview, uuid.UUID(doc['review_id'])).status == 'PENDING'
    assert doc['pages'] == []


def test_bat_tat_tep_chi_tac_dong_tham_khao_khong_huy_chi_dinh(medical_api):
    from app.services import medical_records
    db, user, _, _, client = medical_api
    first = upload(db, user, client)
    second = upload(db, user, client)
    response = client.patch('/api/v1/medical/documents/'+first['id'], json={'is_active': False})
    assert response.status_code == 200, response.text
    assert response.json()['is_active'] is False
    assert medical_records.reference_context(db, user)['document_ids'] == [second['id']]
    assert client.patch('/api/v1/medical/documents/'+str(uuid.uuid4()), json={'is_active': False}).status_code == 404
    with pytest.raises(Exception) as error:
        medical_records.select_documents(db, user, [uuid.uuid4()])
    assert error.value.status_code == 404


def test_chi_danh_gia_expert_da_xac_nhan_voi_tep_dang_ap_dung_di_vao_prompt(medical_api):
    from app.models import MedicalReview
    from app.services import medical_records
    db, user, _, _, client = medical_api
    doc = upload(db, user, client)
    review = db.get(MedicalReview, uuid.UUID(doc['review_id']))
    review.document_assessment = {'document_ids': [doc['id']], 'nutrition_notes': 'Hạn chế muối', 'exercise_notes': 'Vận động nhẹ', 'published_at': '2026-12-12', 'suitability': 'ADJUST'}
    db.commit()
    assert medical_records.reference_context(db, user)['expert_guidance'][0]['nutrition_notes'] == 'Hạn chế muối'
    client.patch('/api/v1/medical/documents/'+doc['id'], json={'is_active': False})
    assert medical_records.reference_context(db, user)['expert_guidance'] == []


def test_ai_doi_chieu_chi_nhan_xet_mon_bai_co_trong_lo_trinh(monkeypatch):
    import json
    from types import SimpleNamespace
    from app.services import medical_documents, medical_review_ai
    monkeypatch.setattr(medical_documents, 'extract_local', lambda *a, **k: [{'page': 1, 'text': 'Hạn chế muối và vận động nặng'}])
    assessment = {'nutrition_notes': 'Giảm muối', 'exercise_notes': 'Trao đổi với Expert', 'suitability': 'CONFLICT', 'conflicts': [{'item_id': 'meal:0:0', 'reason': 'Cần giảm muối'}, {'item_id': 'invented', 'reason': 'Không có'}]}
    monkeypatch.setattr(medical_review_ai.ollama_client, 'chat', lambda *a, **k: json.dumps({'considerations': [], 'questions': [], 'assessment': assessment}))
    result = medical_review_ai.analyze([SimpleNamespace(id='doc', mime_type='image/png', content=b'fake')], {'current_plan': {'id': 'plan', 'items': [{'item_id': 'meal:0:0', 'name': 'Cá kho', 'kind': 'meal'}]}})
    assert result['assessment']['conflicts'] == [{'item_id': 'meal:0:0', 'name': 'Cá kho', 'kind': 'meal', 'reason': 'Cần giảm muối'}]


def test_expert_cong_bo_danh_gia_chan_ho_so_cu_va_nguoi_dung_xem_duoc(medical_api):
    from app.main import app
    from app.deps import get_current_user
    from app.models import User, AuditLog, MedicalReview
    from app.services import medical_records
    db, user, plan, _, client = medical_api
    doc = upload(db, user, client)
    root = '/api/v1/expert/medical-reviews/'+doc['review_id']
    assert client.get(root+'/assessment-context').status_code == 403
    expert = User(email=f'advisor-{uuid.uuid4().hex}@test.local', password_hash='test', role='EXPERT')
    db.add(expert); db.commit(); expert_id = expert.id
    try:
        app.dependency_overrides[get_current_user] = lambda: expert
        context = client.get(root+'/assessment-context').json()
        body = {'document_ids':[doc['id']], 'documents_verified':False, 'plan_version':context['current_plan']['version'],
                'records_version':context['records_version'], 'suitability':'ADJUST', 'nutrition_notes':'Giảm muối', 'exercise_notes':'Tập nhẹ', 'conflicts':[]}
        assert client.put(root+'/assessment', json=body).status_code == 422
        body['documents_verified'] = True
        assert client.put(root+'/assessment', json={**body,'plan_version':'changed'}).status_code == 409
        assert client.put(root+'/assessment', json={**body,'conflicts':[{'item_id':'foreign','reason':'Không hợp lệ'}]}).status_code == 422
        response = client.put(root+'/assessment', json=body)
        assert response.status_code == 200, response.text
        assert db.get(MedicalReview, uuid.UUID(doc['review_id'])).status == 'CLEARED'
        assert plan.status == 'ACTIVE'
        app.dependency_overrides[get_current_user] = lambda: user
        result = client.get('/api/v1/medical/assessments').json()[0]
        assert result['applies_now'] and result['plan_unchanged']
        assert result['nutrition_notes'] == 'Giảm muối'
        assert medical_records.reference_context(db, user)['expert_guidance']
        assert client.get(root+'/assessment-context').status_code == 403
    finally:
        db.rollback()
        app.dependency_overrides[get_current_user] = lambda: user
        db.query(AuditLog).filter(AuditLog.actor_id == expert_id).delete(synchronize_session=False)
        db.query(User).filter(User.id == expert_id).delete(synchronize_session=False); db.commit()


def test_tat_ho_so_khong_huy_chi_dinh_con_hieu_luc(medical_api):
    from datetime import datetime, timezone, timedelta
    from app.models import MedicalNutritionDirective
    from app.services import plan_access
    db,user,_,_,client = medical_api
    doc = upload(db,user,client)
    directive = MedicalNutritionDirective(user_id=user.id, version=1, status='ACTIVE', expires_at=datetime.now(timezone.utc)+timedelta(days=20), approved_kcal_target=1800)
    db.add(directive);db.commit()
    assert client.patch('/api/v1/medical/documents/'+doc['id'], json={'is_active':False}).status_code == 200
    assert plan_access.valid_active_directive(db,user.id).id == directive.id
    assert plan_access.is_under_medical_control(db,user)


def test_tao_lo_trinh_chi_chon_tep_cua_minh_va_bo_qua_tep_da_tat(medical_api, monkeypatch):
    from types import SimpleNamespace
    from app.services import plan_jobs
    db,user,plan,_,client = medical_api
    first=upload(db,user,client); second=upload(db,user,client)
    calls=[]
    def enqueue(*args,**kwargs):
        calls.append(kwargs); return SimpleNamespace(id='test-advisor-job',status='QUEUED')
    monkeypatch.setattr(plan_jobs,'enqueue',enqueue)
    body={'height_cm':170,'weight_kg':70,'duration_months':1,'confirm_recreate':True,'expected_active_plan_id':str(plan.id)}
    denied=client.post('/api/v1/plans/generate',json={**body,'medical_document_ids':[str(uuid.uuid4())]})
    assert denied.status_code == 404,denied.text
    result=client.post('/api/v1/plans/generate',json={**body,'medical_document_ids':[second['id']]})
    assert result.status_code == 202,result.text
    assert calls[0]['profile_data']['medical_records']['document_ids'] == [second['id']]
    from app.models import MedicalAttachment
    assert db.get(MedicalAttachment,uuid.UUID(first['id'])).is_active is False
