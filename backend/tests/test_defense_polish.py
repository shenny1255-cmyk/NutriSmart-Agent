import uuid
from app.schemas import ProfileIn, CheckinSubmitIn
from app.services import plan_checkin
from test_training_energy import api_program  # noqa: F401
from test_expert_medical_assistance import medical_api  # noqa: F401


def test_dang_ky_chi_so_co_ban_khong_bat_buoc_muc_tieu_benh_di_ung():
    profile = ProfileIn(gender='FEMALE', birth_date='1998-05-05', height_cm=160, weight_kg=52, activity_level=2)
    assert profile.goal == 'MAINTAIN'
    assert profile.condition_ids == profile.allergen_ids == []


def test_checkin_tinh_gon_khong_tu_suy_dien_cam_nhan():
    payload = CheckinSubmitIn(actual_weight_kg=65, actual_activity_level=3, adherence_pct=85)
    assert payload.actual_waist_cm is payload.energy_level is payload.hunger_level is payload.sleep_quality is None
    assert plan_checkin.derive_safety_flags(65,65,None,None,None,'MAINTAIN') == []
    assert 'HIGH_HUNGER' in plan_checkin.derive_safety_flags(65,65,3,5,3,'MAINTAIN')


def test_nop_checkin_khong_can_bon_truong_da_bo(medical_api):
    db,user,_,checkin,client = medical_api
    today=checkin.due_date
    result=plan_checkin.submit_checkin(db,user,checkin.id,CheckinSubmitIn(actual_weight_kg=70,actual_activity_level=3,adherence_pct=80),today=today)
    assert result.status == 'COMPLETED'
    assert result.energy_level is result.hunger_level is result.sleep_quality is result.actual_waist_cm is None


def test_expert_tu_choi_tep_khong_hop_le_khong_ep_muc_tieu_thuong_vao_y_te(medical_api):
    from app.deps import get_current_user
    from app.main import app
    from app.models import User,AuditLog,MedicalReview,MedicalAttachment
    from app.services import consent,medical_records,plan_access
    db,user,_,_,client = medical_api
    consent.record(db,user.id,'MEDICAL_REVIEW',True,'TEST')
    review=medical_records.queue_upload(db,user)
    doc=MedicalAttachment(user_id=user.id,review_id=review.id,mime_type='image/png',size_bytes=4,content=b'test',extraction=[])
    expert=User(email=f'polish-{uuid.uuid4().hex}@test.local',password_hash='test',role='EXPERT')
    db.add_all([doc,expert]);db.commit();expert_id=expert.id
    try:
        app.dependency_overrides[get_current_user]=lambda:expert
        response=client.patch(f'/api/v1/expert/medical-reviews/{review.id}/decide',json={'decision':'NEED_MORE_INFO','rejection_reason':'INVALID_MEDICAL_DOCUMENT','reviewer_note':'Tài liệu tải lên không phải hồ sơ y tế hợp lệ','document_ids':[str(doc.id)]})
        assert response.status_code == 200,response.text
        assert review.reviewer_note == 'Tài liệu tải lên không phải hồ sơ y tế hợp lệ'
        assert review.user_submitted['document_rejection_reason'] == 'INVALID_MEDICAL_DOCUMENT'
        assert not plan_access.is_under_medical_control(db,user)
        assert doc.is_active is False
    finally:
        db.rollback();app.dependency_overrides[get_current_user]=lambda:user
        db.query(AuditLog).filter(AuditLog.actor_id==expert_id).delete(synchronize_session=False)
        db.query(User).filter(User.id==expert_id).delete(synchronize_session=False);db.commit()


def test_api_dang_ky_toi_gian_va_bo_sung_ho_so_sau_dang_nhap(user_test):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.security import create_pin_verified_token
    client=TestClient(app)
    email=f'polish-{uuid.uuid4().hex}@example.com';user_test.append(email)
    body={'email':email,'password':'Nutri#Smart2026','full_name':'Người Kiểm Thử','pin_token':create_pin_verified_token(email),
          'consents':{'terms':True,'health_data':True},'profile':{'gender':'FEMALE','birth_date':'1998-05-05','height_cm':160,'weight_kg':52,'activity_level':2}}
    registered=client.post('/api/v1/auth/register',json=body)
    assert registered.status_code==201,registered.text
    logged=client.post('/api/v1/auth/login',json={'email':email,'password':body['password']})
    assert logged.status_code==200,logged.text
    headers={'Authorization':'Bearer '+logged.json()['access_token']}
    updated=client.put('/api/v1/auth/me',headers=headers,json={'goal':'GAIN_WEIGHT','condition_ids':[],'allergen_ids':[1]})
    assert updated.status_code==200,updated.text
    profile=client.get('/api/v1/auth/me',headers=headers).json()['profile']
    assert profile['goal']=='GAIN_WEIGHT'
    assert profile['allergens'][0]['id']==1


def test_api_google_dang_ky_toi_gian_dang_nhap_lai_va_chan_replay(monkeypatch,user_test):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.config import settings
    from app.services import google_auth
    client=TestClient(app)
    email=f'google-polish-{uuid.uuid4().hex}@example.com';user_test.append(email)
    identity={'email':email,'sub':uuid.uuid4().hex,'name':'Người Kiểm Thử','nonce':uuid.uuid4().hex}
    monkeypatch.setattr(settings,'GOOGLE_WEB_CLIENT_ID','test.apps.googleusercontent.com')
    # Chỉ giả lập ranh giới xác minh Google; các bước API và giao dịch dùng Postgres thật.
    monkeypatch.setattr(google_auth,'verify',lambda *args:identity.copy())
    started=client.post('/api/v1/auth/google/start',json={'credential':'verified-google-token','challenge':'test','mode':'login'})
    assert started.status_code==200,started.text
    assert 'access_token' not in started.json()
    body={'registration_token':started.json()['registration_token'],'full_name':identity['name'],
          'consents':{'terms':True,'health_data':True},'profile':{'gender':'FEMALE','birth_date':'1998-05-05','height_cm':160,'weight_kg':52,'activity_level':2}}
    completed=client.post('/api/v1/auth/google/complete',json=body)
    assert completed.status_code==201,completed.text
    duplicate=client.post('/api/v1/auth/google/complete',json=body)
    assert duplicate.status_code==409
    identity['nonce']=uuid.uuid4().hex
    logged=client.post('/api/v1/auth/google/start',json={'credential':'verified-google-token','challenge':'test','mode':'login'})
    assert logged.status_code==200,logged.text
    headers={'Authorization':'Bearer '+logged.json()['access_token']}
    me=client.get('/api/v1/auth/me',headers=headers)
    assert me.status_code==200,me.text
    assert me.json()['profile']['goal']=='MAINTAIN'
    assert me.json()['profile']['conditions']==me.json()['profile']['allergens']==[]
    replay=client.post('/api/v1/auth/google/start',json={'credential':'verified-google-token','challenge':'test','mode':'login'})
    assert replay.status_code==400
    assert replay.json()['detail']=='GOOGLE_SESSION_EXPIRED'
