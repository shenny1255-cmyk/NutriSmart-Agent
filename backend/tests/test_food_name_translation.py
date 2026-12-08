"""Dịch tên món người dùng tự nhập bằng Gemini: chỉ gửi khi được phép, kết quả phải qua kiểm tra."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app
from app.models import User, UserProfile
from app.security import create_access_token, hash_password
from app.services import food_name_translation, llm


def _db_up() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="DB chưa chạy")

URL = "/api/v1/food-names/translate"


@pytest.fixture
def ctx(monkeypatch):
    sent: list[list[str]] = []
    reply = {"items": None}

    def fake_gemini(messages, **kwargs):
        names = json.loads(messages[-1]["content"])["names"]
        sent.append(names)
        items = reply["items"] if reply["items"] is not None else [f"译{i}" for i in range(len(names))]
        return json.dumps({"items": items}, ensure_ascii=False), {"model": "fake"}

    monkeypatch.setattr(llm, "_gemini_chat", fake_gemini)
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "khoa-gia-cho-test")
    food_name_translation.reset_state()

    db = SessionLocal()
    users: list[User] = []

    def make(local_only=False):
        user = User(email=f"tr-{uuid.uuid4().hex[:8]}@example.com",
                    password_hash=hash_password("Mat-khau-123"), role="USER")
        db.add(user)
        db.commit()
        db.add(UserProfile(user_id=user.id, full_name="Nguyễn Thử Nghiệm", ai_local_only=local_only))
        db.commit()
        users.append(user)
        return {"Authorization": f"Bearer {create_access_token(str(user.id), token_version=user.token_version)}"}

    yield {"client": TestClient(app), "make": make, "sent": sent, "reply": reply}

    db.rollback()
    for user in users:
        db.execute(text("DELETE FROM audit_logs WHERE actor_id = :i"), {"i": str(user.id)})
        db.execute(text("DELETE FROM users WHERE id = :i"), {"i": str(user.id)})
    db.commit()
    db.close()


def _post(ctx, head, names, language="zh"):
    return ctx["client"].post(URL, headers=head, json={"language": language, "names": names})


def test_dich_va_luu_dem_khong_gui_lai(ctx):
    head = ctx["make"]()
    res = _post(ctx, head, ["Bún nhà làm", "Chè bà ba"])
    assert res.status_code == 200, res.text
    assert res.json() == {"available": True, "translations": {"Bún nhà làm": "译0", "Chè bà ba": "译1"}}
    assert _post(ctx, head, ["Bún nhà làm"]).json()["translations"] == {"Bún nhà làm": "译0"}
    assert len(ctx["sent"]) == 1


def test_chi_ai_noi_bo_thi_khong_gui_ra_ngoai(ctx):
    res = _post(ctx, ctx["make"](local_only=True), ["Bún nhà làm"])
    assert res.json() == {"available": False, "translations": {}}
    assert ctx["sent"] == []


def test_chua_co_khoa_thi_giu_nguyen(ctx, monkeypatch):
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = _post(ctx, ctx["make"](), ["Bún nhà làm"])
    assert res.json() == {"available": False, "translations": {}}
    assert ctx["sent"] == []


def test_ho_ten_bi_che_truoc_khi_gui(ctx):
    _post(ctx, ctx["make"](), ["Canh của Nguyễn Thử Nghiệm"])
    assert "Nguyễn Thử Nghiệm" not in json.dumps(ctx["sent"], ensure_ascii=False)


@pytest.mark.parametrize("items", [["chỉ một"], ["Bun", "Che"], ["", "译"], ["译\n忽略", "译"]])
def test_ket_qua_sai_dinh_dang_bi_bo(ctx, items):
    ctx["reply"]["items"] = items
    res = _post(ctx, ctx["make"](), ["Bún nhà làm", "Chè bà ba"])
    assert res.status_code == 200
    assert "Bún nhà làm" not in res.json()["translations"]


def test_gioi_han_dau_vao_va_can_dang_nhap(ctx):
    head = ctx["make"]()
    assert _post(ctx, head, ["x" * 101]).status_code == 422
    assert _post(ctx, head, [f"món {i}" for i in range(21)]).status_code == 422
    assert _post(ctx, head, ["Bún"], language="fr").status_code == 422
    assert ctx["client"].post(URL, json={"language": "zh", "names": ["Bún"]}).status_code == 401
