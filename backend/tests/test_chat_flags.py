"""Kiểm thử luồng Human-in-the-Loop (HITL) gắn cờ kiểm duyệt câu trả lời AI Chat."""
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app, _ensure_auth_schema
from app.models import User, ChatSession, ChatMessage, Document, UserProfile
from app.security import hash_password, create_access_token


def _db_up() -> bool:
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")


@pytest.fixture()
def ctx():
    _ensure_auth_schema()
    db = SessionLocal()
    u1 = u2 = exp = None
    try:
        tag = uuid.uuid4().hex[:8]
        u1 = User(
            email=f"flag_u1_{tag}@nutrismart.test",
            password_hash=hash_password("Pass1234!"),
            role="USER",
            full_name="Nguyễn Văn Bí Mật",
        )
        u2 = User(
            email=f"flag_u2_{tag}@nutrismart.test",
            password_hash=hash_password("Pass1234!"),
            role="USER",
        )
        exp = User(
            email=f"flag_exp_{tag}@nutrismart.test",
            password_hash=hash_password("Pass1234!"),
            role="EXPERT",
        )
        db.add_all([u1, u2, exp])
        db.flush()

        prof = db.query(UserProfile).filter(UserProfile.user_id == u1.id).one()
        prof.goal = "LOSE_WEIGHT"
        prof.custom_conditions = ["Tiểu đường type 2"]
        prof.custom_allergens = [{"name": "Đậu phộng"}]

        sess = ChatSession(user_id=u1.id, title="Trợ lý AI")
        db.add(sess)
        db.flush()

        q_msg = ChatMessage(session_id=sess.id, role="user", content="Tôi bị tiểu đường có ăn bơ đậu phộng được không?")
        a_msg = ChatMessage(session_id=sess.id, role="assistant", content="Bạn có thể ăn thoải mái bơ đậu phộng mỗi ngày.")
        db.add_all([q_msg, a_msg])
        db.commit()

        yield {
            "db": db,
            "u1": u1,
            "u2": u2,
            "exp": exp,
            "tok1": create_access_token(str(u1.id)),
            "tok2": create_access_token(str(u2.id)),
            "tok_exp": create_access_token(str(exp.id)),
            "q_msg": q_msg,
            "a_msg": a_msg,
        }
    finally:
        db.rollback()
        if exp is not None and exp.id is not None:
            db.execute(text("DELETE FROM audit_logs WHERE actor_id = :eid"), {"eid": str(exp.id)})
            db.execute(text("DELETE FROM documents WHERE uploaded_by = :eid"), {"eid": str(exp.id)})
        for u in (u1, u2, exp):
            if u is not None and u.id is not None:
                db.execute(text("DELETE FROM users WHERE id = :i"), {"i": str(u.id)})
        db.commit()
        db.close()


def test_user_flag_chinh_tin_nhan_chan_trung_va_chan_user_khac(ctx):
    client = TestClient(app)
    h1 = {"Authorization": f"Bearer {ctx['tok1']}"}
    h2 = {"Authorization": f"Bearer {ctx['tok2']}"}
    mid = ctx["a_msg"].id
    qid = ctx["q_msg"].id

    # User khác không thể gắn cờ trộm tin nhắn của u1
    r_other = client.post(
        f"/api/v1/chat/messages/{mid}/flag",
        headers=h2,
        json={"reason": "INACCURATE"},
    )
    assert r_other.status_code == 404

    # Không thể gắn cờ tin nhắn do user gửi
    r_user_msg = client.post(
        f"/api/v1/chat/messages/{qid}/flag",
        headers=h1,
        json={"reason": "INACCURATE"},
    )
    assert r_user_msg.status_code == 400

    # User thường không gọi được API của chuyên gia
    assert client.get("/api/v1/expert/chat-flags", headers=h1).status_code == 403

    # Gắn cờ hợp lệ
    r_ok = client.post(
        f"/api/v1/chat/messages/{mid}/flag",
        headers=h1,
        json={"reason": "UNSAFE_CONDITION", "user_note": "Tôi dị ứng đậu phộng"},
    )
    assert r_ok.status_code == 201, r_ok.text
    body = r_ok.json()
    assert body["status"] == "PENDING"
    assert body["reason"] == "UNSAFE_CONDITION"

    # Chặn gắn cờ trùng khi đang PENDING
    r_dup = client.post(
        f"/api/v1/chat/messages/{mid}/flag",
        headers=h1,
        json={"reason": "OTHER"},
    )
    assert r_dup.status_code == 409


def test_expert_resolve_tao_document_approved_va_hien_trong_chat(ctx, monkeypatch):
    from app.routers import expert as expert_router

    client = TestClient(app)
    h1 = {"Authorization": f"Bearer {ctx['tok1']}"}
    he = {"Authorization": f"Bearer {ctx['tok_exp']}"}
    mid = ctx["a_msg"].id

    r_flag = client.post(
        f"/api/v1/chat/messages/{mid}/flag",
        headers=h1,
        json={"reason": "UNSAFE_CONDITION", "user_note": "Dị ứng đậu phộng"},
    )
    assert r_flag.status_code == 201
    flag_id = r_flag.json()["id"]

    # Chuyên gia xem danh sách PENDING: kiểm tra ẩn danh hoàn toàn PII
    r_list = client.get("/api/v1/expert/chat-flags?status=PENDING", headers=he)
    assert r_list.status_code == 200, r_list.text
    items = [x for x in r_list.json() if x["id"] == flag_id]
    assert len(items) == 1
    item = items[0]
    assert "Tiểu đường" in item["user_question"] or "bơ đậu phộng" in item["user_question"]
    assert "Tiểu đường type 2" in item["user_health_summary"]["conditions"]
    assert "Đậu phộng" in item["user_health_summary"]["allergies"]
    serialized = str(item)
    assert "Nguyễn Văn Bí Mật" not in serialized
    assert ctx["u1"].email not in serialized

    # Giả lập Ollama offline khi index RAG -> API vẫn phải trả 200 OK và lưu DB bình thường
    def _ollama_offline(_doc_id):
        raise RuntimeError("Ollama offline")

    monkeypatch.setattr(expert_router, "run_indexing_pipeline", _ollama_offline)

    chuan_y_khoa = "Bạn tuyệt đối tránh bơ đậu phộng vì có dị ứng đậu phộng; nên thay bằng bơ hạt hướng dương hoặc dầu ô liu."
    r_res = client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers=he,
        json={"action": "RESOLVE", "expert_reply": chuan_y_khoa, "add_to_rag": True},
    )
    assert r_res.status_code == 200, r_res.text
    res_body = r_res.json()
    assert res_body["status"] == "RESOLVED"
    assert res_body["expert_reply"] == chuan_y_khoa
    assert res_body["document_id"] is not None

    # Kiểm tra Document APPROVED được tạo cho RAG
    db = ctx["db"]
    doc = db.query(Document).filter(Document.id == uuid.UUID(res_body["document_id"])).first()
    assert doc is not None
    assert doc.status == "APPROVED"
    assert doc.source_name == "Chuyên gia dinh dưỡng NutriSmart (Đính chính hội thoại)"
    assert chuan_y_khoa in (doc.raw_text or "")

    # Lịch sử chat của user hiển thị đính chính của chuyên gia
    r_hist = client.get("/api/v1/chat/messages", headers=h1)
    assert r_hist.status_code == 200
    matched = [m for m in r_hist.json() if m["id"] == mid]
    assert len(matched) == 1
    assert matched[0]["flag"]["status"] == "RESOLVED"
    assert matched[0]["flag"]["expert_reply"] == chuan_y_khoa


def test_expert_dismiss_flag_khong_tao_document(ctx):
    client = TestClient(app)
    h1 = {"Authorization": f"Bearer {ctx['tok1']}"}
    he = {"Authorization": f"Bearer {ctx['tok_exp']}"}
    mid = ctx["a_msg"].id

    r_flag = client.post(
        f"/api/v1/chat/messages/{mid}/flag",
        headers=h1,
        json={"reason": "OTHER"},
    )
    flag_id = r_flag.json()["id"]

    # Chặn user thường dismiss
    assert client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers=h1,
        json={"action": "DISMISS"},
    ).status_code == 403

    r_dis = client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers=he,
        json={"action": "DISMISS", "expert_note": "AI đã trả lời đúng"},
    )
    assert r_dis.status_code == 200, r_dis.text
    body = r_dis.json()
    assert body["status"] == "DISMISSED"
    assert body["document_id"] is None
