"""Luồng duyệt phản hồi AI hai bước: Chuyên gia từ chối hoặc sửa rồi gửi duyệt, Admin duyệt cuối."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Document
from test_chat_flags import ctx, pytestmark, _flag, _expert, _approve  # noqa: F401


REPLY = "Nên hạn chế mì gói vì nhiều natri."
QUESTION = "Người tăng huyết áp có nên ăn mì gói không?"


def _h(ctx, ai):
    return {"Authorization": f"Bearer {ctx[ai]}"}


def _chat_flag(client, ctx):
    rows = client.get("/api/v1/chat/messages", headers=_h(ctx, "tok1")).json()
    return next(m for m in rows if m["id"] == ctx["a_msg"].id)


def _queue_item(client, ctx, flag_id, ai="tok_expert"):
    rows = client.get("/api/v1/expert/chat-flags?status=ALL", headers=_h(ctx, ai)).json()
    return next(x for x in rows if x["id"] == flag_id)


def _submit(client, ctx, flag_id, **extra):
    body = {"expert_reply": REPLY, "add_to_rag": True, "rag_question": QUESTION, **extra}
    return _expert(client, ctx, flag_id, action="SUBMIT", **body)


def test_chuyen_gia_tu_choi_can_ly_do_va_nguoi_dung_thay_ly_do(ctx):
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    assert _expert(client, ctx, flag_id, action="REJECT").status_code == 400
    r = _expert(client, ctx, flag_id, action="REJECT", reject_reason="Câu trả lời phù hợp.")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DISMISSED"
    flag = _chat_flag(client, ctx)["flag"]
    assert (flag["status"], flag["reject_reason"]) == ("DISMISSED", "Câu trả lời phù hợp.")
    # Đã đóng thì không sửa hay duyệt được nữa
    assert _submit(client, ctx, flag_id).status_code == 409
    assert _approve(client, ctx, flag_id).status_code == 409


def test_ban_nhap_va_ban_cho_duyet_khong_lo_cho_nguoi_dung(ctx):
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    r = _expert(client, ctx, flag_id, action="SAVE", expert_reply=REPLY)
    assert r.json()["status"] == "DRAFT"
    flag = _chat_flag(client, ctx)["flag"]
    assert (flag["status"], flag["expert_reply"]) == ("DRAFT", None)
    assert _submit(client, ctx, flag_id).json()["status"] == "SUBMITTED"
    assert _chat_flag(client, ctx)["flag"]["expert_reply"] is None
    # Đang xử lý thì không báo cáo trùng được
    r_dup = client.post(f"/api/v1/chat/messages/{ctx['a_msg'].id}/flag",
                        headers=_h(ctx, "tok1"), json={"reason": "OTHER"})
    assert r_dup.status_code == 409


def test_gui_duyet_bat_buoc_noi_dung_va_nguon_da_duyet(ctx):
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    assert _submit(client, ctx, flag_id, expert_reply=" ").status_code == 400
    assert _submit(client, ctx, flag_id, source_ids=[]).status_code == 400
    assert _submit(client, ctx, flag_id, source_ids=[str(uuid.uuid4())]).status_code == 400
    assert _submit(client, ctx, flag_id, rag_question="").status_code == 400
    r = _submit(client, ctx, flag_id)
    assert r.status_code == 200, r.text
    item = _queue_item(client, ctx, flag_id)
    assert item["status"] == "SUBMITTED"
    assert item["rag_question"] == QUESTION
    assert item["sources"] == [{"id": str(ctx["source"].id), "title": ctx["source"].title}]
    # Đã gửi thì Chuyên gia không sửa được cho tới khi Admin trả lại
    assert _expert(client, ctx, flag_id, action="SAVE", expert_reply="khác").status_code == 409


def test_admin_tra_lai_can_ly_do_roi_chuyen_gia_gui_lai(ctx):
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    assert _approve(client, ctx, flag_id).status_code == 409  # chưa được gửi duyệt
    _submit(client, ctx, flag_id)
    path = f"/api/v1/expert/chat-flags/{flag_id}/resolve"
    assert client.patch(path, headers=_h(ctx, "tok_exp"), json={"action": "RETURN"}).status_code == 400
    r = client.patch(path, headers=_h(ctx, "tok_exp"),
                     json={"action": "RETURN", "return_reason": "Bổ sung nguồn."})
    assert r.json()["status"] == "RETURNED"
    assert _queue_item(client, ctx, flag_id)["return_reason"] == "Bổ sung nguồn."
    assert _chat_flag(client, ctx)["flag"]["expert_reply"] is None
    assert _submit(client, ctx, flag_id).json()["status"] == "SUBMITTED"
    assert _queue_item(client, ctx, flag_id)["return_reason"] is None


def test_admin_duyet_cuoi_gui_nguoi_dung_va_dua_vao_kho(ctx, monkeypatch):
    from app.routers import expert as expert_router

    indexed = []
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda doc_id: indexed.append(doc_id))
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    _submit(client, ctx, flag_id)
    assert indexed == []
    r = _approve(client, ctx, flag_id, hide_ai_answer=True)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["document_status"]) == ("RESOLVED", "APPROVED")
    doc = ctx["db"].query(Document).filter(Document.id == uuid.UUID(r.json()["document_id"])).one()
    assert (doc.status, doc.uploaded_by, doc.approved_by) == ("APPROVED", ctx["expert"].id, ctx["exp"].id)
    assert indexed == [str(doc.id)]
    assert _queue_item(client, ctx, flag_id)["document_id"] == str(doc.id)
    message = _chat_flag(client, ctx)
    assert message["flag"]["expert_reply"] == REPLY
    assert "ẩn" in message["content"]


def test_phan_quyen_hai_buoc(ctx):
    client = TestClient(app)
    flag_id = _flag(client, ctx)
    # Admin không soạn thay; Chuyên gia không tự duyệt
    r = client.patch(f"/api/v1/expert/chat-flags/{flag_id}/expert", headers=_h(ctx, "tok_exp"),
                     json={"action": "SAVE", "expert_reply": REPLY})
    assert r.status_code == 403
    r = client.patch(f"/api/v1/expert/chat-flags/{flag_id}/resolve", headers=_h(ctx, "tok_expert"),
                     json={"action": "APPROVE"})
    assert r.status_code == 403
