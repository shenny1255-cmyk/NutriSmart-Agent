import io
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from PIL import Image
from app.services import medical_documents as m


def image_bytes():
    out = io.BytesIO()
    img = Image.new('RGB', (400, 500), 'white')
    img.paste('black', (40, 40, 360, 120))  # phải có nội dung: ảnh trống bị từ chối
    img.save(out, 'PNG')
    return out.getvalue()


def test_accepts_real_image_and_rejects_spoofed_file():
    assert m.validate_file('scan.png', image_bytes()) == 'image/png'
    for name, data in [('fake.png', b'<script>bad</script>'), ('file.exe', image_bytes())]:
        with pytest.raises(HTTPException):
            m.validate_file(name, data)


def test_limits_size_and_encrypted_or_invalid_pdf():
    for data in [b'%PDF-garbage', b'x' * (m.MAX_BYTES + 1)]:
        with pytest.raises(HTTPException):
            m.validate_file('scan.pdf', data)


def test_normalizes_ai_text_without_inventing_directives(monkeypatch):
    monkeypatch.setattr(m.ollama_client, 'chat', lambda *a, **k: 'Dòng chỉ định trên giấy')
    pages = m.extract_local('image/png', image_bytes())
    assert pages == [{'page': 1, 'text': 'Dòng chỉ định trên giấy'}]


def test_no_ai_failure_becomes_an_approved_result(monkeypatch):
    def fail(*a, **k):
        raise RuntimeError('offline')
    monkeypatch.setattr(m.ollama_client, 'chat', fail)
    with pytest.raises(RuntimeError):
        m.extract_local('image/png', image_bytes())


def test_grade_one_requires_original_documents_and_confirmation():
    owner = SimpleNamespace(profile=SimpleNamespace(goal='MEDICAL'))
    with pytest.raises(HTTPException):
        m.require_verified_documents(owner, [], True)
    with pytest.raises(HTTPException):
        m.require_verified_documents(owner, [object()], False)
    m.require_verified_documents(owner, [object()], True)


def test_draft_uses_exact_directive_version():
    d = SimpleNamespace(id='directive-v2')
    assert m.matches_directive({'medical_directive_id': 'directive-v2'}, d)
    assert not m.matches_directive({'medical_directive_id': 'directive-v1'}, d)
    assert not m.matches_directive({}, d)


def test_scanned_pdf_is_rendered_locally_with_page_source(monkeypatch):
    from pypdf import PdfWriter
    writer = PdfWriter(); writer.add_blank_page(width=600, height=800)
    out = io.BytesIO(); writer.write(out)
    data = out.getvalue()
    assert m.validate_file('scan.pdf', data) == 'application/pdf'
    def ocr(image):
        with Image.open(io.BytesIO(image)) as page:
            assert max(page.size) <= 1800
        return 'Nội dung từ bản quét'
    monkeypatch.setattr(m, '_read_image', ocr)
    assert m.extract_local('application/pdf', data) == [{'page':1,'text':'Nội dung từ bản quét'}]


def test_password_protected_pdf_is_rejected():
    from pypdf import PdfWriter
    writer = PdfWriter(); writer.add_blank_page(width=600, height=800); writer.encrypt('private')
    out = io.BytesIO(); writer.write(out)
    with pytest.raises(HTTPException):
        m.validate_file('locked.pdf', out.getvalue())
