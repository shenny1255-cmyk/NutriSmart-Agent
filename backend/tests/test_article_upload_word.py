"""Đăng bài: nhận PDF/Word/TXT/Markdown hoặc bài tự viết; tách chữ + ảnh từ Word, làm sạch chữ PDF,
ảnh bìa / tóm tắt / nguồn ảnh đi kèm bài và hiện ra ở trang đọc."""
import io
import uuid
import zipfile

import pytest
from sqlalchemy import text

from app.services.doc_upload import (
    LoaiFileKhongHoTro, MEDIA_PREFIX, doc_file_bai_viet, lam_sach_van_ban_pdf, loc_anh_ngoai,
)

# PNG 1x1 hợp lệ
PNG_1X1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


def _docx(with_image: bool = True) -> bytes:
    """Dựng một file .docx tối thiểu: tiêu đề mục, đoạn văn, gạch đầu dòng, chữ đậm và một ảnh."""
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    r_ns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    drawing = ""
    if with_image:
        drawing = (
            '<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
            '<wp:extent cx="952500" cy="952500"/><wp:docPr id="1" name="Anh 1" descr="Chén nước chấm pha loãng"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:nvPicPr><pic:cNvPr id="0" name="image1.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="rIdImg"/></pic:blipFill><pic:spPr/></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
        )
    body = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {w} {r_ns}><w:body>'
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Muối ẩn ở đâu</w:t></w:r></w:p>'
        '<w:p><w:r><w:t xml:space="preserve">Phần lớn muối đến từ </w:t></w:r>'
        '<w:r><w:rPr><w:b/></w:rPr><w:t>nước chấm</w:t></w:r><w:r><w:t>.</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="ListParagraph"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
        '<w:r><w:t>Nước mắm</w:t></w:r></w:p>'
        f'{drawing}'
        '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Bao nhiêu là đủ</w:t></w:r></w:p>'
        '</w:body></w:document>'
    )
    styles = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {w}>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/></w:style>'
        '</w:styles>'
    )
    numbering = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering {w}>'
        '<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rIdNum" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>'
        '<Relationship Id="rIdImg" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
        '</Relationships>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("word/document.xml", body)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/numbering.xml", numbering)
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("word/media/image1.png", PNG_1X1)
    return buf.getvalue()


@pytest.fixture
def media_dir(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))
    return tmp_path


# ---------- Bóc file ----------

def test_word_giu_tieu_de_muc_danh_sach_chu_dam_va_tach_anh(media_dir):
    kq = doc_file_bai_viet("giam-muoi.docx", _docx())
    # Heading 1 duy nhất ở đầu file là tiêu đề bài; Heading 2 thành tiêu đề mục
    assert kq.title == "Muối ẩn ở đâu" and "Muối ẩn ở đâu" not in kq.text
    assert "## Bao nhiêu là đủ" in kq.text
    assert "Phần lớn muối đến từ **nước chấm**." in kq.text
    assert "- Nước mắm" in kq.text
    assert len(kq.images) == 1 and kq.images[0].startswith(MEDIA_PREFIX)
    assert f"![Chén nước chấm pha loãng]({kq.images[0]})" in kq.text
    # Ảnh thật sự được lưu ra đĩa
    assert (media_dir / "articles" / kq.images[0].rsplit("/", 1)[1]).read_bytes() == PNG_1X1


def test_heading_1_dau_file_la_tieu_de_bai_khong_lap_trong_noi_dung(media_dir):
    from app.services.doc_upload import html_sang_markdown  # noqa: F401
    import app.services.doc_upload as du
    html = "<h1>Giảm muối mỗi ngày</h1><p>Mở đầu.</p><h2>Muối ẩn ở đâu</h2><p>Nội dung.</p>"

    class _KQ:
        value = html

    import mammoth
    orig = mammoth.convert_to_html
    mammoth.convert_to_html = lambda *a, **k: _KQ()
    try:
        kq = du._doc_docx(b"")
    finally:
        mammoth.convert_to_html = orig
    assert kq.title == "Giảm muối mỗi ngày"
    assert "Giảm muối mỗi ngày" not in kq.text
    assert kq.text.startswith("Mở đầu.") and "## Muối ẩn ở đâu" in kq.text


def test_tu_choi_dinh_dang_ngoai_pdf_word_txt_md(media_dir):
    for ten in ("anh.png", "bai.doc", "bang.csv", "khong-duoi", ""):
        with pytest.raises(LoaiFileKhongHoTro):
            doc_file_bai_viet(ten, b"abc")


def test_lam_sach_chu_pdf_noi_dong_bo_so_trang_va_header_lap():
    trang = [
        "Bản tin dinh dưỡng\nGIẢM MUỐI TRONG BỮA ĂN\nPhần lớn lượng muối chúng ta ăn không đến\ntừ lọ muối mà từ nước mắm.\n1",
        "Bản tin dinh dưỡng\n• Nước chấm\n• Dưa cà muối, giò\nchả và mì gói\n2",
        "Bản tin dinh dưỡng\nĂn nhạt dần để vị giác quen.\nTrang 3",
    ]
    out = lam_sach_van_ban_pdf(trang)
    assert "Bản tin dinh dưỡng" not in out          # header lặp mọi trang
    assert "## GIẢM MUỐI TRONG BỮA ĂN" in out        # dòng VIẾT HOA thành tiêu đề mục
    assert "Phần lớn lượng muối chúng ta ăn không đến từ lọ muối mà từ nước mắm." in out
    assert "- Nước chấm" in out and "- Dưa cà muối, giò chả và mì gói" in out
    for so_trang in ("\n1\n", "\n2\n", "Trang 3"):
        assert so_trang not in f"\n{out}\n"


def test_bo_anh_tu_link_ngoai_chi_giu_anh_cua_he_thong():
    noi_bo = f"{MEDIA_PREFIX}abc.png"
    raw = f"Đoạn văn.\n\n![Ảnh ngoài](https://example.com/a.jpg)\n\n![Ảnh mình]({noi_bo})"
    out = loc_anh_ngoai(raw)
    assert "example.com" not in out and f"![Ảnh mình]({noi_bo})" in out


# ---------- API ----------

def _db_up() -> bool:
    try:
        from app.database import engine
        with engine.connect() as c:
            return bool(c.execute(text("SELECT to_regclass('documents')")).scalar())
    except Exception:
        return False


pytestmark_db = pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")


@pytest.fixture
def expert():
    from app.database import SessionLocal
    from app.deps import get_current_user
    from app.main import app
    from app.models import User

    db = SessionLocal()
    user = User(email=f"exp-{uuid.uuid4().hex[:8]}@test.local", password_hash="x", role="EXPERT")
    db.add(user)
    db.commit()
    db.refresh(user)
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield db, user
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        db.execute(text("DELETE FROM documents WHERE uploaded_by = :u"), {"u": str(user.id)})
        db.execute(text("DELETE FROM audit_logs WHERE actor_id = :u"), {"u": str(user.id)})
        db.execute(text("DELETE FROM users WHERE id = :u"), {"u": str(user.id)})
        db.commit()
        db.close()


def _client():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


@pytestmark_db
def test_api_tach_file_word_de_soan_tiep(media_dir, expert):
    res = _client().post(
        "/api/v1/expert/documents/extract",
        files={"file": ("giam-muoi.docx", _docx(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["title_guess"] == "Muối ẩn ở đâu"
    assert "## Bao nhiêu là đủ" in body["content"]
    assert len(body["images"]) == 1


@pytestmark_db
def test_api_tach_file_txt_va_md(media_dir, expert):
    c = _client()
    res = c.post("/api/v1/expert/documents/extract",
                 files={"file": ("giam-muoi.txt", "\ufeffĂn nhạt\r\n• Giảm muối".encode("utf-8"), "text/plain")})
    assert res.status_code == 200, res.text
    assert res.json()["content"] == "Ăn nhạt\n- Giảm muối"
    assert res.json()["title_guess"] == "giam muoi"

    md = "# Năng lượng\n\n## Bảng\n\n| Nhóm | kcal |\n| --- | --- |\n| Nam | 2500 |"
    res = c.post("/api/v1/expert/documents/extract", files={"file": ("a.md", md.encode("utf-8"), "text/markdown")})
    assert res.status_code == 200, res.text
    assert res.json()["content"] == md and res.json()["title_guess"] == "Năng lượng"


@pytestmark_db
def test_api_tu_choi_file_sai_bang_ma_va_sai_dinh_dang(media_dir, expert):
    c = _client()
    for ten, du_lieu in (("a.txt", b"\xe1\xba"), ("a.csv", b"abc")):
        res = c.post("/api/v1/expert/documents/extract", files={"file": (ten, du_lieu, "text/plain")})
        assert res.status_code == 400


@pytestmark_db
def test_dang_file_md_roi_doc_lai_giu_nguyen_bang_va_so_lieu(media_dir, expert, monkeypatch):
    """Tải .md → duyệt → đọc: bảng, số mũ, đoạn nhắc Vinmec đều còn nguyên."""
    from app.routers import expert as expert_router
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda doc_id: None)
    md = (
        "Vinmec Đà Nẵng phối hợp tổ chức hội thảo dinh dưỡng cho người cao tuổi tại địa phương.\n\n"
        "| Nhóm | Mật độ |\n| --- | --- |\n| Sữa chua | 10⁵ CFU/g |\n\nBMI chuẩn 22 kg/m², dùng 1½ thìa dầu."
    )
    c = _client()
    res = c.post("/api/v1/expert/documents/upload",
                 data={"title": "Bài markdown", "source_name": "Chuyên gia"},
                 files={"file": ("a.md", md.encode("utf-8"), "text/markdown")})
    assert res.status_code == 201, res.text
    doc_id = res.json()["id"]
    from app.deps import get_current_user
    from app.main import app
    actor = app.dependency_overrides[get_current_user]()
    previous_role = actor.role
    actor.role = 'ADMIN'
    try:
        assert c.patch(f"/api/v1/expert/documents/{doc_id}/review", json={"status": "APPROVED"}).status_code == 200
    finally:
        actor.role = previous_role
    assert c.get(f"/api/v1/articles/{doc_id}").json()["content"] == md


@pytestmark_db
def test_bai_web_cu_xem_truoc_va_index_rag_dung_noi_dung_da_loc(expert, monkeypatch):
    from app.models import DocChunk, Document
    from app.services import indexer
    monkeypatch.setattr(indexer, "get_embedding", lambda *a, **k: None)
    db, user = expert
    doc = Document(
        title="Bài web cũ", source_name="Vinmec", source_url=f"https://vinmec.com/{uuid.uuid4().hex}",
        raw_text="Trang chủ\n≡ Mục lục\nGiảm muối mỗi ngày.\nĐặt lịch qua App - MyVinmec\nTùy chỉnh cookie",
        status="PENDING", uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    xem = _client().get(f"/api/v1/expert/documents/{doc.id}/preview").json()
    assert "cookie" in xem["raw_text"]          # bản gốc trong DB không đổi
    assert "Giảm muối" in xem["estimated_chunks"][0]["content"]
    assert "cookie" not in xem["estimated_chunks"][0]["content"]

    indexer.run_indexing_pipeline(str(doc.id))
    db.expire_all()
    chunks = db.query(DocChunk).filter(DocChunk.document_id == doc.id).all()
    assert len(chunks) == 1
    assert "Giảm muối" in chunks[0].content and "cookie" not in chunks[0].content


@pytestmark_db
def test_api_tai_anh_chi_nhan_anh_that(media_dir, expert):
    c = _client()
    ok = c.post("/api/v1/expert/documents/images", files={"file": ("bia.png", PNG_1X1, "image/png")})
    assert ok.status_code == 201 and ok.json()["url"].startswith(MEDIA_PREFIX)
    gia = c.post("/api/v1/expert/documents/images", files={"file": ("bia.png", b"khong phai anh", "image/png")})
    assert gia.status_code == 400


@pytestmark_db
def test_bai_co_anh_bat_buoc_ghi_nguon_anh_va_hien_o_trang_doc(media_dir, expert, monkeypatch):
    from app.routers import expert as expert_router
    monkeypatch.setattr(expert_router, "run_indexing_pipeline", lambda doc_id: None)
    db, _ = expert
    c = _client()
    cover = c.post("/api/v1/expert/documents/images", files={"file": ("bia.png", PNG_1X1, "image/png")}).json()["url"]
    noi_dung = "## Muối ẩn ở đâu\n\n" + "Phần lớn muối đến từ nước chấm và đồ chế biến sẵn. " * 4

    thieu_nguon = c.post("/api/v1/expert/documents", json={
        "title": "Giảm muối", "source_name": "Chuyên gia NutriSmart", "content": noi_dung,
        "cover_image_url": cover,
    })
    assert thieu_nguon.status_code == 400
    assert "nguồn ảnh" in thieu_nguon.json()["detail"].lower()

    link_la = c.post("/api/v1/expert/documents", json={
        "title": "Giảm muối", "source_name": "Chuyên gia NutriSmart", "content": noi_dung,
        "cover_image_url": "https://example.com/a.jpg", "image_credit": "Ảnh mạng",
    })
    assert link_la.status_code == 400

    res = c.post("/api/v1/expert/documents", json={
        "title": "Giảm muối", "source_name": "Chuyên gia NutriSmart", "content": noi_dung,
        "summary": "Phần lớn muối đến từ nước chấm, giảm dần là quen.",
        "cover_image_url": cover, "image_credit": "Ảnh: NutriSmart",
    })
    assert res.status_code == 201, res.text
    doc_id = res.json()["id"]
    from app.deps import get_current_user
    from app.main import app
    actor = app.dependency_overrides[get_current_user]()
    previous_role = actor.role
    actor.role = 'ADMIN'
    try:
        assert c.patch(f"/api/v1/expert/documents/{doc_id}/review", json={"status": "APPROVED"}).status_code == 200
    finally:
        actor.role = previous_role

    detail = c.get(f"/api/v1/articles/{doc_id}").json()
    assert detail["cover_image_url"] == cover
    assert detail["image_credit"] == "Ảnh: NutriSmart"
    assert detail["summary"].startswith("Phần lớn muối")
    assert detail["excerpt"] == detail["summary"]
    assert detail["reading_minutes"] >= 1

    items = c.get("/api/v1/articles", params={"q": "Giảm muối"}).json()["items"]
    assert any(i["id"] == doc_id and i["cover_image_url"] == cover for i in items)
