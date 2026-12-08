"""Luồng duyệt tài liệu: Expert soạn/kiểm tra (DRAFT) → Gửi duyệt (PENDING) → Admin duyệt cuối."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app
from app.models import Document, User
from app.security import create_access_token, hash_password


def _db_up() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="DB chưa chạy")

NOI_DUNG = "Hướng dẫn ăn uống cân bằng cho người trưởng thành khỏe mạnh. " * 4


@pytest.fixture
def ctx(monkeypatch):
    from app.routers import expert as expert_router
    indexed: list[str] = []
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", indexed.append)

    db = SessionLocal()
    users = {}
    for role in ("EXPERT", "ADMIN"):
        user = User(email=f"{role.lower()}-{uuid.uuid4().hex[:8]}@example.com",
                    password_hash=hash_password("Mat-khau-123"), role=role)
        db.add(user)
        db.commit()
        users[role] = user
    client = TestClient(app)
    heads = {r: {"Authorization": f"Bearer {create_access_token(str(u.id), token_version=u.token_version)}"}
             for r, u in users.items()}
    ids: list[str] = []
    yield {"db": db, "client": client, "expert": heads["EXPERT"], "admin": heads["ADMIN"],
           "ids": ids, "indexed": indexed}

    db.rollback()
    uids = [str(u.id) for u in users.values()]
    for doc_id in ids:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": doc_id})
    for uid in uids:
        db.execute(text("DELETE FROM audit_logs WHERE actor_id = :i"), {"i": uid})
        db.execute(text("DELETE FROM users WHERE id = :i"), {"i": uid})
    db.commit()
    db.close()


def _tao(ctx, draft: bool) -> dict:
    data = {"title": "Ăn cân bằng", "source_name": "Viện Dinh Dưỡng", "raw_text": NOI_DUNG}
    if draft:
        data["as_draft"] = "true"
    res = ctx["client"].post("/api/v1/expert/documents/upload", headers=ctx["expert"], data=data)
    assert res.status_code == 201, res.text
    ctx["ids"].append(res.json()["id"])
    return res.json()


def _danh_sach(ctx, head, status):
    return ctx["client"].get(f"/api/v1/expert/documents/pending?status={status}", headers=ctx[head])


def _duyet(ctx, doc_id, **body):
    return ctx["client"].patch(f"/api/v1/expert/documents/{doc_id}/review", headers=ctx["admin"], json=body)


def _gui(ctx, doc_id, head="expert"):
    return ctx["client"].post(f"/api/v1/expert/documents/{doc_id}/submit", headers=ctx[head])


def test_luu_nhap_chua_toi_admin(ctx):
    doc = _tao(ctx, draft=True)
    assert doc["status"] == "DRAFT"
    assert doc["id"] in [d["id"] for d in _danh_sach(ctx, "expert", "DRAFT").json()]
    assert doc["id"] not in [d["id"] for d in _danh_sach(ctx, "admin", "PENDING").json()]
    assert _danh_sach(ctx, "admin", "DRAFT").status_code == 403
    assert ctx["client"].get(f"/api/v1/expert/documents/{doc['id']}/preview", headers=ctx["admin"]).status_code == 404
    assert ctx["client"].get(f"/api/v1/expert/documents/{doc['id']}/preview", headers=ctx["expert"]).status_code == 200


def test_kho_tai_lieu_tat_ca_moi_nhat_len_dau(ctx):
    cu = _tao(ctx, draft=False)
    moi = _tao(ctx, draft=True)
    ids = [d["id"] for d in _danh_sach(ctx, "expert", "ALL").json()]
    assert ids.index(moi["id"]) < ids.index(cu["id"])
    admin_ids = [d["id"] for d in _danh_sach(ctx, "admin", "ALL").json()]
    assert cu["id"] in admin_ids and moi["id"] not in admin_ids  # Admin không thấy bản nháp


def test_xem_truoc_tra_du_lieu_nhu_trang_doc(ctx):
    from app.models import UserProfile
    doc = _tao(ctx, draft=True)
    uid = ctx["db"].get(Document, uuid.UUID(doc["id"])).uploaded_by
    ctx["db"].add(UserProfile(user_id=uid, full_name="BS. Kiểm Thử"))
    ctx["db"].commit()
    row = next(d for d in _danh_sach(ctx, "expert", "DRAFT").json() if d["id"] == doc["id"])
    assert row["author_name"] == "BS. Kiểm Thử"
    body = ctx["client"].get(f"/api/v1/expert/documents/{doc['id']}/preview", headers=ctx["expert"]).json()
    assert body["content"].startswith("Hướng dẫn ăn uống")
    assert body["author_name"] == "BS. Kiểm Thử"
    assert {"summary", "cover_image_url", "image_credit"} <= set(body)


def test_admin_khong_duyet_duoc_ban_nhap(ctx):
    doc = _tao(ctx, draft=True)
    res = _duyet(ctx, doc["id"], status="APPROVED")
    assert res.status_code == 409, res.text
    assert ctx["indexed"] == []


def test_expert_gui_duyet_roi_admin_duyet(ctx):
    doc = _tao(ctx, draft=True)
    res = _gui(ctx, doc["id"])
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "PENDING"
    assert doc["id"] in [d["id"] for d in _danh_sach(ctx, "admin", "PENDING").json()]
    assert _gui(ctx, doc["id"]).status_code == 409  # không gửi hai lần
    assert _duyet(ctx, doc["id"], status="APPROVED").status_code == 200
    assert ctx["indexed"] == [doc["id"]]
    assert _duyet(ctx, doc["id"], status="REJECTED", reason="x").status_code == 409  # đã có quyết định


def test_admin_khong_gui_duyet_thay_expert(ctx):
    doc = _tao(ctx, draft=True)
    assert _gui(ctx, doc["id"], head="admin").status_code == 403


def test_bai_bi_tu_choi_duoc_sua_va_gui_lai(ctx):
    doc = _tao(ctx, draft=False)
    assert _duyet(ctx, doc["id"], status="REJECTED", reason="Thiếu số liệu").status_code == 200
    sua = {"title": "Ăn cân bằng (bản sửa)", "source_name": "Viện Dinh Dưỡng", "content": NOI_DUNG + "Đã bổ sung."}
    res = ctx["client"].put(f"/api/v1/expert/documents/{doc['id']}", headers=ctx["expert"], json=sua)
    assert res.status_code == 200, res.text
    assert (res.json()["status"], res.json()["title"]) == ("DRAFT", "Ăn cân bằng (bản sửa)")
    assert res.json()["reject_reason"] == "Thiếu số liệu"  # còn thấy lý do khi đang sửa
    res = _gui(ctx, doc["id"])
    assert (res.json()["status"], res.json()["reject_reason"]) == ("PENDING", None)


def test_khong_sua_bai_dang_cho_hoac_da_duyet(ctx):
    doc = _tao(ctx, draft=False)
    sua = {"title": "Tên khác", "source_name": "Nguồn khác", "content": NOI_DUNG}
    url = f"/api/v1/expert/documents/{doc['id']}"
    assert ctx["client"].put(url, headers=ctx["expert"], json=sua).status_code == 409
    assert _duyet(ctx, doc["id"], status="APPROVED").status_code == 200
    assert ctx["client"].put(url, headers=ctx["expert"], json=sua).status_code == 409
    assert ctx["db"].get(Document, uuid.UUID(doc["id"])).title == "Ăn cân bằng"
