"""Ghi nhận đồng ý xử lý dữ liệu cá nhân (Nghị định 13/2023/NĐ-CP) - kế hoạch ĐATN v2, GĐ1 + Pha 1.

Các mục đích tách riêng, người dùng tự tick (không tick sẵn):
- TERMS:            Điều khoản sử dụng + Chính sách quyền riêng tư (bắt buộc).
- HEALTH_DATA:      xử lý dữ liệu sức khỏe (dữ liệu nhạy cảm) để tính calo, gợi ý thực đơn,
                    cảnh báo an toàn (bắt buộc - thiếu thì ứng dụng không hoạt động được).
- CLOUD_AI:         gửi dữ liệu ĐÃ ẨN DANH tới AI đám mây (Google Gemini) (tùy chọn; từ chối =
                    user_profile.ai_local_only = TRUE).
- MEDICAL_REVIEW:   cho phép chuyên gia xem hồ sơ sức khỏe đã che định danh để duyệt y tế (Pha 1).
- CLOUD_AI_MEDICAL: đồng ý riêng cho phép gửi mức calo chỉ định tới AI đám mây (Pha 1).

Bảng user_consents chỉ thêm dòng; dòng mới nhất của mỗi loại là trạng thái hiện tại.
Nội dung chính sách tương ứng phiên bản: frontend/src/pages/Privacy.jsx (POLICY_VERSION).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import UserConsent

# Đổi nội dung chính sách → tăng phiên bản (và đồng bộ POLICY_VERSION ở Privacy.jsx).
CONSENT_VERSION = "1.4"
TYPES = ("TERMS", "HEALTH_DATA", "CLOUD_AI", "MEDICAL_REVIEW", "CLOUD_AI_MEDICAL")


def record(db: Session, user_id, consent_type: str, granted: bool, source: str) -> None:
    """Thêm một dòng đồng ý/rút lại. Không commit - để giao dịch của nơi gọi quyết định."""
    if consent_type not in TYPES:
        raise ValueError(f"Loại đồng ý không hợp lệ: {consent_type}")
    db.add(UserConsent(user_id=user_id, consent_type=consent_type, granted=bool(granted),
                       version=CONSENT_VERSION, source=source))


def history(db: Session, user_id) -> list[UserConsent]:
    return (db.query(UserConsent).filter(UserConsent.user_id == user_id)  # type: ignore
            .order_by(UserConsent.created_at.desc(), UserConsent.id.desc()).all())


def latest_consents(db: Session, user_id) -> dict[str, bool]:
    """Trả trạng thái đồng ý mới nhất theo từng loại của người dùng."""
    rows = history(db, user_id)
    latest: dict[str, bool] = {}
    for row in rows:
        ctype = str(row.consent_type)
        if ctype not in latest:
            latest[ctype] = bool(row.granted)
    return latest


def has_consent(db: Session, user_id, consent_type: str) -> bool:
    """Kiểm tra người dùng hiện tại đang đồng ý một loại consent cụ thể hay không."""
    row = (
        db.query(UserConsent.granted)
        .filter(
            UserConsent.user_id == user_id,  # type: ignore
            UserConsent.consent_type == consent_type,  # type: ignore
        )
        .order_by(UserConsent.created_at.desc(), UserConsent.id.desc())
        .first()
    )
    return bool(row[0]) if row is not None else False
