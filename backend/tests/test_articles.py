"""Kho bài viết - test theo TDD (spec 2026-08-24)."""
import uuid
from datetime import datetime, timezone, timedelta

import pytest
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.routers.articles import make_excerpt


def _db_up() -> bool:
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


# ---------- Logic thuần: hàm excerpt ----------

def test_excerpt_chuoi_rong():
    assert make_excerpt("") == ""
    assert make_excerpt(None) == ""


def test_excerpt_noi_dung_ngan():
    assert make_excerpt("Rau xanh tốt cho sức khỏe") == "Rau xanh tốt cho sức khỏe"


def test_excerpt_noi_dung_dai():
    text_long = "A" * 300
    result = make_excerpt(text_long)
    assert len(result) <= 221  # 220 + "…"
    assert result.endswith("…")


def test_excerpt_cat_tai_ranh_gioi_tu():
    words = "từ " * 120  # dài hơn 220
    result = make_excerpt(words)
    assert result.endswith("…")
    assert len(result) <= 221


def test_excerpt_thay_khoang_trang_lien_tiep():
    assert make_excerpt("  nhiều   khoảng    trắng  ") == "nhiều khoảng trắng"


# ---------- Tích hợp ----------

pytestmark_db = pytest.mark.skipif(not _db_up(), reason="Cần Postgres để chạy")


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()



def _make_user(db, role="USER"):
    from app.models import User, UserProfile
    from app.security import create_access_token
    u = User(email=f"art-{uuid.uuid4().hex[:8]}@test.local", password_hash="x", role=role)
    db.add(u)
    db.flush()
    db.add(UserProfile(user_id=u.id, full_name=f"Test {role}"))
    db.commit()
    return u, create_access_token(str(u.id))


def _cleanup_user(db, user):
    db.execute(text("DELETE FROM audit_logs WHERE actor_id = :i"), {"i": str(user.id)})
    db.execute(text("DELETE FROM users WHERE id = :i"), {"i": str(user.id)})
    db.commit()


def _client():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


@pytest.fixture
def admin_tok(db):
    u, t = _make_user(db, "ADMIN")
    yield u, t
    _cleanup_user(db, u)



@pytest.fixture
def expert_tok(db):
    u, t = _make_user(db, "EXPERT")
    yield u, t
    _cleanup_user(db, u)

@pytest.fixture
def sample_docs(db, admin_tok):
    from app.models import DocCategory, Document
    admin, _ = admin_tok
    cat = DocCategory(name=f"TC-{uuid.uuid4().hex[:6]}", slug=f"tc-{uuid.uuid4().hex[:6]}")
    db.add(cat)
    db.flush()
    now = datetime.now(timezone.utc)
    docs = []
    for i in range(3):
        d = Document(
            title=f"Bài viết test {i}", raw_text="Nội dung bài viết khá dài " * 20,
            source_name="Nguồn Test", source_url=f"https://example.com/{i}" if i < 2 else None,
            status="APPROVED", category_id=cat.id, uploaded_by=admin.id,
            approved_by=admin.id, approved_at=now - timedelta(hours=i),
        )
        db.add(d); docs.append(d)
    pending = Document(title="Bài chờ duyệt", raw_text="Pending", status="PENDING",
                       category_id=cat.id, uploaded_by=admin.id)
    db.add(pending); docs.append(pending)
    deleted = Document(title="Bài đã xóa", raw_text="Deleted", status="APPROVED",
                       category_id=cat.id, uploaded_by=admin.id, approved_by=admin.id,
                       approved_at=now, deleted_at=now)
    db.add(deleted); docs.append(deleted)
    db.commit()
    yield cat, docs
    for d in docs:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(d.id)})
    db.execute(text("DELETE FROM doc_categories WHERE id = :i"), {"i": cat.id})


@pytestmark_db
def test_moi_role_deu_truy_cap_duoc(db, admin_tok, sample_docs):
    client = _client()
    for role in ("USER", "EXPERT", "ADMIN"):
        u, t = _make_user(db, role)
        try:
            r = client.get("/api/v1/articles", headers={"Authorization": f"Bearer {t}"})
            assert r.status_code == 200, f"{role} bị từ chối"
        finally:
            _cleanup_user(db, u)


@pytestmark_db
def test_chua_dang_nhap_bi_tu_choi(db, sample_docs):
    assert _client().get("/api/v1/articles").status_code == 401


@pytestmark_db
def test_chi_approved_chua_xoa(db, admin_tok, sample_docs):
    _, token = admin_tok
    r = _client().get("/api/v1/articles?page_size=48", headers={"Authorization": f"Bearer {token}"})
    titles = [i["title"] for i in r.json()["items"]]
    assert any("Bài viết test" in t for t in titles)
    assert "Bài chờ duyệt" not in titles
    assert "Bài đã xóa" not in titles


@pytestmark_db
def test_khong_co_raw_text(db, admin_tok, sample_docs):
    _, token = admin_tok
    r = _client().get("/api/v1/articles", headers={"Authorization": f"Bearer {token}"})
    for item in r.json()["items"]:
        assert "raw_text" not in item
        assert "file_path" not in item
        assert "uploaded_by" not in item


@pytestmark_db
def test_search_khong_phan_biet_hoa_thuong(db, admin_tok, sample_docs):
    _, token = admin_tok
    h = {"Authorization": f"Bearer {token}"}
    assert _client().get("/api/v1/articles?q=BÀI VIẾT TEST", headers=h).json()["total"] >= 1
    assert _client().get("/api/v1/articles?q=nguồn test", headers=h).json()["total"] >= 1


@pytestmark_db
def test_loc_danh_muc_va_ket_hop(db, admin_tok, sample_docs):
    _, token = admin_tok
    cat, _ = sample_docs
    h = {"Authorization": f"Bearer {token}"}
    assert _client().get(f"/api/v1/articles?category_id={cat.id}", headers=h).json()["total"] == 3
    r = _client().get("/api/v1/articles?category_id=999999", headers=h)
    assert r.status_code == 200 and r.json()["total"] == 0


@pytestmark_db
def test_pagination_format(db, admin_tok, sample_docs):
    _, token = admin_tok
    cat, _ = sample_docs
    h = {"Authorization": f"Bearer {token}"}
    data = _client().get(f"/api/v1/articles?category_id={cat.id}&page=1&page_size=6", headers=h).json()
    assert data["page"] == 1 and data["page_size"] == 6 and data["total"] == 3


@pytestmark_db
def test_categories_chi_dem_approved(db, admin_tok, sample_docs):
    _, token = admin_tok
    cat, _ = sample_docs
    data = _client().get("/api/v1/articles/categories", headers={"Authorization": f"Bearer {token}"}).json()
    matched = [c for c in data if c["id"] == cat.id]
    assert len(matched) == 1 and matched[0]["article_count"] == 3


@pytestmark_db
def test_thieu_source_url_category_approved_at(db, admin_tok):
    from app.models import Document
    admin, token = admin_tok
    doc = Document(title="Bài không danh mục", raw_text="Nội dung", status="APPROVED",
                   source_url=None, source_name=None, category_id=None,
                   uploaded_by=admin.id, approved_at=None)
    db.add(doc); db.commit()
    try:
        items = _client().get("/api/v1/articles?q=Bài không danh mục",
                              headers={"Authorization": f"Bearer {token}"}).json()["items"]
        m = [i for i in items if i["title"] == "Bài không danh mục"]
        assert len(m) == 1
        assert m[0]["category"] is None and m[0]["source_url"] is None and m[0]["approved_at"] is None
    finally:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(doc.id)})
        db.commit()


@pytestmark_db
def test_expert_review_assign_category(db, admin_tok, sample_docs):
    from app.models import Document
    admin, token = admin_tok
    cat, _ = sample_docs
    doc = Document(
        title="Bài test review category",
        raw_text="Nội dung bài viết mẫu dài hơn một trăm ký tự để đủ điều kiện kiểm tra của hệ thống.",
        status="PENDING",
        source_url=None,
        source_name=None,
        category_id=None,
        uploaded_by=admin.id,
    )
    db.add(doc)
    db.commit()
    try:
        res = _client().patch(
            f"/api/v1/expert/documents/{doc.id}/review",
            headers={"Authorization": f"Bearer {token}"},
            json={"status": "APPROVED", "category_id": cat.id},
        )
        assert res.status_code == 200
        assert res.json()["category_id"] == cat.id
        db.refresh(doc)
        assert doc.status == "APPROVED"
        assert doc.category_id == cat.id
    finally:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(doc.id)})
        db.commit()


@pytestmark_db
def test_expert_update_approved_document_category(db, admin_tok, sample_docs):
    from app.models import Document
    admin, token = admin_tok
    cat, _ = sample_docs
    doc = Document(
        title="Bài test update category đã duyệt",
        raw_text="Nội dung bài viết mẫu dài hơn một trăm ký tự để đủ điều kiện kiểm tra của hệ thống.",
        status="APPROVED",
        source_url=None,
        source_name=None,
        category_id=None,
        uploaded_by=admin.id,
    )
    db.add(doc)
    db.commit()
    try:
        # Patch category
        res = _client().patch(
            f"/api/v1/expert/documents/{doc.id}/category",
            headers={"Authorization": f"Bearer {token}"},
            json={"category_id": cat.id},
        )
        assert res.status_code == 200
        assert res.json()["category_id"] == cat.id
        db.refresh(doc)
        assert doc.category_id == cat.id

        # Patch remove category (set to null)
        res2 = _client().patch(
            f"/api/v1/expert/documents/{doc.id}/category",
            headers={"Authorization": f"Bearer {token}"},
            json={"category_id": None},
        )
        assert res2.status_code == 200
        assert res2.json()["category_id"] is None
        db.refresh(doc)
        assert doc.category_id is None
    finally:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(doc.id)})
        db.commit()


@pytestmark_db
def test_upload_bai_bao_co_source_va_doc_chi_tiet_trong_app(db, admin_tok, expert_tok, sample_docs, monkeypatch):
    from app.routers import expert as expert_router
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda doc_id: None)

    _, token = admin_tok
    cat, _ = sample_docs
    client = _client()
    content = "Hướng dẫn dinh dưỡng cân bằng cho người trưởng thành. " * 5

    res_up = client.post(
        "/api/v1/expert/documents/upload",
        headers={"Authorization": f"Bearer {expert_tok[1]}"},
        data={
            "title": "Dinh dưỡng hợp lý 2026",
            "source_name": "Viện Dinh Dưỡng Quốc Gia",
            "category_id": str(cat.id),
            "raw_text": content,
        },
    )
    assert res_up.status_code == 201, res_up.text
    doc_id = res_up.json()["id"]
    assert res_up.json()["source_name"] == "Viện Dinh Dưỡng Quốc Gia"
    assert res_up.json()["status"] == "PENDING"

    try:
        # Bài PENDING chưa được đọc qua API articles
        res_pending = client.get(f"/api/v1/articles/{doc_id}", headers={"Authorization": f"Bearer {token}"})
        assert res_pending.status_code == 404

        # Duyệt bài viết
        res_rev = client.patch(
            f"/api/v1/expert/documents/{doc_id}/review",
            headers={"Authorization": f"Bearer {token}"},
            json={"status": "APPROVED"},
        )
        assert res_rev.status_code == 200

        # Đã duyệt -> đọc toàn văn thành công
        res_detail = client.get(f"/api/v1/articles/{doc_id}", headers={"Authorization": f"Bearer {token}"})
        assert res_detail.status_code == 200, res_detail.text
        body = res_detail.json()
        assert body["title"] == "Dinh dưỡng hợp lý 2026"
        assert body["source_name"] == "Viện Dinh Dưỡng Quốc Gia"
        assert content.strip() in body["content"]
    finally:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(doc_id)})
        db.commit()


@pytestmark_db
def test_crawl_endpoints_bi_vo_hieu_hoa(db, expert_tok):
    _, token = expert_tok
    client = _client()
    r1 = client.post(
        "/api/v1/expert/documents/crawl",
        headers={"Authorization": f"Bearer {token}"},
        json={"urls": ["https://example.com"]},
    )
    assert r1.status_code == 410
    r2 = client.get("/api/v1/expert/crawl-sources", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 410


@pytestmark_db
def test_chi_tiet_chan_bai_rejected_pending_va_da_xoa(db, admin_tok, sample_docs):
    from app.models import Document
    admin, token = admin_tok
    cat, docs = sample_docs
    rejected = Document(title="Bài bị từ chối", raw_text="Rejected " * 30, status="REJECTED",
                        category_id=cat.id, uploaded_by=admin.id)
    db.add(rejected); db.commit()
    try:
        client = _client()
        h = {"Authorization": f"Bearer {token}"}
        pending, deleted = docs[3], docs[4]
        for d in (rejected, pending, deleted):
            assert client.get(f"/api/v1/articles/{d.id}", headers=h).status_code == 404
        assert client.get(f"/api/v1/articles/{docs[0].id}", headers=h).status_code == 200
        # id sai định dạng / không tồn tại / chưa đăng nhập
        assert client.get("/api/v1/articles/khong-phai-uuid", headers=h).status_code == 422
        assert client.get(f"/api/v1/articles/{uuid.uuid4()}", headers=h).status_code == 404
        assert client.get(f"/api/v1/articles/{docs[0].id}").status_code == 401
    finally:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(rejected.id)})
        db.commit()


def test_display_source_fallback():
    from app.routers.articles import display_source
    assert display_source("Bộ Y Tế", "https://moh.gov.vn/a") == "Bộ Y Tế"
    assert display_source(None, "https://www.vinmec.com/vi/tin-tuc/abc") == "vinmec.com"
    assert display_source("   ", "http://suckhoedoisong.vn/x") == "suckhoedoisong.vn"
    assert display_source(None, None) is None
    assert display_source("", "khong-phai-url") is None


@pytestmark_db
def test_bai_cu_chi_co_source_url_doc_duoc_va_co_nguon_hien_thi(db, admin_tok):
    """Bài APPROVED cũ (trước khi bắt buộc nguồn) chỉ có source_url, raw_text rỗng: không crash."""
    from app.models import Document
    admin, token = admin_tok
    doc = Document(title="Bài cũ chỉ có URL", raw_text=None, status="APPROVED",
                   source_name=None, source_url="https://www.who.int/vi/news/item/1",
                   uploaded_by=admin.id, approved_at=None)
    db.add(doc); db.commit()
    try:
        client = _client()
        h = {"Authorization": f"Bearer {token}"}
        r = client.get(f"/api/v1/articles/{doc.id}", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["source_name"] is None
        assert body["display_source"] == "who.int"
        assert body["content"] == "" and body["excerpt"] == ""
        items = client.get("/api/v1/articles?q=Bài cũ chỉ có URL", headers=h).json()["items"]
        assert [i["display_source"] for i in items if i["id"] == str(doc.id)] == ["who.int"]
    finally:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": str(doc.id)})
        db.commit()


def test_chuan_hoa_pdf_ngat_dong_so_trang_va_bullet():
    """File .pdf bị ngắt dòng cứng, dính số trang và bullet • được nối đoạn và định dạng sạch."""
    from app.services.doc_upload import normalize_extracted_text

    raw_pdf = (
        "\ufeffDinh dưỡng cho người cao tuổi giúp tăng\n"
        "cường sức đề kháng tự nhiên.\n"
        "Trang 2/10\n"
        "- 3 -\n"
        "1. Nguyên tắc cơ bản\n"
        "• Ăn đa dạng thực phẩm mỗi ngày\n"
        "• Uống đủ nước sạch\n"
        "▪ Hạn chế muối dưới 5g mỗi ngày\x00\ufffd"
    )
    cleaned = normalize_extracted_text(raw_pdf, ext=".pdf")
    assert "\ufeff" not in cleaned
    assert "\x00" not in cleaned
    assert "Trang 2/10" not in cleaned
    assert "- 3 -" not in cleaned
    assert "Dinh dưỡng cho người cao tuổi giúp tăng cường sức đề kháng tự nhiên." in cleaned
    assert "\n\n1. Nguyên tắc cơ bản\n" in cleaned
    assert "- Ăn đa dạng thực phẩm mỗi ngày" in cleaned
    assert "- Uống đủ nước sạch" in cleaned
    assert "- Hạn chế muối dưới 5g mỗi ngày" in cleaned


def test_chuan_hoa_txt_bom_bullet_va_tieu_de():
    """File .txt có UTF-8 BOM, bullet • và tiêu đề 1. ... được chuẩn hóa sạch, giữ nguyên dấu tiếng Việt."""
    from app.services.doc_upload import normalize_extracted_text

    raw_txt = (
        "\ufeffHướng dẫn ăn uống lành mạnh\r\n"
        "Dòng mô tả ngắn có chủ đích\r\n"
        "1. Khẩu phần hằng ngày\r\n"
        "• Rau xanh và trái cây tươi\r\n"
        "● Đạm nạc từ cá và đậu\r\n"
        "\r\n\r\n\r\n"
        "2. Lưu ý uống nước"
    )
    cleaned = normalize_extracted_text(raw_txt, ext=".txt")
    assert not cleaned.startswith("\ufeff")
    assert "\r" not in cleaned
    assert "\n\n\n" not in cleaned
    assert "Hướng dẫn ăn uống lành mạnh\nDòng mô tả ngắn có chủ đích" in cleaned
    assert "\n\n1. Khẩu phần hằng ngày\n" in cleaned
    assert "- Rau xanh và trái cây tươi" in cleaned
    assert "- Đạm nạc từ cá và đậu" in cleaned
    assert "\n\n2. Lưu ý uống nước" in cleaned


def test_chuan_hoa_md_giu_nguyen_heading_va_bang():
    """File .md có sẵn heading ## và bảng Markdown được giữ nguyên vẹn cấu trúc."""
    from app.services.doc_upload import normalize_extracted_text

    raw_md = (
        "\ufeff## Bảng nhu cầu năng lượng\n\n"
        "| Cột 1 | Cột 2 |\n"
        "| --- | --- |\n"
        "| Nam | 2500 kcal |\n"
        "| Nữ | 2000 kcal |\n\n"
        "- Mục một\n"
        "- Mục hai"
    )
    cleaned = normalize_extracted_text(raw_md, ext=".md")
    assert not cleaned.startswith("\ufeff")
    assert "## Bảng nhu cầu năng lượng\n\n| Cột 1 | Cột 2 |\n| --- | --- |\n| Nam | 2500 kcal |\n| Nữ | 2000 kcal |" in cleaned
    assert "- Mục một\n- Mục hai" in cleaned


def test_loc_rac_bai_bao_web_cu():
    """Bài báo web cũ có breadcrumb đầu bài + popup Cookie/Hotline cuối bài được lọc sạch rác."""
    from app.routers.articles import make_excerpt
    from app.services.article_cleaner import clean_article_content

    raw_web = (
        "Trang chủ\n"
        "Chuyên trang sức khoẻ\n"
        "≡\n"
        "Mục lục\n"
        "Bài viết được viết bởi ThS.BS Nguyễn Văn A\n"
        "• Uống đủ nước giúp trao đổi chất tốt hơn.\n\n"
        "Đặt lịch qua App - MyVinmec\n"
        "Cổng dịch vụ CSKH 24/7\n"
        "Vinmec Đà Nẵng - 0236 3711 111\n"
        "Tùy chỉnh cookie\n"
        "Chấp nhận tất cả"
    )
    cleaned = clean_article_content(raw_web)
    assert "Trang chủ" not in cleaned
    assert "Chuyên trang sức khoẻ" not in cleaned
    assert "Mục lục" not in cleaned
    assert "Đặt lịch qua App" not in cleaned
    assert "Tùy chỉnh cookie" not in cleaned
    assert "Vinmec Đà Nẵng" not in cleaned
    assert "Bài viết được viết bởi ThS.BS Nguyễn Văn A" in cleaned
    assert "- Uống đủ nước giúp trao đổi chất tốt hơn." in cleaned
    assert "Trang chủ" not in make_excerpt(cleaned)


def test_indexer_loc_rac_footer_cookie_truoc_khi_cat_chunk(monkeypatch):
    """Indexer loại bỏ rác breadcrumb/footer/cookie trước khi cắt chunk, giữ nguyên nội dung y khoa và raw_text gốc."""
    from types import SimpleNamespace
    from app.services import indexer

    raw_goc = (
        "Trang chủ\n"
        "Chuyên trang sức khoẻ\n"
        "Mục lục\n"
        "Vitamin D giúp hấp thu canxi và duy trì mật độ xương ổn định.\n\n"
        "Đặt lịch qua App - MyVinmec\n"
        "Cổng dịch vụ CSKH 24/7\n"
        "Vinmec Đà Nẵng - 0236 3711 111\n"
        "Tùy chỉnh cookie\n"
        "Chấp nhận tất cả"
    )
    doc = SimpleNamespace(
        id=uuid.uuid4(),
        title="Vai trò của Vitamin D",
        source_name="Vinmec",
        source_url="https://www.vinmec.com/vi/tin-tuc/vitamin-d",
        raw_text=raw_goc,
    )
    saved_chunks = []

    class _Query:
        def __init__(self, model):
            self.model = model

        def filter(self, *args, **kwargs):
            return self

        def first(self):
            return doc

        def delete(self):
            return 0

    class _FakeSession:
        def query(self, model):
            return _Query(model)

        def flush(self):
            pass

        def add_all(self, items):
            saved_chunks.extend(items)

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(indexer, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(indexer, "get_embedding", lambda text, timeout=300.0: [0.1] * 4)

    indexer._index_mot_tai_lieu(str(doc.id))

    assert len(saved_chunks) >= 1
    combined = "\n".join(c.content for c in saved_chunks)
    assert "Vitamin D giúp hấp thu canxi và duy trì mật độ xương ổn định." in combined
    assert "Đặt lịch qua App" not in combined
    assert "Tùy chỉnh cookie" not in combined
    assert "Vinmec Đà Nẵng" not in combined
    assert "Trang chủ" not in combined
    assert doc.raw_text == raw_goc
