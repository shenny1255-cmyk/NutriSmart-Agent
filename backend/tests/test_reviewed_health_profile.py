"""Hồ sơ Expert xác nhận: phiên bản, quyền truy cập và ràng buộc tạo lộ trình."""
import uuid
import pytest
from test_expert_medical_assistance import medical_api  # noqa: F401
from test_training_energy import api_program  # noqa: F401
from test_advisor_medical_records import upload


@pytest.fixture
def reviewed_api(medical_api):
    from app.main import app
    from app.deps import get_current_user
    from app.models import User, AuditLog
    db, user, plan, checkin, client = medical_api
    doc = upload(db, user, client)
    expert = User(email=f'reviewed-{uuid.uuid4().hex}@test.local', password_hash='test', role='EXPERT')
    db.add(expert); db.commit()
    identity = expert.id
    app.dependency_overrides[get_current_user] = lambda: expert
    try:
        yield db, user, expert, client, doc
    finally:
        db.rollback()
        app.dependency_overrides[get_current_user] = lambda: user
        db.query(AuditLog).filter(AuditLog.actor_id == identity).delete(synchronize_session=False)
        db.query(User).filter(User.id == identity).delete(synchronize_session=False); db.commit()


def profile(**changes):
    return dict(source_label='Phiếu khám gốc', record_date='2026-12-18', conditions=['gout'],
                allergy_status='CONFIRMED', allergens=['tôm'], medication_notes='Đối chiếu đơn gốc',
                clinical_metrics='Chưa có chỉ số được xác nhận', nutrition_notes='Theo chỉ định đã đối chiếu',
                exercise_notes='Theo giới hạn đã xác nhận', followup_notes='Tái khám theo hẹn', **changes)


def publish(client, doc, clinical=None):
    root = '/api/v1/expert/medical-reviews/' + doc['review_id']
    context = client.get(root + '/assessment-context').json()
    return client.put(root + '/assessment', json={
        'document_ids': [d['id'] for d in client.get(root + '/documents').json() if d['is_active']],
        'documents_verified': True, 'records_version': context['records_version'],
        'plan_version': context['current_plan']['version'], 'suitability': 'ADJUST',
        'nutrition_notes': 'Theo chỉ định đã đối chiếu', 'exercise_notes': 'Theo giới hạn đã xác nhận',
        'clinical_profile': clinical or profile(),
    })


def test_ho_so_da_duyet_di_vao_prompt_va_bo_loc_cua_moi_muc_tieu(reviewed_api, monkeypatch):
    from app.services import medical_records, guardrails, plan_generator
    db, user, expert, client, doc = reviewed_api
    response = publish(client, doc)
    assert response.status_code == 200, response.text
    assert response.json()['clinical_profile']['version'] == 1
    context = medical_records.reference_context(db, user)
    assert context['confirmed_profile']['conditions'] == ['gout']
    assert guardrails.profile_from_user(user).allergens == ('tôm',)
    prompt = plan_generator.build_prompt({'goal': 'MAINTAIN', 'medical_records': context}, 2000)
    assert 'gout' in prompt and 'Theo chỉ định đã đối chiếu' in prompt
    from types import SimpleNamespace
    from app.main import app
    from app.deps import get_current_user
    from app.services import plan_jobs
    from app.models import NutritionPlan
    calls = []
    def enqueue(*args, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(id='reviewed-profile-job', status='QUEUED')
    monkeypatch.setattr(plan_jobs, 'enqueue', enqueue)
    active = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id).first()
    app.dependency_overrides[get_current_user] = lambda: user
    generated = client.post('/api/v1/plans/generate', json={'height_cm':170,'weight_kg':70,
        'duration_months':1,'confirm_recreate':True,'expected_active_plan_id':str(active.id)})
    assert generated.status_code == 202, generated.text
    assert calls[0]['profile_data']['allergens'] == ['tôm']
    assert calls[0]['profile_data']['medical_records']['confirmed_profile']['version'] == 1
    # Ngừng tham khảo một tệp không được xóa hạn chế Expert đã xác nhận.
    from app.models import MedicalAttachment
    db.get(MedicalAttachment, uuid.UUID(doc['id'])).is_active = False; db.commit()
    assert 'tôm' in guardrails.profile_from_user(user).allergens


def test_gui_dieu_chinh_giu_ban_da_duyet_va_tao_phien_ban_moi(reviewed_api):
    from app.main import app
    from app.deps import get_current_user
    db, user, expert, client, doc = reviewed_api
    assert publish(client, doc).status_code == 200
    app.dependency_overrides[get_current_user] = lambda: user
    before = client.get('/api/v1/medical/profile').json()
    assert before['current']['version'] == 1
    body = {'request_type': 'CORRECT', 'note': 'Nhờ kiểm tra lại dị ứng', 'confirmed': True, 'document_ids': []}
    requested = client.post('/api/v1/medical/requests', json=body)
    assert requested.status_code == 201, requested.text
    state = client.get('/api/v1/medical/profile').json()
    assert state['current'] == before['current']
    assert state['pending_request']['id'] == requested.json()['review_id']
    assert client.post('/api/v1/medical/requests', json=body).status_code == 409
    app.dependency_overrides[get_current_user] = lambda: expert
    replacement = {**doc, 'review_id': requested.json()['review_id']}
    assert publish(client, replacement, {**profile(), 'allergens': ['sữa']}).status_code == 200
    app.dependency_overrides[get_current_user] = lambda: user
    after = client.get('/api/v1/medical/profile').json()
    assert after['current']['version'] == 2
    from app.services import reviewed_health
    snapshot = {'allergens':['tôm']}
    reviewed_health.merge_into_generation(db,user,snapshot)
    assert snapshot['allergens'] == ['sữa']
    assert after['history'][1]['allergens'] == ['tôm']
    assert after['pending_request'] is None
    # Không cho sửa lại bản đã công bố.
    app.dependency_overrides[get_current_user] = lambda: expert
    assert publish(client, replacement).status_code == 409


def test_yeu_cau_moi_can_dong_y_va_dung_tep_cua_minh(reviewed_api):
    from app.main import app
    from app.deps import get_current_user
    db, user, expert, client, doc = reviewed_api
    app.dependency_overrides[get_current_user] = lambda: user
    base = {'request_type': 'ADD', 'note': 'Hồ sơ mới', 'confirmed': True, 'document_ids': []}
    assert client.post('/api/v1/medical/requests', json=base).status_code == 422
    assert client.post('/api/v1/medical/requests', json={**base, 'document_ids': [str(uuid.uuid4())]}).status_code == 404
    assert client.post('/api/v1/medical/requests', json={**base, 'request_type': 'CORRECT', 'confirmed': False}).status_code == 422
    assert client.get('/api/v1/medical/profile?user_id=' + str(expert.id)).json()['current'] is None


def test_chi_expert_va_ho_so_du_thong_tin_moi_duoc_xac_nhan(reviewed_api):
    from app.main import app
    from app.deps import get_current_user
    from app.services import consent, medical_records
    db, user, expert, client, doc = reviewed_api
    assert publish(client, doc, {**profile(), 'allergy_status': 'UNKNOWN'}).status_code == 422
    expert.role = 'ADMIN'
    assert client.put('/api/v1/expert/medical-reviews/' + doc['review_id'] + '/assessment', json={}).status_code == 403
    expert.role = 'EXPERT'
    assert publish(client, doc).status_code == 200
    consent.record(db, user.id, 'MEDICAL_REVIEW', False, 'TEST'); db.commit()
    assert medical_records.reference_context(db, user).get('confirmed_profile') is None
    assert client.get('/api/v1/expert/medical-reviews/' + doc['review_id'] + '/assessment-context').status_code == 403


def test_duyet_y_te_cong_bo_ho_so_cung_giao_dich(reviewed_api, monkeypatch):
    from app.models import MedicalReview
    from app.services import medical_documents, medical_records
    db, user, expert, client, doc = reviewed_api
    user.profile.goal = 'MEDICAL'; db.commit()
    monkeypatch.setattr(medical_documents, 'enqueue_after_review', lambda *a: None)
    root = '/api/v1/expert/medical-reviews/' + doc['review_id']
    context = client.get(root + '/assessment-context').json()
    body = {'decision': 'APPROVED', 'documents_verified': True, 'document_ids': [doc['id']],
            'records_version': context['records_version'], 'clinical_profile': profile()}
    stale = client.patch(root + '/decide', json={**body, 'records_version': '0'*64})
    assert stale.status_code == 409
    assert db.get(MedicalReview, uuid.UUID(doc['review_id'])).status == 'PENDING'
    response = client.patch(root + '/decide', json=body)
    assert response.status_code == 200, response.text
    assert medical_records.reference_context(db, user)['confirmed_profile']['version'] == 1


def test_ho_so_bo_sung_khong_khoa_ban_cu_nhung_van_chan_chi_dinh_het_han(reviewed_api, monkeypatch):
    from datetime import datetime, timezone, timedelta
    from app.models import MedicalReview, MedicalNutritionDirective, NutritionPlan
    from app.services import plan_access
    db, user, expert, client, doc = reviewed_api
    assert publish(client, doc).status_code == 200
    user.profile.goal = 'MEDICAL'
    old = db.get(MedicalReview, uuid.UUID(doc['review_id']))
    active = db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id).first()
    directive = MedicalNutritionDirective(user_id=user.id,version=1,status='ACTIVE',
        plan_valid_from=active.created_at-timedelta(seconds=1),expires_at=datetime.now(timezone.utc)+timedelta(days=20))
    db.add(directive);db.flush()
    old.status='APPROVED';old.directive_id=directive.id;old.submitted_hash=plan_access.compute_submitted_hash(db,user)
    old.document_assessment = {}  # Chỉ định cũ trước khi có bảng hồ sơ có cấu trúc.
    db.commit()
    assert plan_access._evaluate_plan_access(db,user)['can_use_current_plan']
    from app.services import medical_records
    pending = medical_records.queue_upload(db,user);db.commit()
    assert pending.trigger_type == 'DOCUMENT_UPLOAD'
    assert plan_access._evaluate_plan_access(db,user)['can_use_current_plan']
    directive.expires_at=datetime.now(timezone.utc)-timedelta(days=1);db.commit()
    assert plan_access._evaluate_plan_access(db,user)['reason_code'] == 'MEDICAL_DIRECTIVE_EXPIRED'


def test_tai_tep_va_noi_dung_yeu_cau_duoc_luu_cung_nhau(reviewed_api):
    from app.main import app
    from app.deps import get_current_user
    from app.models import MedicalAttachment, MedicalReview
    from test_medical_attachments import image_bytes
    db, user, expert, client, doc = reviewed_api
    assert publish(client, doc).status_code == 200
    app.dependency_overrides[get_current_user] = lambda: user
    response = client.post('/api/v1/medical/requests/upload', data={'request_type':'ADD','note':'Phiếu khám mới','confirmed':'true'},
        files={'files':('record.png',image_bytes(),'image/png')})
    assert response.status_code == 201, response.text
    row=db.get(MedicalReview,uuid.UUID(response.json()['review_id']))
    assert row.user_submitted['note'] == 'Phiếu khám mới'
    assert db.query(MedicalAttachment).filter(MedicalAttachment.review_id == row.id).count() == 1
