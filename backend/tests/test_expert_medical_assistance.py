import json
from types import SimpleNamespace
import pytest
from app.services import medical_documents, medical_findings


def test_file_ocr_cu_khong_tu_di_vao_ngu_canh_ai():
    class NoRead:
        def query(self,*args): raise AssertionError('Không được đọc chữ OCR cũ của hồ sơ')
    assert medical_findings.record_findings(NoRead(),'user') == {'conditions':[],'allergens':[]}


def test_goi_y_cho_expert_phai_co_trich_dan_tu_dung_tep(monkeypatch):
    from app.services import medical_review_ai as ai
    file=SimpleNamespace(id='doc1',mime_type='image/png',content=b'fake')
    monkeypatch.setattr(medical_documents,'extract_local',lambda *a,**k:[{'page':1,'text':'Huyết áp: 130/80 mmHg'}])
    answer={'considerations':[{'note':'Đối chiếu chỉ số huyết áp với hồ sơ','document_id':'doc1','page':1,'quote':'130/80 mmHg'},
                              {'note':'Thông tin không có trong hồ sơ','document_id':'doc1','page':1,'quote':'180/120'}],
            'questions':['Có chỉ định dinh dưỡng hiện tại không?']}
    monkeypatch.setattr(ai.ollama_client,'chat',lambda *a,**k:json.dumps(answer))
    result=ai.analyze([file],{'goal':'MEDICAL'},'vi')
    assert len(result['considerations']) == 1
    assert result['documents_read'] == ['doc1']
    assert result['requires_expert_verification'] is True


from test_training_energy import api_program  # noqa: E402,F401


@pytest.fixture
def medical_api(api_program):
    yield api_program
    from app.models import AuditLog
    db,user,*_=api_program
    db.rollback()
    db.query(AuditLog).filter(AuditLog.actor_id==user.id).delete(synchronize_session=False)
    db.commit()


def test_user_chi_gui_ban_goc_khong_tu_doc_va_khong_goi_ai(medical_api,monkeypatch):
    from app.services import consent
    from test_medical_attachments import image_bytes
    db,user,_,_,client=medical_api
    consent.record(db,user.id,'MEDICAL_REVIEW',True,'TEST'); db.commit()
    def forbid(*a,**k): raise AssertionError('Người dùng không được kích hoạt AI đọc tài liệu')
    monkeypatch.setattr(medical_documents,'read_text_layer',forbid)
    result=client.post('/api/v1/medical/documents',files={'file':('test.png',image_bytes(),'image/png')})
    assert result.status_code == 201,result.text
    doc=result.json()
    assert doc['pages'] == []
    assert client.post('/api/v1/medical/documents/'+doc['id']+'/extract').status_code == 410
    assert client.patch('/api/v1/medical/documents/'+doc['id']+'/corrections',json={}).status_code == 410
    assert client.get('/api/v1/medical/documents/'+doc['id']+'/content').content == image_bytes()


def test_chi_expert_duoc_doc_ai_va_dong_y_phai_con_hieu_luc(medical_api,monkeypatch):
    import uuid
    from app.main import app
    from app.deps import get_current_user
    from app.models import User,MedicalReview,MedicalAttachment,AuditLog,Document
    from app.services import consent,medical_review_ai
    db,user,_,_,client=medical_api
    expert=User(email=f'assist-{uuid.uuid4().hex}@test.local',password_hash='test',role='EXPERT')
    db.add(expert)
    review=MedicalReview(user_id=user.id,trigger_type='INITIAL',submitted_hash='0'*64,status='PENDING')
    db.add(review);db.flush()
    doc=MedicalAttachment(user_id=user.id,review_id=review.id,mime_type='image/png',size_bytes=4,content=b'test',extraction=[])
    db.add(doc); consent.record(db,user.id,'MEDICAL_REVIEW',True,'TEST');db.commit()
    root=f'/api/v1/expert/medical-reviews/{review.id}/ai-assistance'
    body={'document_ids':[str(doc.id)],'language':'vi'}
    expert_id=expert.id
    try:
        assert client.post(root,json=body).status_code==403
        app.dependency_overrides[get_current_user]=lambda:expert
        expert.role='ADMIN'
        assert client.post(root,json=body).status_code==403
        expert.role='EXPERT'
        calls=[]
        def analyze(*a,**k): calls.append(a); return {'considerations':[],'questions':[],'warnings':[],'documents_read':[str(doc.id)],'requires_expert_verification':True}
        monkeypatch.setattr(medical_review_ai,'analyze',analyze)
        assert client.post(root,json={'document_ids':[str(uuid.uuid4())]}).status_code==404
        assert not calls
        before_documents=db.query(Document).count()
        response=client.post(root,json=body)
        assert response.status_code==200,response.text
        assert review.status=='PENDING'
        assert user.profile.daily_calorie_target==2000
        assert db.query(Document).count()==before_documents
        assert doc.extraction==[]
        assert db.query(AuditLog).filter(AuditLog.actor_id==expert.id).count()==1
        def revoke(*a,**k):
            consent.record(db,user.id,'MEDICAL_REVIEW',False,'TEST');db.commit()
            return {'secret':'Không được trả kết quả này'}
        monkeypatch.setattr(medical_review_ai,'analyze',revoke)
        blocked=client.post(root,json=body)
        assert blocked.status_code==403
        assert 'secret' not in blocked.text
    finally:
        db.rollback()
        app.dependency_overrides[get_current_user]=lambda:user
        db.query(AuditLog).filter(AuditLog.actor_id==expert_id).delete(synchronize_session=False)
        db.query(User).filter(User.id==expert_id).delete(synchronize_session=False);db.commit()
