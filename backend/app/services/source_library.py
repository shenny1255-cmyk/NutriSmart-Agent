"""Kho tài liệu y tế NỘI BỘ dùng cho nút "Xem nguồn".

Nội dung là bản tóm tắt do nhóm soạn từ khuyến nghị công khai; KHÔNG cào web ngoài lúc chạy.
Mỗi nguồn có `highlight` = đoạn quan trọng nhất để giao diện tô sáng.
Chuyên viên cần đối chiếu bản gốc (field `reference`) trước khi dùng cho báo cáo chính thức.
"""
from __future__ import annotations

SOURCES: dict[str, dict] = {}

_CITATION_KEYWORDS = (
    ("cơ xương khớp", "cond-gout"), ("gout", "cond-gout"), ("đái tháo đường", "cond-diabetes"), ("tăng huyết áp", "cond-hypertension"),
    ("lipid", "cond-lipid"), ("gan nhiễm mỡ", "cond-fatty-liver"), ("thận mạn", "cond-ckd"),
)


def id_for_citation(citation: str | None, code: str | None = None) -> str | None:
    """Tìm nguồn nội bộ tương ứng với trích dẫn của cảnh báo (để hiện nút "Xem nguồn")."""
    if code == "KCAL_LOW":
        return "min-energy-intake"
    text = (citation or "").casefold()
    for keyword, sid in _CITATION_KEYWORDS:
        if keyword in text:
            return sid
    return None


def get_source(source_id: str) -> dict | None:
    return SOURCES.get(source_id)


def list_sources() -> list[dict]:
    return [{k: v for k, v in s.items() if k != "content"} for s in SOURCES.values()]


from app.services.scientific_evidence import supplement
supplement(SOURCES)
