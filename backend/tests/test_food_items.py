"""Món yêu thích / không ăn cụ thể, chọn từ Bảng thành phần thực phẩm Việt Nam 2007."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Document, User
from app.routers.articles import article_citation_line
from app.services import food_composition, food_lookup, food_preferences, guardrails
from test_chat_flags import ctx, pytestmark  # noqa: F401


HAMBURGER = {"fdcId": 2706920, "description": "Hamburger, NFS", "foodNutrients": [
    {"nutrientNumber": "208", "value": 288}, {"nutrientNumber": "203", "value": 17.51}]}


@pytest.fixture(autouse=True)
def _khong_goi_mang(monkeypatch):
    """Không gọi USDA thật khi chạy test; test nào cần kết quả thì thay lại."""
    food_lookup.reset_cache()
    monkeypatch.setattr(food_lookup, "_search", lambda query: [])
    monkeypatch.setattr(food_lookup, "translate_names", lambda user, names, lang: {"translations": {}})


def _setup(ctx):
    """Hai món thật trong bảng; email hợp lệ để gọi được API hồ sơ."""
    ctx["u1"].email = f"food_{uuid.uuid4().hex[:8]}@nutrismart.vn"
    ctx["db"].commit()
    rau, gao = food_composition.search(ctx["db"], "rau muống", 1)[0], food_composition.search(ctx["db"], "gạo nếp cái", 1)[0]
    return rau, gao, {"Authorization": f"Bearer {ctx['tok1']}"}


def test_luu_mon_cu_the_kem_ten_va_trang_nguon(ctx):
    rau, gao, h = _setup(ctx)
    client = TestClient(app)
    r = client.put("/api/v1/auth/me", headers=h,
                   json={"food_favorite_codes": [gao.code], "food_dislike_codes": [rau.code]})
    assert r.status_code == 200, r.text
    profile = client.get("/api/v1/auth/me", headers=h).json()["profile"]
    assert profile["food_dislike_items"] == [{"code": rau.code, "name": rau.name_vi, "book_page": rau.book_page}]
    assert profile["food_favorite_items"][0]["name"] == gao.name_vi


def test_mon_khong_an_cu_the_duoc_tranh_khi_xet_thuc_don(ctx):
    rau, _, h = _setup(ctx)
    assert TestClient(app).put("/api/v1/auth/me", headers=h, json={"food_dislike_codes": [rau.code]}).status_code == 200
    ctx["db"].expire_all()
    dislikes = guardrails.profile_from_user(ctx["db"].get(User, ctx["u1"].id)).food_dislikes
    assert f"ITEM:{rau.name_vi}" in dislikes
    ten = rau.name_vi.split(",")[0].split("(")[0].strip().lower()
    assert food_preferences.match_food_codes(f"Canh {ten} nấu tỏi", dislikes)
    assert food_preferences.labels_for_codes(dislikes) == [rau.name_vi]


def test_ma_la_va_chon_trung_hai_danh_sach_bi_tu_choi(ctx):
    rau, _, h = _setup(ctx)
    client = TestClient(app)
    assert client.put("/api/v1/auth/me", headers=h, json={"food_dislike_codes": ["khong-co"]}).status_code == 422
    r = client.put("/api/v1/auth/me", headers=h,
                   json={"food_favorite_codes": [rau.code], "food_dislike_codes": [rau.code]})
    assert r.status_code == 422


def test_tu_them_mon_khong_co_trong_bang(ctx):
    _, _, h = _setup(ctx)
    client = TestClient(app)
    r = client.put("/api/v1/auth/me", headers=h, json={"food_dislike_codes": ["custom: Hamburger "]})
    assert r.status_code == 200, r.text
    assert r.json()["profile"]["food_dislike_items"] == [{"code": "custom:hamburger", "name": "Hamburger", "book_page": None}]
    for sai in ("custom:", "custom:<script>", "custom:" + "a" * 81):
        assert client.put("/api/v1/auth/me", headers=h, json={"food_dislike_codes": [sai]}).status_code == 422, sai
    ctx["db"].expire_all()
    dislikes = guardrails.profile_from_user(ctx["db"].get(User, ctx["u1"].id)).food_dislikes
    assert food_preferences.match_food_codes("Hamburger bò", dislikes)


def test_mon_ngoai_bang_duoc_tra_nguon_chinh_thong_va_ghi_ten_nguon(ctx, monkeypatch):
    _, _, h = _setup(ctx)
    monkeypatch.setattr(food_lookup, "_search", lambda query: [HAMBURGER])
    client = TestClient(app)
    found = client.get("/api/v1/catalog/food-lookup?name=Hamburger", headers=h).json()["result"]
    assert (found["source_title"], found["kcal"], found["protein_g"]) == ("Hamburger, NFS", 288, 17.51)
    assert found["source_url"] == "https://fdc.nal.usda.gov/food-details/2706920/nutrients"
    item = client.put("/api/v1/auth/me", headers=h,
                      json={"food_dislike_codes": ["custom:Hamburger"]}).json()["profile"]["food_dislike_items"][0]
    assert item["source_title"] == "Hamburger, NFS" and item["kcal"] == 288


def test_ket_qua_khong_lien_quan_hoac_bat_chi_noi_bo_thi_khong_gan_nguon(ctx, monkeypatch):
    _, _, h = _setup(ctx)
    goi = []
    monkeypatch.setattr(food_lookup, "_search", lambda query: goi.append(query) or [HAMBURGER])
    client = TestClient(app)
    assert client.get("/api/v1/catalog/food-lookup?name=pizza", headers=h).json()["result"] is None
    assert client.put("/api/v1/auth/me", headers=h, json={"ai_local_only": True}).status_code == 200
    goi.clear()
    assert client.get("/api/v1/catalog/food-lookup?name=Hamburger", headers=h).json()["result"] is None
    assert goi == []


def test_bai_dan_nguon_bang_thanh_phan_ghi_ro_tac_gia():
    url = "https://www.fao.org/fileadmin/templates/food_composition/documents/pdf/VTN_FCT_2007.pdf"
    doc = Document(title="Bảng thành phần thực phẩm Việt Nam (2007)", source_url=url, source_name="Viện Dinh dưỡng (Bộ Y tế)")
    line = article_citation_line(doc)
    assert "Nguyễn Công Khẩn" in line and "Nhà xuất bản Y học" in line and "Chưa rõ tác giả" not in line
