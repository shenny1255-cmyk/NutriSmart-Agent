"""Kho tài liệu y tế NỘI BỘ dùng cho nút "Xem nguồn".

Nội dung là bản tóm tắt do nhóm soạn từ khuyến nghị công khai; KHÔNG cào web ngoài lúc chạy.
Mỗi nguồn có `highlight` = đoạn quan trọng nhất để giao diện tô sáng và tự cuộn tới.
Chuyên viên cần đối chiếu bản gốc (field `reference`) trước khi dùng cho báo cáo chính thức.
"""
from __future__ import annotations

import re

SOURCES: dict[str, dict] = {}

_CITATION_KEYWORDS = (
    ("cơ xương khớp", "cond-gout"),
    ("gout", "cond-gout"),
    ("gút", "cond-gout"),
    ("đái tháo đường", "cond-diabetes"),
    ("tiểu đường", "cond-diabetes"),
    ("tăng huyết áp", "cond-hypertension"),
    ("huyết áp", "cond-hypertension"),
    ("lipid", "cond-lipid"),
    ("mỡ máu", "cond-lipid"),
    ("tim mạch", "cond-lipid"),
    ("mạch vành", "cond-lipid"),
    ("gan nhiễm mỡ", "cond-fatty-liver"),
    ("thận mạn", "cond-ckd"),
    ("trào ngược", "cond-gerd"),
    ("gerd", "cond-gerd"),
    ("suy giáp", "cond-hypothyroid"),
    ("cường giáp", "cond-hyperthyroid"),
    ("hen", "cond-asthma"),
    ("copd", "cond-copd"),
    ("phổi tắc nghẽn", "cond-copd"),
    ("thiếu máu", "cond-anemia"),
    ("lo âu", "cond-anxiety"),
    ("béo phì", "cond-obesity"),
    ("dị ứng", "ALLERGY_BIG9"),
    ("allergen", "ALLERGY_BIG9"),
)


def id_for_citation(citation: str | None, code: str | None = None) -> str | None:
    """Tìm nguồn nội bộ tương ứng với trích dẫn/mã cảnh báo (để hiện nút "Xem nguồn").

    Mọi cảnh báo đều có nguồn: không khớp tài liệu y khoa nào thì dẫn tới quy tắc của ứng dụng.
    """
    if code in ("KCAL_LOW", "TARGET_LOW"):
        return "min-energy-intake"
    if code == "ALLERGEN":
        return "ALLERGY_BIG9"
    text = (citation or "").casefold()
    for keyword, sid in _CITATION_KEYWORDS:
        if keyword in text:
            return sid
    if code in ("LOW_CONFIDENCE", "NO_GROUNDING", "MULTILINGUAL_LIMIT"):
        return "ai-limits"
    if code in ("CONDITION", "KCAL_HIGH"):
        return "meal-balanced" if code == "CONDITION" else "CALC_MACRO_VN"
    return "plan-checks" if code else None


def get_source(source_id: str) -> dict | None:
    """Tra cứu theo `source_id`, `rule_code` hoặc `doc_id`."""
    if source_id in SOURCES:
        return SOURCES[source_id]
    upper = (source_id or "").strip().upper()
    for src in SOURCES.values():
        if src.get("doc_id") == upper or src.get("rule_code") == upper:
            return src
    return None


_MARKER = re.compile(r"^Kho nguồn nội bộ (?:HealthyRoute|NutriSmart) \[([^\]]+)\]$")
_SECTION = re.compile(r",\s*(mục\s+[^,]+)$", re.IGNORECASE)
_GENERIC_SECTION = "mục khuyến nghị"
COLLECTIVE_AUTHOR = "Tập thể biên soạn"
# Với các viện thuộc NIH, phần sau dấu "–" là tên chuyên mục của trang, không phải tác giả.
_NIH_PAGE = re.compile(r"^((?:NIDDK|NHLBI|NIMH) \(National Institutes of Health\)) – (.+)$")


def citation(source_name: str | None) -> dict | None:
    """Trích dẫn đọc được (tiêu đề, mục, tác giả, năm) cho bài lấy từ kho nguồn nội bộ."""
    match = _MARKER.match((source_name or "").strip())
    source = get_source(match[1]) if match else None
    if source is None:
        return None
    data = with_attribution(source)
    # Tài liệu của tổ chức không có tác giả riêng thì "author" là chính tổ chức đó.
    author = str(source.get("author") or "").strip() or data["organization"]
    return {"title": source["title"], "section": data["section"], "author": author,
            "organization": data["organization"], "citation_line": data["citation_line"],
            "year": source.get("year") or None}


def citation_line(title: str, author: str | None, organization: str | None) -> str:
    """Định dạng thống nhất: Tên bài viết — Tác giả — Tên nguồn / Tổ chức gốc."""
    return " — ".join([title, (author or "").strip() or "Chưa rõ tác giả",
                       (organization or "").strip() or "Chưa rõ nguồn"])


def with_attribution(source: dict) -> dict:
    """Bổ sung author / organization / section / citation_line cho một nguồn."""
    organization = str(source.get("organization") or source.get("publisher") or "").strip()
    section = source.get("section")
    if found := _SECTION.search(organization):
        organization = organization[:found.start()]
        if found[1].casefold() != _GENERIC_SECTION:
            section = section or found[1].capitalize()
    elif found := _NIH_PAGE.match(organization):
        organization, section = found[1], section or found[2]
    author = str(source.get("author") or "").strip() or COLLECTIVE_AUTHOR
    return {**source, "author": author, "organization": organization, "section": section or None,
            "citation_line": citation_line(source["title"], author, organization)}


def strip_internal_footer(text: str) -> str:
    """Bỏ dòng xuất xứ/mã quy tắc trong thân bài vì khối "Nguồn" đã hiển thị đầy đủ."""
    return re.sub(r"(?m)^(?:Xuất xứ tài liệu|Mã quy tắc):[^\n]*(?:\n|$)", "", text or "")


def list_sources() -> list[dict]:
    """Liệt kê các tài liệu duy nhất trong kho nội bộ (không lặp alias)."""
    seen: set[str] = set()
    items: list[dict] = []
    for s in SOURCES.values():
        key = s.get("doc_id") or s["id"]
        if key in seen:
            continue
        seen.add(key)
        items.append({k: v for k, v in with_attribution(s).items() if k != "content"})
    return items


from app.services.scientific_evidence import supplement
supplement(SOURCES)


def seed_medical_sources(db, pending_demo: int = 0) -> int:
    """Đồng bộ idempotent kho tài liệu nội bộ vào bảng `documents`.

    Chạy an toàn nhiều lần: chưa có thì thêm (`status='APPROVED'`), đã có thì cập nhật
    nội dung/tiêu đề khi catalog thay đổi mà không tạo trùng lặp.
    """
    from datetime import datetime, timezone
    from app.models import DocCategory, Document

    unique_rows: list[dict] = []
    seen: set[str] = set()
    for src in SOURCES.values():
        if src.get("review_status") not in ("DOI_CHIEU_NGUON_GOC", "QUY_TAC_UNG_DUNG"):
            continue
        key = src.get("doc_id") or src["id"]
        if key in seen:
            continue
        seen.add(key)
        unique_rows.append(src)

    pending_cutoff = max(0, len(unique_rows) - max(0, pending_demo))
    now = datetime.now(timezone.utc)
    inserted = 0

    for idx, source in enumerate(unique_rows):
        doc_key = source.get("doc_id") or source["id"]
        marker = f"Kho nguồn nội bộ HealthyRoute [{doc_key}]"
        legacy_marker = f"Kho nguồn nội bộ NutriSmart [{source['id']}]"
        existing = (
            db.query(Document)
            .filter(
                Document.source_name.in_([marker, legacy_marker]),
                Document.deleted_at.is_(None),
            )
            .first()
        )
        year_part = f" ({source['year']})" if source.get("year") else ""
        rule_part = f"\nMã quy tắc: {source['rule_code']}" if source.get("rule_code") else ""
        raw_text = (
            f"{source['content']}\n\n"
            f"Xuất xứ tài liệu: {source['publisher']}{year_part}{rule_part}\n"
            f"Ngày đối chiếu nội bộ: {source['checked_at']}"
        )
        summary_text = source.get("highlight") or None

        if existing is not None:
            if existing.title != source["title"]:
                existing.title = source["title"]
            if existing.summary != summary_text:
                existing.summary = summary_text
            if existing.source_url:
                existing.source_url = ""
            if existing.raw_text != raw_text:
                existing.raw_text = raw_text
            continue

        status = "PENDING" if idx >= pending_cutoff else "APPROVED"
        category = None
        if source.get("category_slug"):
            category = db.query(DocCategory).filter(DocCategory.slug == source["category_slug"]).first()
        db.add(
            Document(
                category_id=category.id if category else None,
                title=source["title"],
                summary=summary_text,
                source_name=marker,
                source_url="",
                status=status,
                approved_at=now if status == "APPROVED" else None,
                raw_text=raw_text,
            )
        )
        inserted += 1

    db.flush()
    return inserted
