"""Đổi ảnh đại diện (tok_exp là tài khoản ADMIN): mọi vai trò tự đổi được ảnh của mình, chỉ nhận ảnh thật và cỡ nhỏ."""
import base64
import uuid

from fastapi.testclient import TestClient

from app.main import app
from test_chat_flags import ctx, pytestmark  # noqa: F401

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode()


def _put(client, token, avatar):
    return client.put("/api/v1/auth/me/avatar", headers={"Authorization": f"Bearer {token}"},
                      json={"avatar": avatar})


def _me(client, token):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()


def _email_hop_le(ctx):
    """GET /auth/me kiểm tra email thật, còn fixture dùng đuôi .test."""
    ctx["u1"].email = f"avatar_{uuid.uuid4().hex[:8]}@nutrismart.vn"
    ctx["db"].commit()


def test_doi_va_go_anh_dai_dien(ctx):
    _email_hop_le(ctx)
    client = TestClient(app)
    r = _put(client, ctx["tok1"], PNG)
    assert r.status_code == 200, r.text
    assert _me(client, ctx["tok1"])["avatar"] == PNG
    assert _put(client, ctx["tok1"], None).status_code == 200
    assert _me(client, ctx["tok1"])["avatar"] is None


def test_chuyen_gia_va_admin_cung_doi_duoc(ctx):
    client = TestClient(app)
    for token in (ctx["tok_expert"], ctx["tok_exp"]):
        assert _put(client, token, PNG).status_code == 200


def test_tu_choi_du_lieu_khong_phai_anh_hoac_qua_lon(ctx):
    _email_hop_le(ctx)
    client = TestClient(app)
    gia = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
    lon = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 160_000).decode()
    for sai in (gia, lon, "https://example.com/a.png", "data:image/svg+xml;base64,PHN2Zz4="):
        assert _put(client, ctx["tok1"], sai).status_code in (400, 422), sai[:40]
    assert _me(client, ctx["tok1"])["avatar"] is None
