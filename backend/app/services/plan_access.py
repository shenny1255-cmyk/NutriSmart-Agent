"""Lớp kiểm soát quyền sử dụng lộ trình và quy trình duyệt y tế Pha 1 (MEDICAL).

Nguyên tắc cốt lõi:
- `get_plan_access(db, user)` là hàm CHỈ ĐỌC, luôn tính động mỗi lần truy cập (không thêm
  trạng thái PAUSED vào NutritionPlan) và BẬT Ở MỌI CHẾ ĐỘ `MEDICAL_REVIEW_MODE` (`off`/`demo`/`on`).
- Yêu cầu chưa được chuyên gia xử lý có thể được rút khi hồ sơ không còn thuộc diện y tế.
  Giữ lịch sử, không tự ghi nhận CLEARED. Khi đã có quyết định chuyên môn/chỉ định,
  người dùng phải được chuyên gia xác nhận CLEARED để trở về luồng thường.
- Thứ tự khóa chuẩn cho mọi thao tác ghi liên quan duyệt y tế:
  `users (FOR UPDATE)` -> `medical_reviews` -> `medical_nutrition_directives`
  -> `nutrition_plans` -> `plan_checkins`.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    MedicalNutritionDirective,
    MedicalReview,
    NutritionPlan,
    PlanCheckin,
    User,
    UserAllergen,
    UserMedicalCondition,
)
from app.services import consent, guardrails, privacy

USER_SUBMITTED_MAX_CHARS = 4000
USER_SUBMITTED_FIELD_MAX_CHARS = 1000
MEDICAL_DISCLAIMER = (
    "EXPERT đối chiếu hồ sơ và chỉ định ở cấp 1; kiểm tra, chỉnh sửa và phê duyệt lộ trình AI ở cấp 2 trước khi kích hoạt."
)


def medical_review_mode() -> str:
    mode = (getattr(settings, "MEDICAL_REVIEW_MODE", "off") or "off").strip().lower()
    return mode if mode in ("off", "demo", "on") else "off"


def _configured_demo_emails() -> set[str]:
    raw = getattr(settings, "MEDICAL_REVIEW_DEMO_EMAILS", "") or ""
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def _configured_condition_ids() -> set[int]:
    raw = getattr(settings, "MEDICAL_REVIEW_CONDITION_IDS", "") or ""
    out: set[int] = set()
    for part in raw.split(","):
        token = part.strip()
        if token.isdigit():
            out.add(int(token))
    return out


def _condition_ids_for_user(db: Session | None, user: User) -> list[int]:
    if db is not None:
        return sorted(
            int(row[0])
            for row in db.query(UserMedicalCondition.condition_id)
            .filter(UserMedicalCondition.user_id == user.id)  # type: ignore[arg-type]
            .all()
        )
    info = getattr(user, "profile", None)
    return sorted(int(c.id) for c in (getattr(info, "conditions", None) or []) if getattr(c, "id", None) is not None)


def _allergen_ids_for_user(db: Session | None, user: User) -> list[int]:
    if db is not None:
        return sorted(
            int(row[0])
            for row in db.query(UserAllergen.allergen_id)
            .filter(UserAllergen.user_id == user.id)  # type: ignore[arg-type]
            .all()
        )
    info = getattr(user, "profile", None)
    return sorted(int(a.id) for a in (getattr(info, "allergens", None) or []) if getattr(a, "id", None) is not None)


def needs_medical_review(user: User, *, db: Session | None = None) -> bool:
    """Xác định hồ sơ hiện tại có thuộc đối tượng cần duyệt y tế hay không."""
    info = getattr(user, "profile", None)
    if info is None:
        return False
    if str(getattr(info, "goal", "") or "").strip().upper() == "MEDICAL":
        return True
    cond_ids = _configured_condition_ids()
    if cond_ids:
        user_cids = set(_condition_ids_for_user(db, user))
        if user_cids & cond_ids:
            return True
    if bool(getattr(settings, "MEDICAL_REVIEW_INCLUDE_CUSTOM", False)):
        custom = [str(x).strip() for x in (getattr(info, "custom_conditions", None) or []) if str(x).strip()]
        if custom:
            return True
    return False


def can_enter_medical_queue(user: User) -> bool:
    """Kiểm tra chế độ `MEDICAL_REVIEW_MODE` có cho phép user gửi/tạo review mới hay không."""
    mode = medical_review_mode()
    if mode == "off":
        return False
    if mode == "demo":
        email = str(getattr(user, "email", "") or "").strip().lower()
        return bool(email and email in _configured_demo_emails())
    return True


def _query_latest_review(db: Session, user_id) -> MedicalReview | None:
    return (
        db.query(MedicalReview)
        .filter(MedicalReview.user_id == user_id)  # type: ignore[arg-type]
        .order_by(MedicalReview.created_at.desc(), MedicalReview.id.desc())
        .first()
    )


def latest_medical_review(db: Session, user_id) -> MedicalReview | None:
    return _query_latest_review(db, user_id)


def _query_active_directive(db: Session, user_id) -> MedicalNutritionDirective | None:
    return (
        db.query(MedicalNutritionDirective)
        .filter(
            MedicalNutritionDirective.user_id == user_id,  # type: ignore[arg-type]
            MedicalNutritionDirective.status == "ACTIVE",  # type: ignore[arg-type]
        )
        .order_by(MedicalNutritionDirective.version.desc(), MedicalNutritionDirective.created_at.desc())
        .first()
    )


def active_directive(db: Session, user_id) -> MedicalNutritionDirective | None:
    return _query_active_directive(db, user_id)


def valid_active_directive(db: Session, user_id, *, now: datetime | None = None) -> MedicalNutritionDirective | None:
    """Chỉ trả directive đang ACTIVE và còn hạn expires_at > now."""
    directive = _query_active_directive(db, user_id)
    if directive is None:
        return None
    ref = now or datetime.now(timezone.utc)
    if directive.expires_at is None or directive.expires_at <= ref:
        return None
    return directive


def requires_expert_clearance(db: Session, user: User) -> bool:
    """Chỉ yêu cầu thoát diện khi đã có can thiệp chuyên môn, kể cả lịch sử bị thay thế."""
    if _query_active_directive(db, user.id) is not None:
        return True
    decision = (
        db.query(MedicalReview)
        .filter(
            MedicalReview.user_id == user.id,
            ~((MedicalReview.trigger_type == 'DOCUMENT_UPLOAD') & MedicalReview.directive_id.is_(None) & (MedicalReview.status == 'NEED_MORE_INFO')),
            (MedicalReview.reviewed_at.isnot(None)
             | MedicalReview.reviewed_by.isnot(None)
             | MedicalReview.status.in_(("APPROVED", "ADJUSTED", "SEE_DOCTOR", "NEED_MORE_INFO", "CLEARED"))),
        )
        .order_by(MedicalReview.created_at.desc(), MedicalReview.id.desc())
        .first()
    )
    if decision is not None:
        return str(decision.status) != "CLEARED"
    # Dữ liệu cũ có thể thiếu liên kết review; không tự bỏ ràng buộc chỉ định đã lưu.
    return db.query(MedicalNutritionDirective.id).filter(MedicalNutritionDirective.user_id == user.id).first() is not None


def is_under_medical_control(db: Session, user: User) -> bool:
    """Hồ sơ hiện cần duyệt hoặc đã có quyết định chuyên môn chưa được xác nhận thoát diện."""
    return needs_medical_review(user, db=db) or requires_expert_clearance(db, user)


def _last_closed_checkin(db: Session, user_id) -> PlanCheckin | None:
    return (
        db.query(PlanCheckin)
        .filter(
            PlanCheckin.user_id == user_id,  # type: ignore[arg-type]
            PlanCheckin.status.in_(("COMPLETED", "MISSED")),  # type: ignore[attr-defined]
        )
        .order_by(
            func.coalesce(PlanCheckin.completed_at, PlanCheckin.updated_at, PlanCheckin.created_at).desc(),
            PlanCheckin.period_number.desc(),  # type: ignore[attr-defined]
            PlanCheckin.id.desc(),  # type: ignore[attr-defined]
        )
        .first()
    )


def compute_submitted_hash(db: Session, user: User) -> str:
    """Hash SHA-256 chuẩn hóa của hồ sơ + check-in đã đóng gần nhất (KHÔNG dùng kỳ OPEN, KHÔNG gồm directive_id)."""
    info = getattr(user, "profile", None)
    goal = str(getattr(info, "goal", "") or "").strip().upper()
    cond_ids = _condition_ids_for_user(db, user)
    all_ids = _allergen_ids_for_user(db, user)
    custom_conditions = sorted(
        " ".join(str(x).strip().lower().split())
        for x in (getattr(info, "custom_conditions", None) or [])
        if str(x).strip()
    )
    custom_allergens_raw = []
    for item in (getattr(info, "custom_allergens", None) or []):
        if isinstance(item, dict):
            name = " ".join(str(item.get("name") or "").strip().lower().split())
            sev = str(item.get("severity") or "UNKNOWN").strip().upper()
        else:
            name = " ".join(str(item).strip().lower().split())
            sev = "UNKNOWN"
        if name:
            custom_allergens_raw.append({"name": name, "severity": sev})
    custom_allergens = sorted(custom_allergens_raw, key=lambda it: (it["name"], it["severity"]))

    closed = _last_closed_checkin(db, user.id)
    weight_change: float | None = None
    if closed is not None:
        if closed.weight_change_kg is not None:
            weight_change = round(float(closed.weight_change_kg), 2)
        elif closed.actual_weight_kg is not None and closed.baseline_weight_kg is not None:
            weight_change = round(float(closed.actual_weight_kg) - float(closed.baseline_weight_kg), 2)

    payload = {
        "goal": goal,
        "condition_ids": cond_ids,
        "custom_conditions": custom_conditions,
        "allergen_ids": all_ids,
        "custom_allergens": custom_allergens,
        "last_closed_checkin_id": str(closed.id) if closed is not None else None,
        "last_closed_checkin_weight_change_kg": weight_change,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _blocked_result(
    reason_code: str,
    message: str,
    *,
    review_status: str | None = None,
    directive_id=None,
) -> dict[str, Any]:
    return {
        "can_generate": False,
        "can_use_current_plan": False,
        "reason_code": reason_code,
        "message": message,
        "review_status": review_status,
        "directive_id": directive_id,
    }


def _evaluate_plan_access(db: Session, user: User, *, plan: NutritionPlan | None = None) -> dict[str, Any]:
    latest = _query_latest_review(db, user.id)
    # Bổ sung tài liệu không tự hủy bản/chỉ định đã duyệt. Vẫn kiểm tra hạn, hash,
    # check-in và độ mới của lộ trình theo quyết định trước đó.
    if (latest is not None and latest.trigger_type == 'DOCUMENT_UPLOAD'
            and latest.status in ('PENDING', 'NEED_MORE_INFO') and not latest.pending_triggers):
        previous = db.query(MedicalReview).filter(MedicalReview.user_id == user.id,
            MedicalReview.created_at < latest.created_at,
            MedicalReview.status.in_(('APPROVED', 'ADJUSTED', 'CLEARED', 'SEE_DOCTOR', 'NEED_MORE_INFO')),
        ).order_by(MedicalReview.created_at.desc(), MedicalReview.id.desc()).first()
        if previous is not None:
            latest = previous
    eligible = needs_medical_review(user, db=db)

    if not eligible and not requires_expert_clearance(db, user):
        return {
            "can_generate": True,
            "can_use_current_plan": True,
            "reason_code": None,
            "message": None,
            "review_status": str(latest.status) if latest is not None else None,
            "directive_id": None,
        }

    review_status = str(latest.status) if latest is not None else None
    if not consent.has_consent(db, user.id, "MEDICAL_REVIEW"):
        return _blocked_result(
            "MEDICAL_REVIEW_CONSENT_REQUIRED",
            "Bạn cần đồng ý cho phép chuyên gia xem hồ sơ ẩn danh (MEDICAL_REVIEW) để mở khóa lộ trình dinh dưỡng.",
            review_status=review_status,
        )

    if latest is None:
        return _blocked_result(
            "MEDICAL_REVIEW_REQUIRED",
            "Hồ sơ thuộc diện theo dõi y tế và cần chuyên gia dinh dưỡng duyệt trước khi sử dụng lộ trình.",
            review_status=None,
        )

    if review_status == "PENDING":
        return _blocked_result(
            "MEDICAL_REVIEW_PENDING",
            "Hồ sơ của bạn đang chờ chuyên gia dinh dưỡng xem xét.",
            review_status="PENDING",
        )

    if review_status == "SEE_DOCTOR":
        return _blocked_result(
            "MEDICAL_SEE_DOCTOR",
            "Chuyên gia khuyến nghị bạn nên gặp bác sĩ trực tiếp trước khi tiếp tục lộ trình. Hãy bổ sung thông tin và gửi duyệt lại sau khi thăm khám.",
            review_status="SEE_DOCTOR",
        )

    if review_status == "NEED_MORE_INFO":
        return _blocked_result(
            "MEDICAL_NEED_MORE_INFO",
            "Chuyên viên yêu cầu bạn bổ sung thêm thông tin hồ sơ trước khi tiếp tục.",
            review_status="NEED_MORE_INFO",
        )

    if review_status not in ("APPROVED", "ADJUSTED"):
        return _blocked_result(
            "MEDICAL_REVIEW_REQUIRED",
            "Hồ sơ cần được chuyên gia dinh dưỡng duyệt lại trước khi sử dụng lộ trình.",
            review_status=review_status,
        )

    directive = (
        db.query(MedicalNutritionDirective)
        .filter(MedicalNutritionDirective.id == latest.directive_id)  # type: ignore[arg-type]
        .first()
        if latest.directive_id is not None
        else None
    )
    if directive is None or str(directive.status) != "ACTIVE":
        return _blocked_result(
            "MEDICAL_DIRECTIVE_MISSING",
            "Chưa có chỉ định dinh dưỡng đang hiệu lực cho lượt duyệt này.",
            review_status=review_status,
        )

    now = datetime.now(timezone.utc)
    if directive.expires_at is None or directive.expires_at <= now:
        return _blocked_result(
            "MEDICAL_DIRECTIVE_EXPIRED",
            "Chỉ định dinh dưỡng đã hết hạn. Vui lòng gửi yêu cầu duyệt lại.",
            review_status=review_status,
            directive_id=directive.id,
        )

    current_hash = compute_submitted_hash(db, user)
    if str(latest.submitted_hash) != current_hash:
        return _blocked_result(
            "MEDICAL_PROFILE_CHANGED",
            "Hồ sơ sức khỏe hoặc kết quả theo dõi đợt vừa thay đổi so với lần duyệt trước. Vui lòng gửi duyệt lại.",
            review_status=review_status,
            directive_id=directive.id,
        )

    gender = getattr(getattr(user, "profile", None), "gender", None)
    floor = guardrails.min_kcal_for(gender)
    if directive.approved_kcal_target is not None and int(directive.approved_kcal_target) < floor:
        return _blocked_result(
            "MEDICAL_KCAL_BELOW_FLOOR",
            f"Mức calo chỉ định ({directive.approved_kcal_target} kcal) thấp hơn sàn an toàn ({floor} kcal). Vui lòng tham vấn bác sĩ trực tiếp.",
            review_status=review_status,
            directive_id=directive.id,
        )

    check_plan = plan
    if check_plan is None:
        check_plan = (
            db.query(NutritionPlan)
            .filter(
                NutritionPlan.user_id == user.id,  # type: ignore[arg-type]
                NutritionPlan.status == "ACTIVE",  # type: ignore[arg-type]
            )
            .order_by(NutritionPlan.version.desc())
            .first()
        )
    if (
        check_plan is not None
        and getattr(check_plan, "created_at", None) is not None
        and directive.plan_valid_from is not None
        and check_plan.created_at < directive.plan_valid_from
    ):
        return {
            "can_generate": True,
            "can_use_current_plan": False,
            "reason_code": "PLAN_OUTDATED_BY_DIRECTIVE",
            "message": "Chuyên gia đã cập nhật chỉ định dinh dưỡng mới. Vui lòng tạo lộ trình mới theo chỉ định này.",
            "review_status": review_status,
            "directive_id": directive.id,
        }

    return {
        "can_generate": True,
        "can_use_current_plan": True,
        "reason_code": None,
        "message": None,
        "review_status": review_status,
        "directive_id": directive.id,
    }


def get_plan_access(db: Session, user: User, *, plan: NutritionPlan | None = None) -> dict[str, Any]:
    """Tính động quyền tạo/dùng lộ trình (CHỈ ĐỌC; fail-closed khi thiếu bảng hoặc lỗi DB)."""
    try:
        if hasattr(db, "begin_nested"):
            with db.begin_nested():
                return _evaluate_plan_access(db, user, plan=plan)
        return _evaluate_plan_access(db, user, plan=plan)
    except SQLAlchemyError:
        return _blocked_result(
            "MEDICAL_ACCESS_UNAVAILABLE",
            "Hệ thống kiểm tra an toàn y tế tạm thời gián đoạn. Lộ trình tạm khóa để đảm bảo an toàn; bạn vẫn dùng Nhật ký bình thường.",
        )


def _next_review_created_at(db: Session, user_id) -> datetime:
    now = datetime.now(timezone.utc)
    latest = _query_latest_review(db, user_id)
    if latest is not None and latest.created_at is not None and latest.created_at >= now:
        return latest.created_at + timedelta(microseconds=1)
    return now


def sanitize_user_submitted(raw: dict[str, Any] | None, *, full_name: str | None = None) -> dict[str, Any]:
    """Làm sạch, giới hạn kích thước và che định danh cho `user_submitted` trước khi lưu."""
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in raw.items():
        k = str(key).strip()[:60]
        if not k or val is None:
            continue
        if isinstance(val, (bool, int, float)):
            cleaned[k] = val
        elif isinstance(val, list):
            items = []
            for item in val[:20]:
                s = " ".join(str(item).strip().split())[:200]
                if s:
                    masked = privacy.anonymize_messages([{"content": s}], full_name=full_name)[0][0]["content"]
                    items.append(masked)
            if items:
                cleaned[k] = items
        else:
            text_val = " ".join(str(val).strip().split())[:USER_SUBMITTED_FIELD_MAX_CHARS]
            if text_val:
                masked = privacy.anonymize_messages([{"content": text_val}], full_name=full_name)[0][0]["content"]
                cleaned[k] = masked

    # Đảm bảo tổng JSON không vượt quá USER_SUBMITTED_MAX_CHARS
    while cleaned and len(json.dumps(cleaned, ensure_ascii=False)) > USER_SUBMITTED_MAX_CHARS:
        longest_key = max(cleaned, key=lambda key_name: len(str(cleaned[key_name])))
        val = cleaned[longest_key]
        if isinstance(val, str) and len(val) > 100:
            cleaned[longest_key] = val[: max(50, len(val) // 2)] + "…"
        else:
            del cleaned[longest_key]
    return cleaned


def create_or_update_pending_review(
    db: Session,
    user: User,
    *,
    trigger_type: str,
    series_id=None,
    checkin_id=None,
    user_submitted: dict[str, Any] | None = None,
    allow_replace_pending: bool = True,
) -> MedicalReview | None:
    """Tạo hoặc cập nhật bản ghi PENDING theo đúng ràng buộc duy nhất và gộp trigger.

    Không tự commit; caller phải khóa `users FOR UPDATE` trước khi gọi.
    """
    if not can_enter_medical_queue(user):
        return None
    if not consent.has_consent(db, user.id, "MEDICAL_REVIEW"):
        return None

    full_name = getattr(getattr(user, "profile", None), "full_name", None)
    safe_submitted = sanitize_user_submitted(user_submitted, full_name=full_name) if user_submitted is not None else None
    current_hash = compute_submitted_hash(db, user)

    pending = (
        db.query(MedicalReview)
        .filter(
            MedicalReview.user_id == user.id,  # type: ignore[arg-type]
            MedicalReview.status == "PENDING",  # type: ignore[arg-type]
        )
        .with_for_update()
        .first()
    )
    if pending is not None:
        if not allow_replace_pending:
            if safe_submitted is not None:
                pending.user_submitted = safe_submitted  # type: ignore[assignment]
            if series_id is not None and pending.series_id is None:
                pending.series_id = series_id  # type: ignore[assignment]
            if checkin_id is not None and pending.checkin_id is None:
                pending.checkin_id = checkin_id  # type: ignore[assignment]
            db.flush()
            return pending

        merged_triggers = list(pending.pending_triggers or [])
        old_trigger = str(pending.trigger_type)
        if old_trigger and old_trigger not in merged_triggers:
            merged_triggers.append(old_trigger)
        preserved_series = series_id if series_id is not None else pending.series_id
        preserved_checkin = checkin_id if checkin_id is not None else pending.checkin_id
        preserved_submitted = safe_submitted if safe_submitted is not None else dict(pending.user_submitted or {})
        pending.status = "SUPERSEDED"  # type: ignore[assignment]
        db.flush()  # Giải phóng uq_medical_reviews_pending_user trước khi chèn bản mới
    else:
        merged_triggers = []
        preserved_series = series_id
        preserved_checkin = checkin_id
        preserved_submitted = safe_submitted if safe_submitted is not None else {}

    row = MedicalReview(
        user_id=user.id,
        series_id=preserved_series,
        checkin_id=preserved_checkin,
        trigger_type=trigger_type,
        pending_triggers=merged_triggers,
        user_submitted=preserved_submitted,
        status="PENDING",
        submitted_hash=current_hash,
        created_at=_next_review_created_at(db, user.id),
    )
    db.add(row)
    db.flush()
    return row


def handle_profile_change(db: Session, user: User, old_hash: str) -> MedicalReview | None:
    """Xử lý hàng đợi duyệt y tế khi user sửa hồ sơ (`PUT /auth/me`) sau khi đã khóa `users`."""
    new_hash = compute_submitted_hash(db, user)
    latest = _query_latest_review(db, user.id)
    eligible = needs_medical_review(user, db=db)

    if not eligible and not requires_expert_clearance(db, user):
        # PUT /auth/me đã khóa users; đóng yêu cầu chưa xử lý và giữ nguyên tài liệu/lịch sử.
        pending = (
            db.query(MedicalReview)
            .filter(MedicalReview.user_id == user.id, MedicalReview.status == "PENDING")
            .with_for_update(of=MedicalReview)
            .all()
        )
        for row in pending:
            if row.trigger_type == 'DOCUMENT_UPLOAD':
                continue
            row.status = "SUPERSEDED"
            row.user_submitted = {**(row.user_submitted or {}), "withdrawn_reason": "GOAL_CHANGED_BEFORE_REVIEW"}
        db.flush()
        return None

    if latest is None:
        if eligible and can_enter_medical_queue(user) and consent.has_consent(db, user.id, "MEDICAL_REVIEW"):
            return create_or_update_pending_review(db, user, trigger_type="INITIAL", allow_replace_pending=False)
        return None

    status = str(latest.status)
    if status == "SEE_DOCTOR":
        # Không tự mở khóa khi user sửa hồ sơ; phải dùng POST /plans/medical-reviews/resubmit
        return None

    if new_hash == old_hash:
        return None

    if status == "PENDING":
        return create_or_update_pending_review(
            db,
            user,
            trigger_type="PROFILE_CHANGED",
            allow_replace_pending=True,
        )

    if status in ("APPROVED", "ADJUSTED", "SUPERSEDED", "NEED_MORE_INFO") or (status == "CLEARED" and eligible):
        return create_or_update_pending_review(
            db,
            user,
            trigger_type="PROFILE_CHANGED" if status != "CLEARED" else "INITIAL",
            allow_replace_pending=True,
        )
    return None


def ensure_expired_review_if_allowed(db: Session, user: User) -> MedicalReview | None:
    """Khi directive đã hết hạn ở luồng ghi/yêu cầu duyệt, tạo review EXPIRED nếu mode & consent cho phép."""
    if not is_under_medical_control(db, user):
        return None
    latest = _query_latest_review(db, user.id)
    if latest is None or str(latest.status) not in ("APPROVED", "ADJUSTED"):
        return None
    directive = active_directive(db, user.id)
    if directive is None:
        return None
    if directive.expires_at is not None and directive.expires_at <= datetime.now(timezone.utc):
        return create_or_update_pending_review(db, user, trigger_type="EXPIRED", allow_replace_pending=True)
    return None
