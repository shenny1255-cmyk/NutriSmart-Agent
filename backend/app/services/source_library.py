"""Kho tài liệu y tế NỘI BỘ dùng cho nút "Xem nguồn".

Nội dung là bản tóm tắt do nhóm soạn từ khuyến nghị công khai; KHÔNG cào web ngoài lúc chạy.
Mỗi nguồn có `highlight` = đoạn quan trọng nhất để giao diện tô sáng và tự cuộn tới.
Chuyên viên cần đối chiếu bản gốc (field `reference`) trước khi dùng cho báo cáo chính thức.
"""
from __future__ import annotations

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
    """Tìm nguồn nội bộ tương ứng với trích dẫn/mã cảnh báo (để hiện nút "Xem nguồn")."""
    if code in ("KCAL_LOW", "TARGET_LOW"):
        return "min-energy-intake"
    if code == "ALLERGEN":
        return "ALLERGY_BIG9"
    text = (citation or "").casefold()
    for keyword, sid in _CITATION_KEYWORDS:
        if keyword in text:
            return sid
    return None


def get_source(source_id: str) -> dict | None:
    """Tra cứu theo `source_id`, `rule_code` hoặc `doc_id`."""
    if source_id in SOURCES:
        return SOURCES[source_id]
    upper = (source_id or "").strip().upper()
    for src in SOURCES.values():
        if src.get("doc_id") == upper or src.get("rule_code") == upper:
            return src
    return None


def list_sources() -> list[dict]:
    """Liệt kê các tài liệu duy nhất trong kho nội bộ (không lặp alias)."""
    seen: set[str] = set()
    items: list[dict] = []
    for s in SOURCES.values():
        key = s.get("doc_id") or s["id"]
        if key in seen:
            continue
        seen.add(key)
        items.append({k: v for k, v in s.items() if k != "content"})
    return items


from app.services.scientific_evidence import supplement
supplement(SOURCES)
