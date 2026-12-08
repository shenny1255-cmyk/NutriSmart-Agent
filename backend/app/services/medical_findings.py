"""Đọc bệnh nền / dị ứng từ chữ đã trích trong hồ sơ y tế (quy tắc cố định, không nhờ LLM).

Kết quả chỉ dùng để LOẠI TRỪ món ăn và bài tập kỵ; không phải chẩn đoán và không thay thế
chuyên viên duyệt khi người dùng chọn mục tiêu MEDICAL.
"""
from __future__ import annotations

import re

from sqlalchemy.orm import object_session

from app.models import MedicalAttachment
from app.services import guardrails

# Cụm đủ chắc chắn để coi là bệnh (không dùng "cholesterol" vì phiếu xét nghiệm nào cũng có).
_CONDITION_TERMS = {
    "gout": ("gout", "gút", "goutte"),
    "đái tháo đường": ("đái tháo đường", "tiểu đường"),
    "tăng huyết áp": ("tăng huyết áp", "cao huyết áp", "huyết áp cao"),
    "rối loạn lipid máu": ("rối loạn lipid", "rối loạn mỡ máu", "mỡ máu cao", "tăng cholesterol",
                           "tăng mỡ máu"),
    "gan nhiễm mỡ": ("gan nhiễm mỡ",),
    "bệnh thận mạn": ("thận mạn", "suy thận", "bệnh thận"),
}

_NEGATED_BEFORE = re.compile(
    r"(?<!\w)(?:không|chưa|loại trừ)(?!\w)(?: (?:có|bị|phát hiện|ghi nhận|thấy|mắc|tiền sử|bệnh|dị ứng|với))*\s*:?\s*$"
)
_NEGATED_AFTER = re.compile(r"^\s*[:\-]?\s*(?:không|chưa|âm tính)(?!\w)")
_FAMILY = re.compile(r"gia đình|(?<!\w)(?:bố|mẹ|cha|ông|bà|anh|chị)(?: ruột)? (?:bị|mắc)(?!\w)")
_NO_ALLERGY = re.compile(r"(?<!\w)(?:không|chưa)(?: (?:có|ghi nhận|phát hiện|thấy|bị))*(?: tiền sử)? dị ứng")


def _clauses(text: str):
    for part in re.split(r"[\n;.!?]+", text or ""):
        clause = guardrails._norm(part)
        if clause and not _FAMILY.search(clause):
            yield clause


def _affirmed(clause: str, term: str) -> bool:
    for found in guardrails._word_re(term).finditer(clause):
        if not _NEGATED_BEFORE.search(clause[:found.start()]) and not _NEGATED_AFTER.search(clause[found.end():]):
            return True
    return False


def findings_from_text(text: str) -> dict[str, list[str]]:
    conditions: list[str] = []
    allergens: list[str] = []
    groups_seen: set[str] = set()
    for clause in _clauses(text):
        for name, terms in _CONDITION_TERMS.items():
            if name not in conditions and any(_affirmed(clause, term) for term in terms):
                conditions.append(name)

        start = clause.find("dị ứng")
        if start < 0 or _NO_ALLERGY.search(clause):
            continue
        tail = clause[start:]
        for key, group in guardrails.ALLERGEN_GROUPS.items():
            if key in groups_seen:
                continue
            scan = tail
            for negative in group.negatives:
                scan = guardrails._word_re(negative).sub(" | ", scan)
            terms = sorted(set(group.aliases + group.keywords), key=len, reverse=True)
            term = next((t for t in terms if _affirmed(scan, t)), None)
            if term:
                groups_seen.add(key)
                allergens.append(term)
    return {"conditions": conditions, "allergens": allergens}


def record_findings(db, user_id) -> dict[str, list[str]]:
    rows = db.query(MedicalAttachment.extraction).filter(MedicalAttachment.user_id == user_id).all()
    text = "\n".join(
        str(page.get("text") or "")
        for (pages,) in rows
        for page in (pages or [])
        if isinstance(page, dict)
    )
    return findings_from_text(text)


def for_user(user) -> dict[str, list[str]]:
    """Dùng ở nơi chỉ có đối tượng User; user không gắn phiên DB (mock) thì coi như không có."""
    session = object_session(user) if hasattr(user, "_sa_instance_state") else None
    if session is None:
        return {"conditions": [], "allergens": []}
    return record_findings(session, user.id)
