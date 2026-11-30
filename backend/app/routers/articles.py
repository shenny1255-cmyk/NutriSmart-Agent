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
from app.schemas import ArticleOut, ArticleDetailOut, ArticleCategoryOut, ArticleListOut

router = APIRouter(prefix="/articles", tags=["articles"])


_BREADCRUMB_INLINE = re.compile(
    r"^\s*Trang chủ\b[\s\S]{0,400}?(?:≡\s*)?Mục lục\b[:\s]*",
    re.IGNORECASE,
)
_BREADCRUMB_LINE = re.compile(
    r"^\s*(?:Trang chủ|Chuyên trang sức kho[eẻ]|Sức kho[eẻ] tổng quát|Sống kho[eẻ]|Dinh dưỡng|"
    r"Tim mạch|≡|Mục lục|Chia sẻ|In bài viết)\s*$",
    re.IGNORECASE,
)
_FOOTER_CUT = re.compile(
    r"(?:^|\n|\s{2,})(?:"
    r"Đặt lịch qua App\s*-\s*MyVinmec|"
    r"Cổng dịch vụ CSKH\s*24/7|"
    r"Tùy chỉnh cookie|"
    r"Chọn các loại cookie|"
    r"Chấp nhận tất cả|"
    r"Hệ thống bệnh viện(?:\s+Đa khoa Quốc tế)?\s+Vinmec|"
    r"Vinmec\s+(?:Times City|Central Park|Đà Nẵng|Nha Trang|Phú Quốc|Hạ Long|Hải Phòng|Cần Thơ)\b"
    r")[\s\S]*$",
    re.IGNORECASE,
)


def clean_article_content(raw_text: str | None) -> str:
    """Làm sạch rác điều hướng/cookie/footer từ các bài báo web cũ khi hiển thị (không sửa DB)."""
    if not raw_text:
        return ""
    text = raw_text.replace("\ufeff", "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()

    # 1. Cắt breadcrumb dạng một dòng ("Trang chủ ... ≡ Mục lục Bài viết được viết bởi...")
    text = _BREADCRUMB_INLINE.sub("", text, count=1).lstrip()

    # 2. Cắt các dòng breadcrumb đứng riêng ở đầu bài (dừng ngay khi gặp dòng nội dung/tác giả)
    lines = text.split("\n")
    start_idx = 0
    while start_idx < len(lines):
        line = lines[start_idx].strip()
        if not line or _BREADCRUMB_LINE.match(line):
            start_idx += 1
            continue
        break
    text = "\n".join(lines[start_idx:]).strip()

    # 3. Cắt khối footer / hotline / popup cookie ở cuối bài
    text = _FOOTER_CUT.sub("", text).strip()

    # 4. Chuẩn hóa bullet cơ bản và thu gọn dòng trống
    text = re.sub(r"(?m)^\s*[•●▪◦■]\s+", "- ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def make_excerpt(raw_text: str | None, max_len: int = 220) -> str:
    """Tạo đoạn giới thiệu ngắn từ raw_text."""
    cleaned = clean_article_content(raw_text)
    if not cleaned:
        return ""
    # Bỏ ảnh và ký hiệu markdown để đoạn giới thiệu đọc như văn bản thường
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", cleaned)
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
    return {
        "excerpt": summary or make_excerpt(doc.raw_text),
        "summary": summary,
        "cover_image_url": doc.cover_image_url,
        "image_credit": doc.image_credit,
        "reading_minutes": reading_minutes(doc.raw_text),
    }


def display_source(source_name: str | None, source_url: str | None) -> str | None:
    """Tên nguồn để hiển thị: ưu tiên source_name; bài cũ chỉ có URL thì lấy tên miền."""
    ten = (source_name or "").strip()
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
    base = (
        db.query(Document)
        .filter(Document.status == "APPROVED", Document.deleted_at.is_(None))  # type: ignore
    )

    if q:
        pattern = f"%{q}%"
        # escape ký tự LIKE để tìm kiếm đúng nghĩa đen (%, _)
        escape = lambda s: s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")  # noqa: E731
        pattern = f"%{escape(q)}%"
        base = base.filter(
            (Document.title.ilike(pattern, escape="\\")) | (Document.source_name.ilike(pattern, escape="\\"))  # type: ignore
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
        .filter(Document.status == "APPROVED", Document.deleted_at.is_(None))  # type: ignore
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
        db.query(Document)
        .filter(
            Document.id == article_id,  # type: ignore
            Document.status == "APPROVED",  # type: ignore
            Document.deleted_at.is_(None),  # type: ignore
        )
        .first()
    )
    if not doc:
        raise HTTPException(404, "Không tìm thấy bài viết")

    category = None
    if doc.category_id is not None:
        cat = db.query(DocCategory).filter(DocCategory.id == doc.category_id).first()  # type: ignore
        if cat:
            category = {"id": cat.id, "name": cat.name, "slug": cat.slug}

    return ArticleDetailOut(
        id=doc.id,  # type: ignore
        title=doc.title,  # type: ignore
        **media_fields(doc),
        content=clean_article_content(doc.raw_text),  # type: ignore
        source_name=doc.source_name,  # type: ignore
        source_url=doc.source_url,  # type: ignore
        display_source=display_source(doc.source_name, doc.source_url),  # type: ignore
        category=category,  # type: ignore
        approved_at=doc.approved_at,  # type: ignore
        created_at=doc.created_at,  # type: ignore
    )


article_detail = get_article_detail
