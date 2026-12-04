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

        q_msg = ChatMessage(
            session_id=sess.id,
            role="user",
            content="Tôi là Nguyễn Văn Bí Mật, email bi.mat@example.com, SĐT 0901234567. Tôi bị tiểu đường có ăn bơ đậu phộng được không?",
        )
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
        json={"reason": "UNSAFE_CONDITION", "user_note": "Gọi tôi số 0901234567 hoặc email rieng@example.com"},
    )
    assert r_flag.status_code == 201
    flag_id = r_flag.json()["id"]

    # Chuyên gia xem danh sách PENDING: kiểm tra ẩn danh hoàn toàn PII kể cả trong nội dung chat & note
    r_list = client.get("/api/v1/expert/chat-flags?status=PENDING", headers=he)
    assert r_list.status_code == 200, r_list.text
    items = [x for x in r_list.json() if x["id"] == flag_id]
    assert len(items) == 1
    item = items[0]
    assert "tiểu đường" in item["user_question"] or "bơ đậu phộng" in item["user_question"]
    assert "Tiểu đường type 2" in item["user_health_summary"]["conditions"]
    assert "Đậu phộng" in item["user_health_summary"]["allergies"]
    serialized = str(item)
    assert "Nguyễn Văn Bí Mật" not in serialized
    assert "0901234567" not in serialized
    assert "bi.mat@example.com" not in serialized
    assert "rieng@example.com" not in serialized
    assert ctx["u1"].email not in serialized

    # Ghi nhận số lần gọi indexer (resolve_chat_flag KHÔNG được tự gọi indexer trước khi duyệt tài liệu)
    index_calls: list[str] = []
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda doc_id: index_calls.append(str(doc_id)))

    chuan_y_khoa = "Bạn tuyệt đối tránh bơ đậu phộng vì có dị ứng đậu phộng; nên thay bằng bơ hạt hướng dương hoặc dầu ô liu."

    # Bật add_to_rag=True mà thiếu rag_question -> 400
    r_missing_rag_q = client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers=he,
        json={"action": "RESOLVE", "expert_reply": chuan_y_khoa, "add_to_rag": True},
    )
    assert r_missing_rag_q.status_code == 400

    rag_q = "Người bị tiểu đường và dị ứng đậu phộng có nên ăn bơ đậu phộng không?"
    r_res = client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers=he,
        json={
            "action": "RESOLVE",
            "expert_reply": chuan_y_khoa,
            "add_to_rag": True,
            "rag_question": rag_q,
        },
    )
    assert r_res.status_code == 200, r_res.text
    res_body = r_res.json()
    assert res_body["status"] == "RESOLVED"
    assert res_body["expert_reply"] == chuan_y_khoa
    assert res_body["document_id"] is not None
    assert res_body["document_status"] == "PENDING"
    assert res_body["rag_indexed"] is False
    assert index_calls == []

    # Chống xử lý lại flag đã RESOLVED -> 409 Conflict
    r_re_resolve = client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers=he,
        json={"action": "DISMISS"},
    )
    assert r_re_resolve.status_code == 409

    # Kiểm tra Document PENDING (chờ duyệt thủ công, chưa tự APPROVED) dùng rag_question (không lưu câu hỏi thô có PII)
    db = ctx["db"]
    doc = db.query(Document).filter(Document.id == uuid.UUID(res_body["document_id"])).first()
    assert doc is not None
    assert doc.status == "PENDING"
    assert doc.approved_by is None
    assert doc.source_name == "Đính chính chuyên môn HealthyRoute"
    assert rag_q in (doc.raw_text or "")
    assert chuan_y_khoa in (doc.raw_text or "")
    assert "Nguyễn Văn Bí Mật" not in (doc.raw_text or "")

    # Sau khi con người duyệt ở hàng đợi Duyệt tài liệu -> mới APPROVED và đưa vào index RAG
    r_doc_approve = client.patch(
        f"/api/v1/expert/documents/{doc.id}/review",
        headers=he,
        json={"status": "APPROVED"},
    )
    assert r_doc_approve.status_code == 200, r_doc_approve.text
    assert r_doc_approve.json()["status"] == "APPROVED"
    assert index_calls == [str(doc.id)]

    # Bản đính chính RAG KHÔNG xuất hiện trên Kho bài viết công khai (/articles và /articles/{id})
    r_pub_list = client.get("/api/v1/articles?q=đậu phộng", headers=h1)
    assert r_pub_list.status_code == 200
    assert all(a["id"] != str(doc.id) for a in r_pub_list.json()["items"])
    assert client.get(f"/api/v1/articles/{doc.id}", headers=h1).status_code == 404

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


def test_stream_tra_message_id_cho_ca_hai_nhanh(ctx, monkeypatch):
    """SSE /chat/stream trả về message_id trong sự kiện done cho cả nhánh từ chối lẫn nhánh LLM."""
    import json
    from app.routers import chat as chat_router
    from app.services import retrieval

    client = TestClient(app)
    h1 = {"Authorization": f"Bearer {ctx['tok1']}"}

    monkeypatch.setattr(retrieval, "search_chunks", lambda db, q, k=3: [])
    monkeypatch.setattr(chat_router, "_chat_stream", lambda msgs, user: iter(["Nên ", "uống đủ nước."]))

    # 1. Nhánh từ chối ngoài phạm vi
    r_refusal = client.post(
        "/api/v1/chat/stream",
        headers=h1,
        json={"message": "Viết code Python Flask giúp tôi"},
    )
    assert r_refusal.status_code == 200
    events_refusal = [
        json.loads(line[6:])
        for line in r_refusal.text.splitlines()
        if line.startswith("data: ")
    ]
    done_refusal = [e for e in events_refusal if e.get("done")]
    assert len(done_refusal) == 1
    assert isinstance(done_refusal[0].get("message_id"), int)

    # 2. Nhánh LLM bình thường
    r_ok = client.post(
        "/api/v1/chat/stream",
        headers=h1,
        json={"message": "Tôi nên uống bao nhiêu nước mỗi ngày?"},
    )
    assert r_ok.status_code == 200
    events_ok = [
        json.loads(line[6:])
        for line in r_ok.text.splitlines()
        if line.startswith("data: ")
    ]
    done_ok = [e for e in events_ok if e.get("done")]
    assert len(done_ok) == 1
    assert isinstance(done_ok[0].get("message_id"), int)
    assert done_ok[0]["message_id"] != done_refusal[0]["message_id"]


# ---------- Hồi quy theo báo cáo QA ----------

def _flag(client, ctx, **body):
    r = client.post(
        f"/api/v1/chat/messages/{ctx['a_msg'].id}/flag",
        headers={"Authorization": f"Bearer {ctx['tok1']}"},
        json=body or {"reason": "OTHER"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _resolve(client, ctx, flag_id, **body):
    return client.patch(
        f"/api/v1/expert/chat-flags/{flag_id}/resolve",
        headers={"Authorization": f"Bearer {ctx['tok_exp']}"},
        json=body,
    )


def _song_song(so_luong, viec):
    """Chạy `viec` đồng thời trên nhiều luồng, trả danh sách kết quả."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    rao = Barrier(so_luong)

    def chay(_):
        rao.wait(timeout=10)
        return viec()

    with ThreadPoolExecutor(so_luong) as pool:
        return list(pool.map(chay, range(so_luong)))


def test_flag_dong_thoi_chi_tao_mot_ban_ghi(ctx):
    client = TestClient(app)
    mid = ctx["a_msg"].id
    h1 = {"Authorization": f"Bearer {ctx['tok1']}"}
    codes = _song_song(6, lambda: client.post(
        f"/api/v1/chat/messages/{mid}/flag", headers=h1, json={"reason": "OTHER"}).status_code)
    assert sorted(codes) == [201] + [409] * 5


def test_resolve_dong_thoi_chi_tao_mot_document(ctx, monkeypatch):
    from app.routers import expert as expert_router

    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda _id: None)
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    exp_id = ctx["exp"].id
    codes = _song_song(4, lambda: _resolve(
        client, ctx, flag_id, action="RESOLVE", expert_reply="Nên hạn chế.",
        add_to_rag=True, rag_question="Câu hỏi chung?").status_code)
    assert sorted(codes) == [200, 409, 409, 409]
    assert ctx["db"].query(Document).filter(Document.uploaded_by == exp_id).count() == 1


def test_flag_lai_sau_dismiss_tra_flag_moi_nhat_va_khoa_flag_cu(ctx):
    client = TestClient(app)
    mid = ctx["a_msg"].id
    cu = _flag(client, ctx)
    assert _resolve(client, ctx, cu, action="DISMISS").status_code == 200
    moi = _flag(client, ctx)

    rows = client.get("/api/v1/chat/messages", headers={"Authorization": f"Bearer {ctx['tok1']}"}).json()
    flag = next(m["flag"] for m in rows if m["id"] == mid)
    assert (flag["id"], flag["status"]) == (moi, "PENDING")
    # Flag cũ đã bỏ qua thì không xử lý lại được (tránh hai flag cùng hiệu lực)
    r = _resolve(client, ctx, cu, action="RESOLVE", expert_reply="x", add_to_rag=False)
    assert r.status_code == 409


def test_flag_khong_co_cau_hoi_lien_truoc_va_khong_ghi_chu(ctx):
    client = TestClient(app)
    ctx["db"].delete(ctx["q_msg"])
    ctx["db"].commit()
    flag_id = _flag(client, ctx)
    r = client.get("/api/v1/expert/chat-flags", headers={"Authorization": f"Bearer {ctx['tok_exp']}"})
    assert r.status_code == 200
    item = next(x for x in r.json() if x["id"] == flag_id)
    assert item["user_question"] is None
    assert item["user_note"] is None


@pytest.mark.parametrize("cau", [
    "Chào Nguyễn Văn Bí Mật, bạn nên ăn rau",
    "Chào Mật, bạn nên ăn rau",
    "Chào bạn Bí Mật!",
    "tôi tên là Mật",
    "Toi la Nguyen Van Bi Mat",
    "Tôi là Nguyễn  Văn\nBí Mật",
    "Tôi là NGUYỄN VĂN BÍ MẬT",
])
@pytest.mark.parametrize("dang", ["NFC", "NFD"])
def test_an_danh_cac_cach_goi_ten(cau, dang):
    import unicodedata
    from app.routers.expert import _anonymize_text

    ket_qua = _anonymize_text(unicodedata.normalize(dang, cau), "Nguyễn Văn Bí Mật")
    ket_qua = unicodedata.normalize("NFC", ket_qua)
    for lo in ("Mật", "MẬT", "Bi Mat"):
        assert lo not in ket_qua


@pytest.mark.parametrize("ten, cau", [
    ("Nguyễn Văn Bí Mật", "Mật ong và mật ong rừng đều nhiều đường"),
    ("Nguyễn Kim Chi", "Nên ăn kim chi vừa phải. Kim chi nhiều muối"),
    ("Trần Thị Cam", "Bạn cam kết uống nước cam, chị cam cũng tốt"),
    ("An", "Bạn ăn đủ chất, an toàn thực phẩm"),
])
def test_an_danh_khong_lam_hong_tu_thuc_pham(ten, cau):
    from app.routers.expert import _anonymize_text

    assert _anonymize_text(cau, ten) == cau


def test_benh_nen_tu_khai_cung_duoc_an_danh(ctx):
    client = TestClient(app)
    db = ctx["db"]
    prof = db.query(UserProfile).filter(UserProfile.user_id == ctx["u1"].id).one()
    prof.custom_conditions = ["Gout, gọi 0901234567"]
    db.commit()
    flag_id = _flag(client, ctx)
    r = client.get("/api/v1/expert/chat-flags", headers={"Authorization": f"Bearer {ctx['tok_exp']}"})
    item = next(x for x in r.json() if x["id"] == flag_id)
    assert item["user_health_summary"]["conditions"] == ["Gout, gọi [số điện thoại]"]


@pytest.mark.parametrize("nguon", [
    "Đính chính chuyên môn NutriSmart",
    "Chuyên gia dinh dưỡng NutriSmart (Đính chính hội thoại)",   # bản ghi tạo từ commit 92bc356
])
def test_dinh_chinh_bi_an_khoi_bai_viet_va_link_trich_dan(ctx, monkeypatch, nguon):
    """Bản đính chính (cả nguồn cũ) không đọc được ở Kho bài viết, trích dẫn không trỏ tới trang 404."""
    import json
    from app.models import DocCategory, DocChunk
    from app.routers import chat as chat_router
    from app.services import retrieval

    client = TestClient(app)
    db = ctx["db"]
    exp_id = ctx["exp"].id
    h1 = {"Authorization": f"Bearer {ctx['tok1']}"}
    tag = uuid.uuid4().hex[:8]
    cat = DocCategory(name=f"QA {tag}", slug=f"qa-{tag}")
    db.add(cat)
    db.commit()
    cat_id = cat.id
    try:
        an = Document(title=f"an {tag}", raw_text="x", status="APPROVED", source_name=nguon,
                      uploaded_by=exp_id, category_id=cat_id)
        hien = Document(title=f"hien {tag}", raw_text="x", status="APPROVED", source_name=None,
                        uploaded_by=exp_id)
        db.add_all([an, hien])
        db.flush()
        chunks = [DocChunk(document_id=d.id, chunk_index=0, content="nội dung") for d in (an, hien)]
        db.add_all(chunks)
        db.commit()

        titles = [a["title"] for a in client.get(f"/api/v1/articles?q={tag}", headers=h1).json()["items"]]
        assert titles == [f"hien {tag}"]
        assert client.get(f"/api/v1/articles/{an.id}", headers=h1).status_code == 404
        cats = client.get("/api/v1/articles/categories", headers=h1).json()
        assert all(c["id"] != cat_id for c in cats)

        hits = [
            retrieval.Hit(chunk_id=c.id, content="nội dung", score=0.9, doc_title=d.title,
                          source_url=None, document_id=d.id)
            for c, d in zip(chunks, (an, hien))
        ]
        mong_doi = [None, str(hien.id)]
        monkeypatch.setattr(retrieval, "search_chunks", lambda db, q, k=3: hits)
        monkeypatch.setattr(chat_router, "_chat_stream", lambda msgs, user: iter(["Nên uống đủ nước."]))
        monkeypatch.setattr(chat_router, "_chat", lambda msgs, user: "Nên uống đủ nước.")
        cau_hoi = {"message": "Tôi nên uống bao nhiêu nước mỗi ngày?"}

        sse = client.post("/api/v1/chat/stream", headers=h1, json=cau_hoi)
        done = [json.loads(x[6:]) for x in sse.text.splitlines() if x.startswith("data: ")][-1]
        assert [c["document_id"] for c in done["citations"]] == mong_doi

        thuong = client.post("/api/v1/chat/messages", headers=h1, json=cau_hoi)
        assert [c["document_id"] for c in thuong.json()["citations"]] == mong_doi

        lich_su = client.get("/api/v1/chat/messages", headers=h1).json()
        tin = next(m for m in lich_su if m["id"] == done["message_id"])
        assert [c["document_id"] for c in tin["citations"]] == mong_doi
    finally:
        db.rollback()
        db.execute(text("DELETE FROM documents WHERE uploaded_by = :e"), {"e": str(exp_id)})
        db.execute(text("DELETE FROM doc_categories WHERE id = :i"), {"i": cat_id})
        db.commit()


def test_resolve_chuyen_document_pending_va_khong_tu_index_rag(ctx, monkeypatch):
    """Đính chính xong chỉ tạo tài liệu PENDING; phải qua duyệt tài liệu thủ công mới chạy indexer."""
    from app.routers import expert as expert_router

    indexed_ids: list[str] = []
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda doc_id: indexed_ids.append(str(doc_id)))

    client = TestClient(app)
    flag_id = _flag(client, ctx)
    r = _resolve(client, ctx, flag_id, action="RESOLVE", expert_reply="Nên hạn chế.",
                 add_to_rag=True, rag_question="Câu hỏi chung?")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "RESOLVED"
    assert r.json()["document_status"] == "PENDING"
    assert r.json()["rag_indexed"] is False
    assert indexed_ids == []

    doc_id = r.json()["document_id"]
    r_rev = client.patch(
        f"/api/v1/expert/documents/{doc_id}/review",
        headers={"Authorization": f"Bearer {ctx['tok_exp']}"},
        json={"status": "APPROVED"},
    )
    assert r_rev.status_code == 200, r_rev.text
    assert r_rev.json()["status"] == "APPROVED"
    assert indexed_ids == [doc_id]


def test_resolve_khong_luu_rag_thi_khong_co_trang_thai_index(ctx):
    client = TestClient(app)
    r = _resolve(client, ctx, _flag(client, ctx), action="RESOLVE", expert_reply="Ổn.", add_to_rag=False)
    assert r.status_code == 200
    assert r.json()["document_id"] is None
    assert r.json()["rag_indexed"] is None


def test_moc_tuoi_chuyen_gia_viet_khong_bi_doi_trong_rag(ctx, monkeypatch):
    """Ẩn danh không được đổi mốc tuổi y khoa, che email/SĐT, và chặn tên người dùng bằng 400."""
    from app.routers import expert as expert_router

    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda _id: None)
    client = TestClient(app)
    flag_id = _flag(client, ctx)

    # Nếu chuyên gia lỡ gõ tên người dùng ("Chào Mật") -> trả 400 để tự sửa, không tự thay từ
    r_bad = _resolve(
        client, ctx, flag_id, action="RESOLVE", add_to_rag=True,
        expert_reply="Chào Mật, trẻ dưới 1 tuổi không dùng mật ong.",
        rag_question="Trẻ dưới 1 tuổi có dùng mật ong được không?",
    )
    assert r_bad.status_code == 400

    r = _resolve(
        client, ctx, flag_id, action="RESOLVE", add_to_rag=True,
        expert_reply="Trẻ dưới 1 tuổi không dùng mật ong. Gọi 0901234567 hoặc a@example.com.",
        rag_question="Người trên 60 tuổi và trẻ dưới 1 tuổi có dùng mật ong được không?",
    )
    assert r.status_code == 200, r.text
    doc = ctx["db"].query(Document).filter(Document.id == uuid.UUID(r.json()["document_id"])).one()
    assert "Trẻ dưới 1 tuổi không dùng mật ong" in doc.raw_text
    assert "Người trên 60 tuổi và trẻ dưới 1 tuổi" in doc.title
    for lo in ("0901234567", "a@example.com"):
        assert lo not in doc.raw_text


def test_noi_dung_hoi_thoai_van_doi_tuoi_thanh_khoang():
    from app.routers.expert import _anonymize_text

    assert _anonymize_text("Tôi 22 tuổi", None) == "Tôi 18-24 tuổi"


@pytest.mark.parametrize("ten_user, cau_chuan, tu_thuong, ten_hoa", [
    ("Thanh Long", "nên hạn chế thanh long, mỗi lần khoảng 100 g", "thanh long", "Thanh Long"),
    ("Kim Chi", "người tăng huyết áp nên hạn chế kim chi vì nhiều muối", "kim chi", "Kim Chi"),
    ("Hồng Sâm", "người cao huyết áp cần thận trọng khi dùng hồng sâm", "hồng sâm", "Hồng Sâm"),
    ("Nguyễn Thị Bé", "trẻ em và em bé dưới 1 tuổi không nên dùng mật ong", "em bé", "Nguyễn Thị Bé"),
])
def test_ten_trung_thuc_pham_khong_lam_hong_kien_thuc_rag(ctx, monkeypatch, ten_user, cau_chuan, tu_thuong, ten_hoa):
    """Tên trùng thực phẩm viết thường được giữ nguyên 100% trong Document; viết hoa tên user bị chặn 400."""
    from app.routers import expert as expert_router

    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda _id: None)
    ctx["u1"].full_name = ten_user
    ctx["db"].commit()

    client = TestClient(app)
    flag_id = _flag(client, ctx)

    # Chuyên gia viết nhầm tên hoa của user -> trả 400
    r_bad = _resolve(
        client, ctx, flag_id, action="RESOLVE", add_to_rag=True,
        expert_reply=f"Chào {ten_hoa}, {cau_chuan}.",
        rag_question="Chế độ ăn cho người bệnh nền?",
    )
    assert r_bad.status_code == 400

    # Chuyên gia viết kiến thức chuẩn dùng từ thường ("thanh long", "kim chi"...) -> lưu nguyên vẹn
    r_ok = _resolve(
        client, ctx, flag_id, action="RESOLVE", add_to_rag=True,
        expert_reply=cau_chuan,
        rag_question=f"Có nên ăn {tu_thuong} khi có bệnh nền không?",
    )
    assert r_ok.status_code == 200, r_ok.text
    doc = ctx["db"].query(Document).filter(Document.id == uuid.UUID(r_ok.json()["document_id"])).one()
    assert cau_chuan in (doc.raw_text or "")
    assert "người dùng" not in (doc.raw_text or "")


def test_get_expert_chat_flags_che_cac_mau_goi_ten_moi(ctx):
    """GET /expert/chat-flags che được 'Mật ơi', 'Mật thân mến', 'Cảm ơn Mật', 'Tên tôi: Mật', 'Chào Nguyễn Mật'."""
    from app.services import privacy

    ctx["q_msg"].content = "Mật ơi, Tên tôi: Mật, Chào Nguyễn Mật."
    ctx["a_msg"].content = "Mật thân mến, Cảm ơn Mật đã chia sẻ."
    ctx["db"].commit()

    client = TestClient(app)
    flag_id = _flag(client, ctx)
    r = client.get("/api/v1/expert/chat-flags?status=PENDING", headers={"Authorization": f"Bearer {ctx['tok_exp']}"})
    assert r.status_code == 200, r.text
    item = next(x for x in r.json() if x["id"] == flag_id)
    for text_field in (item["user_question"], item["ai_answer"]):
        assert "Mật" not in text_field
        assert privacy.NAME_PLACEHOLDER in text_field
