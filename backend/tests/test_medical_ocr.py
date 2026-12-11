import json
import pytest
from app.services import medical_ocr as ocr


def test_sua_chu_giu_ban_goc_va_khong_tu_ap_dung(monkeypatch):
    raw = 'Chan doan: Tang huyet ap\nGlucose: 5.6 mmol/L'
    answer = {'language':'vi','corrections':[{'before':'Chan doan','after':'Chẩn đoán','reason':'Dấu tiếng Việt'}, {'before':'5.6','after':'6.5','reason':'đoán số'}]}
    monkeypatch.setattr(ocr.ollama_client, 'chat', lambda *a, **k: json.dumps(answer))
    page = ocr.review_page({'page':1,'text':raw}, 'vi')
    assert page['text'] == page['raw_text'] == raw
    assert len(page['corrections']) == 1
    changed = ocr.apply_corrections([page], ['1:0'])
    assert changed[0]['text'].startswith('Chẩn đoán:')
    assert changed[0]['raw_text'] == raw
    assert '5.6 mmol/L' in changed[0]['text']


@pytest.mark.parametrize('before,after', [('không','có'), ('negative','positive'),('not detected','detected'), ('Metformin 500 mg','Metformin 850 mg')])
def test_khong_de_xuat_doi_phu_dinh_va_lieu_thuoc(monkeypatch,before,after):
    monkeypatch.setattr(ocr.ollama_client,'chat',lambda *a,**k:json.dumps({'language':'en','corrections':[{'before':before,'after':after}]}))
    assert not ocr.review_page({'page':1,'text':before},'auto')['corrections']


def test_ai_hong_van_giu_duoc_chu_ocr(monkeypatch):
    def fail(*a,**k): raise RuntimeError('private internal error')
    monkeypatch.setattr(ocr.ollama_client,'chat',fail)
    page = ocr.review_page({'page':1,'text':'Patient diagnosis'},'en')
    assert page['text'] == 'Patient diagnosis'
    assert page['correction_status'] == 'UNAVAILABLE'
    assert 'private' not in str(page)


def test_sua_dau_ca_dong_giu_nguyen_dau_cau_va_nhan_dien_tai_lieu_da_ngu(monkeypatch):
    from app.services.medical_documents import looks_medical
    before,after='HO SO Y TE - GIA LAP','HỒ SƠ Y TẾ - GIẢ LẬP'
    monkeypatch.setattr(ocr.ollama_client,'chat',lambda *a,**k:json.dumps({'language':'vi','corrections':[{'before':before,'after':after}]}))
    assert ocr.review_page({'page':1,'text':before},'vi')['corrections'][0]['after'] == after
    assert looks_medical('诊断：高血压')
    assert looks_medical('診断：高血圧')
    assert looks_medical('진단 고혈압')
    assert looks_medical('Ordonnance du medecin')


def test_khong_ap_dung_id_la_va_khong_ap_dung_hai_lan():
    page={'page':1,'text':'diagnosls','raw_text':'diagnosls','corrections':[{'id':'1:0','before':'diagnosls','after':'diagnosis','start':0,'end':9}]}
    first=ocr.apply_corrections([page],['1:0'])
    assert ocr.apply_corrections(first,['1:0']) == first
    with pytest.raises(ValueError): ocr.apply_corrections([page],['2:99'])


def test_model_doc_anh_rieng_khong_dung_chat_1b(monkeypatch):
    from app.services import medical_documents as docs
    from test_medical_attachments import image_bytes
    seen={}
    def chat(*a,**kw): seen.update(kw); return 'Patient diagnosis'
    monkeypatch.setattr(docs.ollama_client,'chat',chat)
    docs.extract_local('image/png',image_bytes())
    assert seen['model'] == ocr.settings.OLLAMA_OCR_MODEL
    assert seen['options']['num_ctx'] >= 8192


from test_training_energy import api_program  # noqa: E402,F401


@pytest.fixture
def medical_api(api_program):
    yield api_program
    from app.models import AuditLog
    db,user,*_ = api_program
    db.rollback()
    db.query(AuditLog).filter(AuditLog.actor_id == user.id).delete(synchronize_session=False)
    db.commit()


def test_api_ocr_sua_chu_version_va_khoa_sau_gui_duyet(medical_api,monkeypatch):
    from app.services import consent, medical_documents
    from app.models import MedicalAttachment
    from test_medical_attachments import image_bytes
    db,user,_,checkin,client=medical_api
    consent.record(db,user.id,'MEDICAL_REVIEW',True,'TEST'); db.commit()
    monkeypatch.setattr(medical_documents,'extract_local',lambda *a:[{'page':1,'text':'Chan doan: Tang huyet ap'}])
    monkeypatch.setattr(ocr.ollama_client,'chat',lambda *a,**k:json.dumps({'language':'vi','corrections':[{'before':'Chan doan','after':'Chẩn đoán'}]}))
    upload=client.post('/api/v1/medical/documents',files={'file':('scan.png',image_bytes(),'image/png')})
    assert upload.status_code == 201,upload.text
    root='/api/v1/medical/documents/'+upload.json()['id']
    assert client.post(root+'/extract',json={'language':'bogus'}).status_code == 422
    scan=client.post(root+'/extract',json={'language':'vi'})
    assert scan.status_code == 200,scan.text
    value=scan.json()
    assert value['pages'][0]['raw_text'] == value['pages'][0]['text']
    body={'correction_ids':['1:0'],'extraction_version':value['extraction_version'],'confirmed':True}
    assert client.patch(root+'/corrections',json={**body,'confirmed':False}).status_code == 422
    changed=client.patch(root+'/corrections',json=body)
    assert changed.status_code == 200,changed.text
    assert changed.json()['pages'][0]['text'].startswith('Chẩn đoán:')
    assert client.patch(root+'/corrections',json=body).status_code == 409
    # AI mất kết nối không làm mất chữ đã được đối chiếu.
    def fail(*a,**k): raise RuntimeError('internal private error')
    monkeypatch.setattr(medical_documents,'extract_local',fail)
    retry=client.post(root+'/extract').json()
    assert retry['pages'][0]['text'].startswith('Chẩn đoán:')
    assert retry['extraction_error']['code'] == 'OCR_UNAVAILABLE'
    assert 'private' not in str(retry)
    row=db.get(MedicalAttachment,__import__('uuid').UUID(value['id']))
    from app.models import MedicalReview
    review=MedicalReview(user_id=user.id,user_submitted={},status='PENDING',trigger_type='REGISTRATION',submitted_hash='0'*64)
    db.add(review); db.flush(); row.review_id=review.id; db.commit()
    assert client.post(root+'/extract').status_code == 409
    assert client.patch(root+'/corrections',json={**body,'extraction_version':retry['extraction_version']}).status_code == 409
