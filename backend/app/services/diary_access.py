"""Chỉ cho lưu kcal nạp và tiêu hao khi người dùng đang có lộ trình dùng được.

Xem và xóa nhật ký không bị chặn. Web dựa vào `code` để mở hộp thoại mời tạo lộ trình.
"""
from typing import Any

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import NutritionPlan, User
from app.services import guardrails, plan_access, plan_evaluator

MESSAGES = {
    "PLAN_REQUIRED": (
        "Bạn chưa có lộ trình đang hoạt động nên kcal này chưa được lưu. Hãy tạo lộ trình để biết "
        "mỗi ngày nên nạp bao nhiêu và theo dõi từng bữa ăn, buổi tập theo mục tiêu của riêng bạn."
    ),
    "PLAN_PENDING_REVIEW": (
        "Lộ trình của bạn đang chờ chuyên gia duyệt nên kcal này chưa được lưu. "
        "Ngay khi được duyệt, bạn có thể ghi bữa ăn và vận động."
    ),
    "PLAN_LOCKED": "Lộ trình của bạn đang tạm khóa nên kcal này chưa được lưu.",
}


def diary_block(db: Session, user: User) -> dict[str, Any] | None:
    """Lý do không được ghi nhật ký, hoặc None nếu được ghi."""
    plan = plan_evaluator.active_plan(db, user)
    if plan is None:
        pending = db.query(NutritionPlan.id).filter(
            NutritionPlan.user_id == user.id,  # type: ignore[arg-type]
            NutritionPlan.status == "PENDING_EXPERT_REVIEW",  # type: ignore[arg-type]
        ).first()
        code = "PLAN_PENDING_REVIEW" if pending else "PLAN_REQUIRED"
        return {"code": code, "message": MESSAGES[code], "reason": None}

    access = plan_access.get_plan_access(db, user, plan=plan)
    if access["can_use_current_plan"] and access["can_generate"]:
        safety = guardrails.active_plan_safety_status(db, user, plan)
        if safety["allowed"]:
            return None
        reason = safety["message"]
    else:
        reason = access["message"]
    return {"code": "PLAN_LOCKED", "message": f"{MESSAGES['PLAN_LOCKED']} {reason}", "reason": reason}


def require_diary_plan(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    """Dependency cho các API ghi kcal; thay cho get_current_user."""
    block = diary_block(db, user)
    if block:
        raise HTTPException(403, block)
    return user
