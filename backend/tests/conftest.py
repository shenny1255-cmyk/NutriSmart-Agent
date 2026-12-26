"""Fixture dùng chung cho test.

Nhiều test phải đăng ký tài khoản thật qua API. Không dọn thì chúng đọng lại trong
DB và hiện lên màn Quản lý người dùng của admin (đó là lý do trước đây GET
/admin/users phải tự chạy DELETE - một API đọc mà lại xóa dữ liệu).
File test nào tạo user thì xin fixture `user_test` và append email vào đó.
"""

import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.config import settings


@pytest.fixture
def legacy_medical_evidence(monkeypatch):
    """Bài kiểm tra cũ cấp bằng chứng bản gốc trước khi duyệt theo giao thức mới.

    Các test này tự gọi bước sinh nháp; worker tự động có kiểm thử riêng trong
    test_medical_document_workflow nên không chạy thêm worker trùng ở đây.
    """
    import io
    from PIL import Image
    from app.models import MedicalAttachment
    from app.services import medical_documents, plan_access
    original = plan_access.create_or_update_pending_review
    out = io.BytesIO(); Image.new('RGB', (10, 10), 'white').save(out, 'PNG')
    raw = out.getvalue()

    def create(db, user, **kwargs):
        review = original(db, user, **kwargs)
        if review is not None and not db.query(MedicalAttachment.id).filter(MedicalAttachment.review_id == review.id).first():
            db.add(MedicalAttachment(user_id=user.id, review_id=review.id, mime_type='image/png', size_bytes=len(raw), content=raw, extraction_status='UPLOADED', extraction=[]))
            db.flush()
        return review
    monkeypatch.setattr(plan_access, 'create_or_update_pending_review', create)
    monkeypatch.setattr(medical_documents, 'enqueue_after_review', lambda *args: None)


@pytest.fixture(autouse=True)
def _cho_phep_email_test(monkeypatch):
    monkeypatch.setattr(settings, "ALLOWED_EMAIL_DOMAINS", "example.com")
    # Mọi request trong test đến từ cùng IP "testclient": nới giới hạn để chạy suite nhiều lần không bị 429.
    # Test riêng về giới hạn IP tự đặt lại mức thấp.
    monkeypatch.setattr(settings, "PIN_SENDS_PER_IP_PER_HOUR", 100_000)


@pytest.fixture
def user_test():
    """Bộ gom email test - append vào đây, cuối test tự xóa (kể cả khi test fail)."""
    emails: list[str] = []
    yield emails

    ds = [e for e in emails if e]
    if not ds:
        return

    db = SessionLocal()
    try:
        # audit_logs.actor_id không có ON DELETE nên phải dọn nhật ký kiểm toán trước;
        # các bảng còn lại (health_profiles, chat_sessions, meal_logs...) đều CASCADE.
        db.execute(text("""
            DELETE FROM audit_logs
             WHERE actor_id IN (SELECT id FROM users WHERE email = ANY(CAST(:e AS text[])))
        """), {"e": ds})
        db.execute(text("DELETE FROM users WHERE email = ANY(CAST(:e AS text[]))"), {"e": ds})
        db.commit()
    finally:
        db.close()


@pytest.fixture
def bo_qua_chan_nhat_ky():
    """Cho test ghi nhật ký mà không dựng lộ trình; việc chặn được kiểm ở test_diary_access."""
    from app.deps import get_current_user
    from app.main import app
    from app.services.diary_access import require_diary_plan

    app.dependency_overrides[require_diary_plan] = get_current_user
    yield
    app.dependency_overrides.pop(require_diary_plan, None)


@pytest.fixture(autouse=True)
def _khong_sinh_nhan_xet_nen(request, monkeypatch):
    """Gửi check-in trong test không được gọi AI thật; chỉ test của chính tính năng mới chạy."""
    if request.module.__name__.endswith("test_checkin_feedback_now"):
        return
    from app.services import plan_checkin

    monkeypatch.setattr(plan_checkin, "process_feedback_now", lambda *a, **k: None)
