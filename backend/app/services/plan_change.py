"""Yêu cầu đổi thời gian lộ trình: giữ nguyên mục tiêu, nhập lại cân nặng, Expert duyệt lại.

Trong lúc chờ duyệt người dùng vẫn chạy lộ trình hiện tại.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.services import goal_risk


class ChangeError(ValueError):
    pass


def evaluate_request(series, current_weight_kg: float, remaining_weeks: int, accept_risk: bool,
                     height_cm: float | None = None) -> dict:
    """Cộng dồn tiến độ (cân nặng hiện tại) rồi kiểm tra lại ngưỡng cho số tuần còn lại."""
    if series.status != "ACTIVE":
        raise ChangeError("Chương trình không còn chạy.")
    if series.change_status == "PENDING":
        raise ChangeError("Đã có yêu cầu đổi thời gian đang chờ Expert duyệt.")
    if series.target_weight_kg is None:
        raise ChangeError("Chương trình này không có cân nặng mục tiêu nên không đổi thời gian được.")
    target = float(series.target_weight_kg)
    goal = str(series.goal)
    if goal_risk.goal_achieved(goal, None, current_weight_kg, target):
        raise ChangeError("Bạn đã đạt cân nặng mục tiêu. Hãy dùng chức năng kết thúc chương trình.")
    risk = goal_risk.assess_goal(goal, current_weight_kg, target, remaining_weeks, height_cm)
    if risk["blocked"]:
        raise ChangeError("Mức đỏ: quá nguy hiểm, không cho đổi thời gian. " + " ".join(risk["messages"]))
    if risk["requires_acceptance"] and not accept_risk:
        raise ChangeError("Cần xác nhận \"Tôi chấp nhận rủi ro\" để đổi thời gian. " + " ".join(risk["messages"]))
    return risk


def submit_request(series, current_weight_kg: float, remaining_weeks: int, risk: dict) -> None:
    series.change_status = "PENDING"
    series.requested_weeks = remaining_weeks
    series.requested_weight_kg = current_weight_kg
    series.requested_risk_level = risk["level"]
    series.requested_at = datetime.now(timezone.utc)
    series.change_reviewed_by = None
    series.change_review_note = None


def approve(series, reviewer_id, note: str | None, today: date | None = None) -> None:
    if series.change_status != "PENDING":
        raise ChangeError("Yêu cầu này đã được xử lý.")
    today = today or date.today()
    elapsed_weeks = max(0, (today - series.started_at).days // 7)
    series.goal_weeks = elapsed_weeks + int(series.requested_weeks)
    series.planned_end_date = today + timedelta(weeks=int(series.requested_weeks)) - timedelta(days=1)
    series.goal_risk_level = series.requested_risk_level
    series.change_status = "APPROVED"
    series.change_reviewed_by = reviewer_id
    series.change_review_note = (note or "").strip() or None


def reject(series, reviewer_id, note: str) -> None:
    if series.change_status != "PENDING":
        raise ChangeError("Yêu cầu này đã được xử lý.")
    if not (note or "").strip():
        raise ChangeError("Bắt buộc nhập lý do từ chối.")
    series.change_status = "REJECTED"
    series.change_reviewed_by = reviewer_id
    series.change_review_note = note.strip()
