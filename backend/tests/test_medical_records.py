"""Nhiều tệp, quét đầu vào, Expert thấy đủ tệp và đọc bệnh nền/dị ứng từ hồ sơ."""
import io
import os
import uuid
from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app
from app.models import MedicalAttachment, MedicalReview, User, UserProfile
from app.security import create_access_token, hash_password
from app.services import consent, guardrails, llm, medical_documents, medical_findings, plan_access
from app.services.body_metrics import upsert_body_metric
from app.services.nutrition_context import gather_context

client = TestClient(app)
needs_db = pytest.mark.skipif(os.getenv('MEDICAL_TEST_ISOLATED') != '1', reason='Cần DB kiểm thử riêng')


def photo(fmt='PNG', size=(600, 800), blank=False):
    img = Image.new('RGB', size, 'white')
    if not blank:
        draw = ImageDraw.Draw(img)
        for y in range(40, size[1] - 40, 40):
            draw.rectangle([40, y, size[0] - 40, y + 12], fill='black')
    out = io.BytesIO()
    img.save(out, fmt)
    return out.getvalue()


def text_pdf(line):
    """PDF 1 trang có lớp chữ (không dấu để dùng font chuẩn), không cần thư viện ngoài."""
    stream = f'BT /F1 12 Tf 60 700 Td ({line}) Tj ET'.encode('ascii')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
        b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out = b'%PDF-1.4\n'
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)
    out += b''.join(b'%010d 00000 n \n' % o for o in offsets)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n' % (len(objects) + 1, xref)
    return out + b'%%EOF'


# ---------- Quét đầu vào ----------

def test_webp_is_accepted():
    assert medical_documents.validate_file('scan.webp', photo('WEBP')) == 'image/webp'


@pytest.mark.parametrize('data', [photo(size=(120, 90)), photo(blank=True)])
def test_unreadable_images_are_rejected(data):
    with pytest.raises(HTTPException) as err:
        medical_documents.validate_file('scan.png', data)
    assert err.value.status_code == 422


def test_text_pdf_without_medical_content_is_rejected():
    with pytest.raises(HTTPException) as err:
        medical_documents.validate_file('a.pdf', text_pdf('Bang gia dien thoai va khuyen mai cuoi nam cua cua hang'))
    assert 'hồ sơ y tế' in err.value.detail


def test_medical_text_check():
    assert medical_documents.looks_medical('Phiếu kết quả xét nghiệm. Chẩn đoán: gout')
    assert not medical_documents.looks_medical('Hóa đơn tiền điện tháng 11 của hộ gia đình, vui lòng thanh toán')


# ---------- Trích bệnh nền / dị ứng ----------

def test_findings_from_record_text():
    found = medical_findings.findings_from_text(
        'Chẩn đoán: Tăng huyết áp, đái tháo đường típ 2.\nTiền sử dị ứng: tôm, đậu phộng.'
    )
    assert set(found['conditions']) == {'tăng huyết áp', 'đái tháo đường'}
    assert set(found['allergens']) == {'tôm', 'đậu phộng'}


@pytest.mark.parametrize('line', [
    'Không có tăng huyết áp. Chưa ghi nhận đái tháo đường.',
    'Dị ứng: không.',
    'Tiền sử gia đình: bố bị gout.',
    'Xét nghiệm Cholesterol toàn phần: 4.5 mmol/L',
    'Không dị ứng hải sản',
])
def test_negated_or_normal_text_gives_no_findings(line):
    assert medical_findings.findings_from_text(line) == {'conditions': [], 'allergens': []}


# ---------- Luồng API ----------

@pytest.fixture
def make_user():
    made = []

    def _make(role='USER', goal='MEDICAL'):
        with SessionLocal() as db:
            user = User(email=f'records_{uuid.uuid4().hex}@example.com', password_hash=hash_password('Testing123!'), role=role)
            user.profile = UserProfile(full_name='Tài khoản kiểm thử', gender='FEMALE', birth_date=date(1994, 1, 1),
                                       activity_level=2, goal=goal, daily_calorie_target=1800, ai_local_only=True)
            db.add(user)
            db.flush()
            upsert_body_metric(db, user.id, height_cm=160, weight_kg=60)
            consent.record(db, user.id, 'MEDICAL_REVIEW', True, 'TEST')
            consent.record(db, user.id, 'HEALTH_DATA', True, 'TEST')
            db.commit()
            made.append(user.id)
            return user.id, {'Authorization': f'Bearer {create_access_token(str(user.id), user.token_version)}'}

    yield _make
    with SessionLocal() as db:
        db.execute(text('DELETE FROM audit_logs WHERE actor_id = ANY(CAST(:ids AS uuid[]))'), {'ids': [str(i) for i in made]})
        db.query(User).filter(User.id.in_(made)).delete(synchronize_session=False)
        db.commit()


def upload_many(headers, files):
    return client.post('/api/v1/medical/documents/batch', headers=headers,
                       files=[('files', (name, data, 'application/octet-stream')) for name, data in files])


def pending_review(user_id):
    """Hồ sơ chờ duyệt được tạo tự động (như khi user lưu mục tiêu MEDICAL)."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        row = plan_access.create_or_update_pending_review(db, user, trigger_type='INITIAL', allow_replace_pending=True)
        db.commit()
        return str(row.id)


@needs_db
def test_batch_upload_keeps_good_files_and_explains_bad_ones(make_user):
    _, headers = make_user()
    res = upload_many(headers, [('a.png', photo()), ('b.webp', photo('WEBP')), ('c.exe', b'MZ'), ('d.png', photo(blank=True))])
    assert res.status_code == 201, res.text
    assert [d['mime_type'] for d in res.json()['accepted']] == ['image/png', 'image/webp']
    assert [r['filename'] for r in res.json()['rejected']] == ['c.exe', 'd.png']
    assert all(r['reason'] for r in res.json()['rejected'])


@needs_db
def test_batch_with_no_valid_file_is_rejected(make_user):
    _, headers = make_user()
    res = upload_many(headers, [('c.exe', b'MZ')])
    assert res.status_code == 422
    assert 'c.exe' in res.json()['detail']


@needs_db
def test_expert_sees_uploaded_files_of_automatic_pending_review(make_user):
    """Lỗi cũ: hồ sơ chờ duyệt tạo tự động, tệp còn là nháp nên Expert không thấy gì."""
    owner_id, owner = make_user()
    _, expert = make_user(role='EXPERT', goal='MAINTAIN')
    docs = upload_many(owner, [('a.png', photo()), ('b.png', photo())]).json()['accepted']
    review = pending_review(owner_id)

    listed = client.get('/api/v1/expert/medical-reviews', headers=expert).json()
    assert next(r for r in listed if r['id'] == review)['document_count'] == 2
    seen = client.get(f'/api/v1/expert/medical-reviews/{review}/documents', headers=expert)
    assert {d['id'] for d in seen.json()} == {d['id'] for d in docs}
    assert client.get(f"/api/v1/medical/documents/{docs[0]['id']}/content", headers=expert).status_code == 200

    decide = f'/api/v1/expert/medical-reviews/{review}/decide'
    stale = {'decision': 'APPROVED', 'documents_verified': True, 'document_ids': [docs[0]['id']]}
    assert client.patch(decide, headers=expert, json=stale).status_code == 409
    rejected = {'decision': 'NEED_MORE_INFO', 'reviewer_note': 'Cần ảnh rõ hơn'}
    assert client.patch(decide, headers=expert, json=rejected).status_code == 200
    # Bản gốc giữ liên kết lịch sử, vẫn được tham khảo trong hồ sơ duyệt mới.
    with SessionLocal() as db:
        rows = db.query(MedicalAttachment.review_id).filter(MedicalAttachment.user_id == owner_id).all()
        assert {str(r[0]) for r in rows} == {docs[0]['review_id']}


@needs_db
def test_new_review_still_shows_earlier_files(make_user):
    owner_id, owner = make_user()
    _, expert = make_user(role='EXPERT', goal='MAINTAIN')
    upload_many(owner, [('a.png', photo())])
    first = pending_review(owner_id)
    doc_ids = [d['id'] for d in client.get('/api/v1/medical/documents', headers=owner).json()]
    assert client.post('/api/v1/medical/submit', headers=owner, json={'document_ids': doc_ids, 'confirmed': True}).status_code == 200
    second = pending_review(owner_id)  # thay thế bản chờ cũ (đổi hồ sơ, check-in...)
    assert second != first
    seen = client.get(f'/api/v1/expert/medical-reviews/{second}/documents', headers=expert).json()
    assert [d['id'] for d in seen] == doc_ids
    approve = {'decision': 'APPROVED', 'documents_verified': True, 'document_ids': doc_ids}
    assert client.patch(f'/api/v1/expert/medical-reviews/{second}/decide', headers=expert, json=approve).status_code == 200


@needs_db
def test_normal_goal_file_khong_tu_dua_ocr_vao_ngu_canh(make_user, monkeypatch):
    owner_id, owner = make_user(goal='LOSE_WEIGHT')
    monkeypatch.setattr(plan_access.settings, 'MEDICAL_REVIEW_MODE', 'off')
    monkeypatch.setattr(medical_documents, 'extract_local',
                        lambda *a: [{'page': 1, 'text': 'Chẩn đoán: gout. Dị ứng: tôm'}])
    res = upload_many(owner, [('a.png', photo())])
    assert res.status_code == 201, res.text
    doc = res.json()['accepted'][0]['id']
    assert client.post(f'/api/v1/medical/documents/{doc}/extract', headers=owner).status_code == 410
    # Chữ OCR lịch sử cũng không tự trở thành dữ kiện y tế đã xác nhận.
    with SessionLocal() as db:
        row=db.get(MedicalAttachment,uuid.UUID(doc)); row.extraction=[{'page':1,'text':'Chẩn đoán: gout. Dị ứng: tôm'}];db.commit()

    assert client.get('/api/v1/medical/findings', headers=owner).json() == {
        'conditions': [], 'allergens': [], 'unread_count': 0, 'review_mode':'EXPERT_DIRECT',
    }
    with SessionLocal() as db:
        user = db.get(User, owner_id)
        assert plan_access.get_plan_access(db, user)['can_generate']
        assert db.query(MedicalReview).filter(MedicalReview.user_id == owner_id).count() == 1
        guard = guardrails.profile_from_user(user)
        assert 'gout' not in guard.conditions and 'tôm' not in guard.allergens
        profile = gather_context(db, user)['profile']
        assert 'gout' not in profile['conditions'] and 'tôm' not in profile['allergens']
        assert llm._requires_local_for_medical(user, db=db)
        consent.record(db, owner_id, 'CLOUD_AI_MEDICAL', True, 'TEST')
        db.commit()
        assert not llm._requires_local_for_medical(user, db=db)


@needs_db
def test_text_pdf_duoc_luu_nguyen_ban_cho_expert(make_user):
    _, owner = make_user(goal='MAINTAIN')
    res = upload_many(owner, [('a.pdf', text_pdf('Phieu xet nghiem - chan doan benh nhan: gout man tinh'))])
    assert res.status_code == 201, res.text
    assert res.json()['accepted'][0]['extraction_status'] == 'EXPERT_REVIEW'
    assert res.json()['accepted'][0]['pages'] == []


@needs_db
@pytest.mark.parametrize('source', ['MEDICAL_UPLOAD', 'MEDICAL_SUBMIT'])
def test_medical_page_can_save_review_consent(make_user, source):
    # Trang Hồ sơ y tế ghi đồng ý trước khi tải lên / gửi duyệt
    _, headers = make_user()
    res = client.put('/api/v1/auth/consents', headers=headers,
                     json={'consent_type': 'MEDICAL_REVIEW', 'granted': True, 'source': source})
    assert res.status_code == 200, res.text
