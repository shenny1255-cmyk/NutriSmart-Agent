"""100 bài đọc bổ sung cho kho bài viết và kho tri thức của trợ lý AI."""
import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.models import DocCategory, DocChunk, Document
from app.services import source_library
from scripts import index_documents


@pytest.fixture
def db_session():
    """Phiên DB luôn rollback; bỏ qua test khi PostgreSQL không chạy."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db.close()
        pytest.skip("Cần PostgreSQL")
    yield db
    db.rollback()
    db.close()


def _articles():
    return [s for key, s in source_library.SOURCES.items() if key.startswith("MLP_")]


def test_du_100_bai_co_nguon_goc_va_khong_gan_link():
    articles = _articles()
    assert len(articles) >= 100
    assert len({a["title"] for a in articles}) == len(articles)
    for a in articles:
        assert a["publisher"].startswith("MedlinePlus"), a["doc_id"]
        assert a["organization"] and a["year"] and a["topics"], a["doc_id"]
        assert a["category_slug"] in ("huong-dan-dinh-duong", "nghien-cuu-y-khoa"), a["doc_id"]
        assert a["content"].startswith(a["highlight"]), a["doc_id"]
        assert "không thay thế tư vấn y tế" in a["content"], a["doc_id"]
        assert "http" not in a["content"], a["doc_id"]
        assert len(a["content"]) >= 350, a["doc_id"]
        data = source_library.with_attribution(a)
        assert data["organization"] == a["organization"], a["doc_id"]


def test_seed_xep_bai_vao_danh_muc(db_session):
    source_library.seed_medical_sources(db_session)
    doc = db_session.query(Document).filter(
        Document.source_name == "Kho nguồn nội bộ HealthyRoute [MLP_NUTRITION]").one()
    slug = db_session.query(DocCategory.slug).filter(DocCategory.id == doc.category_id).scalar()
    assert slug == "huong-dan-dinh-duong"
    assert doc.status == "APPROVED" and doc.source_organization


def test_chi_index_bai_da_duyet_con_thieu_embedding(db_session):
    thieu = Document(title="Thiếu", raw_text="nội dung", status="APPROVED")
    chua_vector = Document(title="Chưa có vector", raw_text="nội dung", status="APPROVED")
    du = Document(title="Đủ", raw_text="nội dung", status="APPROVED")
    cho_duyet = Document(title="Chờ", raw_text="nội dung", status="PENDING")
    db_session.add_all([thieu, chua_vector, du, cho_duyet])
    db_session.flush()
    db_session.add(DocChunk(document_id=chua_vector.id, chunk_index=0, content="x", embedding=None))
    db_session.add(DocChunk(document_id=du.id, chunk_index=0, content="x", embedding=[0.1] * 1024))
    db_session.flush()

    ids = set(index_documents.pending_ids(db_session))

    assert {thieu.id, chua_vector.id} <= ids
    assert du.id not in ids and cho_duyet.id not in ids
