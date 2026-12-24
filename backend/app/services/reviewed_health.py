"""Bản tổng hợp có phiên bản, chỉ lấy thông tin được Expert xác nhận từ bản gốc."""
from datetime import datetime, timezone
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import Literal
from datetime import date
from app.models import MedicalReview
from app.services import consent


class ClinicalProfileIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    source_label: str = Field(min_length=1, max_length=500)
    record_date: date | None = None
    conditions: list[str] = Field(default_factory=list, max_length=30)
    allergy_status: Literal['CONFIRMED', 'NONE', 'UNKNOWN'] = 'UNKNOWN'
    allergens: list[str] = Field(default_factory=list, max_length=30)
    medication_notes: str = Field(default='', max_length=2000)
    clinical_metrics: str = Field(default='', max_length=2000)
    nutrition_notes: str = Field(min_length=1, max_length=2000)
    exercise_notes: str = Field(min_length=1, max_length=2000)
    followup_notes: str = Field(default='', max_length=2000)
    review_after: date | None = None

    @field_validator('conditions', 'allergens')
    @classmethod
    def clean_terms(cls, values):
        if any(not item.strip() or len(item.strip()) > 200 for item in values):
            raise ValueError('Mỗi mục phải có nội dung, tối đa 200 ký tự.')
        return list(dict.fromkeys(item.strip() for item in values))

    @model_validator(mode='after')
    def consistent_allergies(self):
        if (self.allergy_status == 'CONFIRMED') != bool(self.allergens):
            raise ValueError('Dị ứng đã xác nhận cần tên chất; mục chưa rõ/không ghi nhận phải để trống danh sách.')
        return self


def history(db, user_id):
    rows = db.query(MedicalReview).filter(MedicalReview.user_id == user_id,
        MedicalReview.status.in_(('APPROVED', 'ADJUSTED', 'CLEARED'))).all()
    profiles = []
    for row in rows:
        profile = (row.document_assessment or {}).get('clinical_profile')
        if isinstance(profile, dict) and profile.get('confirmed') and profile.get('published_at'):
            profiles.append({**profile, 'review_id': str(row.id)})
    return sorted(profiles, key=lambda p: int(p.get('version', 0)), reverse=True)


def current(db, user):
    if not consent.has_consent(db, user.id, 'MEDICAL_REVIEW'):
        return None
    rows = history(db, user.id)
    return rows[0] if rows else None


def prepare(db, owner, actor, payload, document_ids):
    """Caller khóa chủ tài khoản và review; phiên bản chỉ được cấp trong giao dịch duyệt."""
    if not document_ids:
        raise HTTPException(422, 'Cần ít nhất một tài liệu gốc làm căn cứ xác nhận hồ sơ.')
    previous = history(db, owner.id)
    return {**payload.model_dump(mode='json'), 'confirmed': True,
            'version': int(previous[0]['version']) + 1 if previous else 1,
            'previous_review_id': previous[0]['review_id'] if previous else None,
            'document_ids': sorted(str(i) for i in document_ids),
            'published_at': datetime.now(timezone.utc).isoformat(),
            'reviewer_name': getattr(getattr(actor, 'profile', None), 'full_name', None) or 'Expert'}


def merge_into_generation(db, user, snapshot):
    """Gộp cả vào prompt và bộ lọc xác định; không ghi đè bệnh/dị ứng người dùng tự khai."""
    from app.services import medical_records
    snapshot['medical_records'] = medical_records.reference_context(db, user)
    from app.services import guardrails
    checked = guardrails.profile_from_user(user)
    for key in ('conditions', 'allergens'):
        snapshot[key] = list(dict.fromkeys(getattr(checked, key)))
    return snapshot
