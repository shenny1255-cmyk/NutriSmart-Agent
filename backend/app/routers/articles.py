"""Kho bài viết dinh dưỡng - chỉ-đọc, chỉ hiển thị tài liệu APPROVED."""

import re
from typing import Optional
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.deps import get_db, get_current_user
from app.models import User, Document, DocCategory
from app.services import source_library
from app.services.article_cleaner import noi_dung_hien_thi
from app.schemas import ArticleOut, ArticleDetailOut, ArticleCategoryOut, ArticleListOut

router = APIRouter(prefix="/articles", tags=["articles"])
EXPERT_CORRECTION_SOURCE = "Đính chính chuyên môn HealthyRoute"
# Mọi nguồn đính chính chỉ dùng cho RAG, không hiện ở Kho bài viết. Giữ cả tên nguồn cũ
# vì bản ghi tạo trước đây có thể chứa nguyên văn câu hỏi của người dùng.
EXPERT_CORRECTION_SOURCES = (
    EXPERT_CORRECTION_SOURCE,
    "Đính chính chuyên môn NutriSmart",
    "Chuyên gia dinh dưỡng HealthyRoute (Đính chính hội thoại)",
    "Chuyên gia dinh dưỡng NutriSmart (Đính chính hội thoại)",
)


def _public_articles_query(db: Session):
    return db.query(Document).filter(
        Document.status == "APPROVED",  # type: ignore
        Document.deleted_at.is_(None),  # type: ignore
        (Document.source_name.is_(None)) | (Document.source_name.notin_(EXPERT_CORRECTION_SOURCES)),  # type: ignore
    )


def make_excerpt(raw_text: str | None, max_len: int = 220) -> str:
    """Tạo đoạn giới thiệu ngắn từ raw_text."""
    if not raw_text:
        return ""
    # Bảng: bỏ dòng kẻ | --- | và dấu | giữa các ô
    dong_chu = []
    for dong in raw_text.split("\n"):
        gon = dong.strip()
        if gon.startswith("|"):
            if set(gon) <= set("|-: "):
                continue
            dong = gon.replace("|", " ")
        dong_chu.append(dong)
    text = "\n".join(dong_chu)
    # Bỏ ảnh và ký hiệu markdown để đoạn giới thiệu đọc như văn bản thường
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"(?m)^\s{0,3}(#{1,6}\s+|[-*+]\s+|\d+\.\s+|>\s?)", "", text)
    text = re.sub(r"(\*\*|__|`)", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    # Cắt tại ranh giới từ gần nhất không vượt quá max_len
    truncated = text[:max_len]
    last_space = truncated.rfind(" ")
    if last_space > 0:
        truncated = truncated[:last_space]
    return truncated + "…"


def reading_minutes(raw_text: str | None) -> int:
    """Số phút đọc ước tính, khoảng 200 chữ mỗi phút."""
    so_chu = len(re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", raw_text or "").split())
    return max(1, round(so_chu / 200))


def media_fields(doc: Document) -> dict:
    """Tóm tắt, ảnh bìa, nguồn ảnh, phút đọc; đoạn giới thiệu ưu tiên tóm tắt chuyên gia viết."""
    summary = (doc.summary or "").strip() or None
    noi_dung = noi_dung_hien_thi(doc.raw_text, doc.source_url)
    return {
        "excerpt": summary or make_excerpt(noi_dung),
        "summary": summary,
        "cover_image_url": doc.cover_image_url,
        "image_credit": doc.image_credit,
        "reading_minutes": reading_minutes(noi_dung),
    }


# Bài chỉ dẫn liên kết tới tài liệu ngoài: tác giả và nơi xuất bản lấy từ trang bìa của tài liệu
LINKED_SOURCES = {
    "https://www.fao.org/fileadmin/templates/food_composition/documents/pdf/VTN_FCT_2007.pdf": (
        "Nguyễn Công Khẩn, Hà Thị Anh Đào và ban biên soạn",
        "Viện Dinh dưỡng (Bộ Y tế), Nhà xuất bản Y học",
    ),
}


def article_citation_line(doc) -> str:
    """Dòng nguồn thống nhất cho thẻ và trang đọc: Tên bài — Tác giả — Tổ chức."""
    internal = source_library.citation(doc.source_name)
    if internal:
        return internal["citation_line"]
    if linked := LINKED_SOURCES.get(doc.source_url or ""):
        return source_library.citation_line(doc.title, *linked)
    return source_library.citation_line(doc.title, doc.author_name, display_source(doc.source_name, doc.source_url))


def display_source(source_name: str | None, source_url: str | None) -> str | None:
    """Tên nguồn để hiển thị: ưu tiên source_name; bài cũ chỉ có URL thì lấy tên miền."""
    ten = (source_name or "").strip()
    if trich_dan := source_library.citation(ten):
        return trich_dan["author"] or trich_dan["title"]  # không hiện mã tài liệu nội bộ
    if ten:
        return ten
    if not source_url:
        return None
    host = (urlparse(source_url.strip()).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host or None


@router.get("", response_model=ArticleListOut)
def list_articles(
    q: Optional[str] = Query(None, max_length=100),
    category_id: Optional[int] = Query(None, gt=0),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=6, le=48),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Danh sách bài viết đã được phê duyệt, có phân trang."""
    base = _public_articles_query(db)

    if q:
        pattern = f"%{q}%"
        # escape ký tự LIKE để tìm kiếm đúng nghĩa đen (%, _)
        escape = lambda s: s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")  # noqa: E731
        pattern = f"%{escape(q)}%"
        base = base.filter(
            func.lower(func.f_unaccent(Document.title)).like(func.lower(func.f_unaccent(pattern)), escape="\\")
            | func.lower(func.f_unaccent(Document.source_name)).like(func.lower(func.f_unaccent(pattern)), escape="\\")
        )

    if category_id is not None:
        base = base.filter(Document.category_id == category_id)  # type: ignore

    total = base.count()

    docs = (
        base.order_by(
            Document.approved_at.desc().nullslast(),  # type: ignore
            Document.created_at.desc(),  # type: ignore
            Document.id.desc(),  # type: ignore
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Lấy danh mục trong một query riêng để tránh N+1
    cat_ids = {d.category_id for d in docs if d.category_id is not None}
    cats = {}
    if cat_ids:
        for c in db.query(DocCategory).filter(DocCategory.id.in_(cat_ids)).all():  # type: ignore
            cats[c.id] = {"id": c.id, "name": c.name, "slug": c.slug}

    items = [
        ArticleOut(
            id=d.id,
            title=d.title,
            **media_fields(d),
            source_name=d.source_name,
            source_url=d.source_url,
            display_source=display_source(d.source_name, d.source_url),
            citation_line=article_citation_line(d),
            category=cats.get(d.category_id),
            approved_at=d.approved_at,
        )
        for d in docs
    ]

    return ArticleListOut(items=items, total=total, page=page, page_size=page_size)


@router.get("/categories", response_model=list[ArticleCategoryOut])
def article_categories(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Danh mục có ít nhất một bài viết đã phê duyệt."""
    rows = (
        db.query(
            DocCategory.id,
            DocCategory.name,
            DocCategory.slug,
            func.count(Document.id).label("article_count"),
        )
        .join(Document, Document.category_id == DocCategory.id)  # type: ignore
        .filter(
            Document.status == "APPROVED",  # type: ignore
            Document.deleted_at.is_(None),  # type: ignore
            (Document.source_name.is_(None)) | (Document.source_name.notin_(EXPERT_CORRECTION_SOURCES)),  # type: ignore
        )
        .group_by(DocCategory.id, DocCategory.name, DocCategory.slug)
        .order_by(DocCategory.name)
        .all()
    )
    return [
        ArticleCategoryOut(id=r.id, name=r.name, slug=r.slug, article_count=r.article_count)
        for r in rows
    ]


# Đặt SAU "/categories": FastAPI so khớp route theo thứ tự, đặt trước thì "categories" bị hiểu là id
@router.get("/{article_id}", response_model=ArticleDetailOut)
def get_article_detail(
    article_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Chi tiết bài viết đã được phê duyệt để đọc trực tiếp trong ứng dụng."""
    doc = (
        _public_articles_query(db)
        .filter(Document.id == article_id)  # type: ignore
        .first()
    )
    if not doc:
        raise HTTPException(404, "Không tìm thấy bài viết")

    category = None
    if doc.category_id is not None:
        cat = db.query(DocCategory).filter(DocCategory.id == doc.category_id).first()  # type: ignore
        if cat:
            category = {"id": cat.id, "name": cat.name, "slug": cat.slug}

    content = noi_dung_hien_thi(doc.raw_text, doc.source_url)  # type: ignore
    citation = source_library.citation(doc.source_name)  # type: ignore
    if citation:
        content = source_library.strip_internal_footer(content)

    return ArticleDetailOut(
        id=doc.id,  # type: ignore
        title=doc.title,  # type: ignore
        **media_fields(doc),
        content=content,
        source_name=doc.source_name,  # type: ignore
        source_url=doc.source_url,  # type: ignore
        display_source=display_source(doc.source_name, doc.source_url),  # type: ignore
        source_citation=citation,
        citation_line=article_citation_line(doc),
        category=category,  # type: ignore
        approved_at=doc.approved_at,  # type: ignore
        created_at=doc.created_at,  # type: ignore
    )


article_detail = get_article_detail



@router.get("/{article_id}/translation")
def translate_public_article(
    article_id: UUID,
    language: str = Query(..., pattern="^(en|zh)$"),
    part: str = Query("preview", pattern="^(preview|full)$"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Machine translation of approved public articles only, using local Ollama."""
    from app.services.article_translation import translate_article
    doc = _public_articles_query(db).filter(Document.id == article_id).first()
    if doc is None:
        raise HTTPException(404, "Article not found")
    media = media_fields(doc)
    fields = {"title": doc.title, "excerpt": media["excerpt"], "summary": media["summary"]}
    if part == "full":
        fields["content"] = noi_dung_hien_thi(doc.raw_text, doc.source_url)
    # Do not hold a database connection while the model is translating.
    db.rollback()
    try:
        translated = translate_article(fields, language)
    except Exception as exc:
        # Do not log the article or model prompt. Original remains accessible.
        import logging
        logging.getLogger(__name__).warning("Article translation unavailable: %s", type(exc).__name__)
        raise HTTPException(503, "Translation unavailable") from exc
    return {"language": language, "machine_translated": True, "reviewed": False, **translated}
