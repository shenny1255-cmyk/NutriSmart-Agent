from datetime import date
from typing import Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.deps import get_db, get_current_user, require_role
from app.config import settings
from app.models import MedicalReview, User, NutritionPlan, PlanCheckin, PlanCheckinSeries, PlanEvaluation
from app.schemas import (
    CheckinDecisionIn,
    CheckinSubmitIn,
    MedicalReviewSubmitIn,
    MedicalReviewUserOut,
    MedicalStatusOut,
    PendingExpertPlanOut,
    PlanAccessOut,
    PlanCheckinOut,
    PlanExtendIn,
    PlanGenerateIn,
    PlanProgressIn,
    GoalRiskIn,
    ProgramFinishIn,
)
from app.services import (
    body_metrics,
    consent,
    guardrails,
    plan_access,
    plan_checkin,
    plan_evaluator,
    plan_generator,
    plan_jobs,
    plan_meals,
    custom_plan_meal,
    plan_snacks,
    llm,
    plan_progress,
    training_tracking,
    training_energy,
    training_totals,
    goal_risk,
    plan_change,
    plan_history,
)
from app.services.activity_levels import get_activity_level
from app.services.calorie import resolve_calorie_target
from app.services.nutrition_context import gather_context
from app.schemas import validate_body_metrics

router = APIRouter(prefix="/plans", tags=["plans"])
CHECKIN_RECREATE_MESSAGE = "Vui lòng chốt quyết định check-in trước khi tạo chương trình mới"


class MealSkipIn(BaseModel):
    slot: int = Field(ge=0, le=2)
    skipped: bool = True


@router.get('/meal-skip-safety')
def meal_skip_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.services import meal_skip_safety
    return meal_skip_safety.status(db,user)


class DurationChangeIn(BaseModel):
    current_weight_kg: float = Field(ge=20, le=300, allow_inf_nan=False)
    remaining_weeks: int = Field(ge=1, le=52)
    accept_risk: bool = False


class MealSwapIn(BaseModel):
    source_index: int = Field(ge=-1, le=359)  # -1: món trong kho của người dùng
    scope: Literal["DAY", "ALL"] = "DAY"
    current_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_token: str = Field(pattern=r"^[0-9a-f]{64}$")


class CustomMealAnalyzeIn(BaseModel):
    name: str = Field(min_length=3, max_length=500)


class IngredientRemoveIn(BaseModel):
    current_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    removed: list[int] = Field(min_length=1, max_length=40)
    scope: Literal["DAY", "ALL"] = "DAY"


class CustomMealSaveIn(BaseModel):
    analysis_token: str = Field(max_length=25000)
    grams: list[float] = Field(min_length=1, max_length=15)

PLAN_PROFILE_FIELDS = (
    ("profile", "gender", "giới tính"),
    ("profile", "birth_date", "ngày sinh"),
    ("metric", "height_cm", "chiều cao"),
    ("metric", "weight_kg", "cân nặng"),
    ("profile", "activity_level", "mức vận động"),
    ("profile", "goal", "mục tiêu"),
)


def _join_vietnamese(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} và {items[-1]}"


def _require_complete_profile_for_plan(db: Session, user: User) -> None:
    profile = user.profile
    metric = body_metrics.latest_body_metric(db, user.id)
    sources = {"profile": profile, "metric": metric}
    missing = [
        label for source, field, label in PLAN_PROFILE_FIELDS
        if sources[source] is None or getattr(sources[source], field, None) in (None, "")
    ]
    if missing:
        raise HTTPException(
            422,
            f"Bạn chưa cập nhật {_join_vietnamese(missing)}. "
            "Vui lòng hoàn thiện hồ sơ trước khi tạo lộ trình.",
        )


def _active_plan_or_404(db: Session, user: User) -> NutritionPlan:
    plan = plan_evaluator.active_plan(db, user)
    if not plan:
        raise HTTPException(404, "Chưa có lộ trình nào")
    return plan


def _visible_plan_or_404(db: Session, user: User) -> NutritionPlan:
    plan = plan_evaluator.active_plan(db, user)
    if plan is None:
        plan = (
            db.query(NutritionPlan)
            .filter(
                NutritionPlan.user_id == user.id,
                NutritionPlan.status.in_(["PENDING_EXPERT_REVIEW", "COMPLETED"]),  # type: ignore
            )
            .order_by(NutritionPlan.version.desc())  # type: ignore
            .first()
        )
    if plan is None:
        raise HTTPException(404, "Chưa có lộ trình nào")
    return plan


def _program_to_dict(db: Session, series, current: PlanCheckin) -> dict:
    completed_periods = db.query(PlanCheckin).filter(
        PlanCheckin.series_id == series.id,
        PlanCheckin.decision.isnot(None),  # type: ignore
    ).count()
    return {
        "id": series.id,
        "status": series.status,
        "duration_months": series.duration_months,
        "started_at": series.started_at,
        "planned_end_date": series.planned_end_date,
        "total_periods": len(plan_checkin.period_lengths(series)),
        "period_days": plan_checkin.period_lengths(series),
        "custom_schedule": bool(getattr(series, "period_days", None)),
        "completed_periods": completed_periods,
        "is_final_period": current.period_number >= len(plan_checkin.period_lengths(series)),
        "start_weight_kg": float(series.start_weight_kg) if getattr(series, "start_weight_kg", None) is not None else None,
        "target_weight_kg": float(series.target_weight_kg) if getattr(series, "target_weight_kg", None) is not None else None,
        "goal_weeks": getattr(series, "goal_weeks", None),
        "goal_risk_level": getattr(series, "goal_risk_level", None),
        "change_status": getattr(series, "change_status", None),
        "requested_weeks": getattr(series, "requested_weeks", None),
        "change_review_note": getattr(series, "change_review_note", None),
        # Trạng thái duyệt hiển thị: chờ duyệt khi có yêu cầu đổi thời gian đang chờ Expert
        "approval_status": "PENDING" if getattr(series, "change_status", None) == "PENDING" else "APPROVED",
    }


@router.get("/active")
def active_plan(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    plan = _visible_plan_or_404(db, user)

    res = plan_generator.plan_to_dict(db, plan, user)
    from app.models import MealLog
    snacks = db.query(MealLog).filter(MealLog.user_id == user.id, MealLog.meal_type == 'SNACK', MealLog.log_date >= plan.start_date, MealLog.log_date <= plan.end_date).order_by(MealLog.logged_at).all()
    res['diary_snacks'] = [{'id': row.id, 'date': row.log_date.isoformat(), 'name': row.item_name_snapshot or 'Bữa phụ', 'kcal': float(row.calories_kcal)} for row in snacks]
    if plan.status == "PENDING_EXPERT_REVIEW":
        res.update(blocked=False, pending_review=True, content=None, meta=None, current_checkin=None, program=None, daily_progress=[], program_days=[], program_checkins=[], exercise_targets=[])
        safety = guardrails.active_plan_safety_status(db, user, plan)
        if not safety['allowed']:
            res.update(blocked=True, block_reason_code=safety['reason_code'], block_message=safety['message'], content=None, warnings=safety['reasons'])
        return res
    res["days_elapsed"] = (plan_progress.today_vn() - plan.start_date).days  # type: ignore
    safety = (
        guardrails.active_plan_safety_status(db, user, plan)
        if plan.status == "ACTIVE"
        else {"allowed": True, "reason_code": None, "message": None, "reasons": []}
    )
    access = plan_access.get_plan_access(db, user, plan=plan if plan.status == "ACTIVE" else None)
    res["plan_access"] = access
    if not access["can_use_current_plan"] or not access["can_generate"] or not safety["allowed"]:
        block_by_access = (not access["can_use_current_plan"]) or (not access["can_generate"])
        res["blocked"] = True
        res["block_reason_code"] = access["reason_code"] if block_by_access else safety["reason_code"]
        res["block_message"] = access["message"] if block_by_access else safety["message"]
        res["content"] = None
        res["meta"] = None
        res["exercise_targets"] = []
        res["warnings"] = safety["reasons"] if not safety["allowed"] else []
        res["current_checkin"] = None
        res["program"] = None
        res["daily_progress"] = []
        res["program_days"] = []
        res["program_checkins"] = []
        res["program_summary"] = None
        return res

    res["blocked"] = False
    res["block_reason_code"] = None
    res["block_message"] = None
    # Ngưỡng kcal vận động theo ngày mẫu - UI hiển thị đúng con số logic tự tick dùng
    res["exercise_targets"] = plan_progress.exercise_targets(db, user, plan)
    try:
        current = (
            plan_checkin.get_current_checkin(db, user)
            if plan.status == "ACTIVE"
            else db.query(PlanCheckin).filter(
                PlanCheckin.user_id == user.id,
                PlanCheckin.plan_id == plan.id,
            ).order_by(PlanCheckin.period_number.desc()).first()  # type: ignore
        )
        if current is None and plan.status == "ACTIVE":
            current = plan_checkin.start_new_series(db, user, plan)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc
    if current is None:
        res["current_checkin"] = None
        res["program"] = None
        res["daily_progress"] = []
        res["program_days"] = []
        res["program_checkins"] = []
        return res
    series = db.query(PlanCheckinSeries).filter(
        PlanCheckinSeries.id == current.series_id  # type: ignore
    ).one()
    current_data = plan_checkin.checkin_to_dict(current)
    program_data = _program_to_dict(db, series, current)
    current_data["total_periods"] = program_data["total_periods"]
    current_data["is_final_period"] = program_data["is_final_period"]
    res["current_checkin"] = current_data
    latest_review = plan_access.latest_medical_review(db, user.id) if (
        plan.status == "ACTIVE" and current.status == "COMPLETED" and not current.decision
    ) else None
    res["requires_checkin_decision_before_recreate"] = (
        plan.status == "ACTIVE" and current.status == "COMPLETED" and not current.decision
        and (latest_review is None or str(latest_review.status) != "ADJUSTED")
    )
    res["program"] = program_data
    from datetime import timedelta
    from app.models import TrainingProgram
    training_program = db.get(TrainingProgram, user.id)
    res["training_energy"] = training_program.energy_state if training_program else None
    res["training_meta"] = training_energy.week_meta(db, user, training_program)
    res["exercise_totals"] = training_totals.programme(db, user, series, plan)
    res["training_days"] = {}
    if training_program:
        training_cache = {}
        for offset in range(min(366, (series.planned_end_date - series.started_at).days + 1)):
            day = series.started_at + timedelta(days=offset)
            state = training_tracking.state_on(db, user, day, program=training_program, cache=training_cache)
            if state is not None:
                res["training_days"][day.isoformat()] = state
    res["training_summary"] = training_tracking.summary(db, user, current.start_date, current.period_end)
    res["daily_progress"] = plan_progress.list_progress(db, user, current)
    # Màn hình toàn bộ lộ trình: tiến độ mọi ngày + kết quả từng Đợt của chương trình này
    res["program_days"] = plan_progress.program_days(db, user, series.id)
    res["program_checkins"] = [
        plan_checkin.checkin_to_dict(row)
        for row in db.query(PlanCheckin).filter(
            PlanCheckin.user_id == user.id,
            PlanCheckin.series_id == series.id,
        ).order_by(PlanCheckin.period_number).all()  # type: ignore
    ]
    res["program_summary"] = (
        plan_checkin.program_summary(db, user, series)
        if series.status == "COMPLETED" else None
    )
    res["content"] = plan_meals.with_nutrition(res["content"])
    return res


@router.get("/history")
def plan_history_list(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mọi lộ trình/mục tiêu đã tạo của người dùng, mới nhất trước."""
    return plan_history.list_history(db, user)


@router.get("/history/{item_id}")
def plan_history_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Xem lại từng ngày ăn/tập của một lộ trình cũ (chỉ đọc)."""
    detail = plan_history.history_detail(db, user, item_id)
    if detail is None:
        raise HTTPException(404, "Không tìm thấy lộ trình")
    return detail


def _latest_series_or_404(db: Session, user: User) -> PlanCheckinSeries:
    series = (
        db.query(PlanCheckinSeries)
        .filter(PlanCheckinSeries.user_id == user.id)
        .order_by(
            PlanCheckinSeries.started_at.desc(),  # type: ignore
            PlanCheckinSeries.created_at.desc(),  # type: ignore
        )
        .first()
    )
    if series is None:
        raise HTTPException(404, "Không tìm thấy chương trình")
    return series


@router.get("/programs/current/summary")
def current_program_summary(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    series = _latest_series_or_404(db, user)
    access = plan_access.get_plan_access(db, user)
    if not access["can_use_current_plan"] or not access["can_generate"]:
        return {
            "blocked": True,
            "reason_code": access["reason_code"],
            "message": access["message"],
            "series_id": series.id,
        }
    return plan_checkin.program_summary(db, user, series)


@router.post("/goal-risk")
def assess_goal_risk(
    payload: GoalRiskIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Gợi ý số tuần hợp lý + phân tầng cảnh báo (xanh/vàng/đỏ) cho mục tiêu cân nặng."""
    goal = payload.goal or (str(user.profile.goal) if user.profile and user.profile.goal else "MAINTAIN")
    try:
        result = goal_risk.assess_goal(goal, payload.current_weight_kg, payload.target_weight_kg,
                                       payload.goal_weeks, payload.height_cm)
    except goal_risk.GoalRiskError as exc:
        raise HTTPException(422, str(exc)) from exc
    result["goal"] = goal
    return result


@router.post("/programs/current/finish")
def finish_current_program(
    payload: ProgramFinishIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kết thúc sớm/hết đợt: bắt buộc nhập cân nặng hiện tại để đối chiếu mục tiêu."""
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    series = (
        db.query(PlanCheckinSeries)
        .filter(PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == "ACTIVE")  # type: ignore
        .order_by(PlanCheckinSeries.started_at.desc())  # type: ignore
        .first()
    )
    if series is None:
        raise HTTPException(404, "Không có chương trình đang chạy")
    target = float(series.target_weight_kg) if series.target_weight_kg is not None else None
    start = float(series.start_weight_kg) if series.start_weight_kg is not None else None
    latest_metric = body_metrics.latest_body_metric(db, user.id)
    ref_weight = (
        float(latest_metric.weight_kg)
        if latest_metric is not None and latest_metric.weight_kg is not None
        else start
    )
    if ref_weight and ref_weight > 0:
        delta_kg = float(payload.current_weight_kg) - ref_weight
        pct_change = abs(delta_kg) / ref_weight
        if pct_change > 0.20:
            raise HTTPException(
                400,
                f"Cân nặng chênh lệch {delta_kg:+.1f} kg ({pct_change * 100:.1f}%) so với mức gần nhất "
                f"{ref_weight:.1f} kg (vượt ngưỡng 20%). Vui lòng kiểm tra lại số liệu.",
            )
        if pct_change > 0.04 and not payload.confirm_not_achieved:
            raise HTTPException(409, {
                "code": "RAPID_WEIGHT_CHANGE",
                "message": (
                    f"Cân nặng thay đổi {delta_kg:+.1f} kg ({pct_change * 100:.1f}%) so với mức gần nhất "
                    f"{ref_weight:.1f} kg — vượt ngưỡng an toàn 4%. Vui lòng kiểm tra lại hoặc xác nhận "
                    "nếu đây là số liệu đúng."
                ),
                "reference_weight_kg": round(ref_weight, 1),
                "current_weight_kg": payload.current_weight_kg,
                "change_pct": round(pct_change * 100, 1),
            })
    achieved = goal_risk.goal_achieved(str(series.goal), start, payload.current_weight_kg, target)
    if not achieved and not payload.confirm_not_achieved:
        raise HTTPException(409, {
            "code": "GOAL_NOT_ACHIEVED",
            "message": "Bạn chưa đạt mục tiêu, bạn có chắc chắn muốn dừng không?",
            "target_weight_kg": target,
            "current_weight_kg": payload.current_weight_kg,
        })
    from datetime import datetime, timezone
    today = date.today()
    body_metrics.upsert_body_metric(db, user.id, weight_kg=payload.current_weight_kg, recorded_at=today)
    series.status = "COMPLETED" if achieved else "CLOSED"  # type: ignore
    series.closed_at = today  # type: ignore
    series.completed_at = datetime.now(timezone.utc)  # type: ignore
    series.completion_reason = "GOAL_ACHIEVED" if achieved else "STOPPED_EARLY"  # type: ignore
    series.final_weight_kg = payload.current_weight_kg  # type: ignore
    for row in db.query(PlanCheckin).filter(
        PlanCheckin.series_id == series.id, PlanCheckin.status == "OPEN"  # type: ignore
    ).all():
        row.status = "CANCELLED"  # type: ignore
    for plan in db.query(NutritionPlan).filter(
        NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE"  # type: ignore
    ).all():
        plan.status = "COMPLETED"  # type: ignore
    db.commit()
    return {"achieved": achieved, "series_status": series.status, "final_weight_kg": payload.current_weight_kg,
            "target_weight_kg": target,
            "message": "Chúc mừng! Bạn đã đạt mục tiêu." if achieved else "Đã dừng chương trình trước khi đạt mục tiêu."}


@router.post("/programs/current/extend")
def extend_current_program(
    payload: PlanExtendIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        series, next_period = plan_checkin.extend_program(
            db, user, payload.additional_months
        )
        db.commit()
        return {
            "program": _program_to_dict(db, series, next_period),
            "next_checkin": plan_checkin.checkin_to_dict(next_period),
        }
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


def _progress_call(db: Session, action):
    try:
        return action()
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/{plan_id}/days/{progress_date}/meals/{slot}/alternatives")
def meal_alternatives(
    plan_id: UUID, progress_date: date, slot: int,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    return _progress_call(db, lambda: plan_meals.options(db, user, plan_id, progress_date, slot))


@router.post("/{plan_id}/days/{progress_date}/meals/{slot}/analyze")
def analyze_custom_meal(plan_id: UUID, progress_date: date, slot: int, payload: CustomMealAnalyzeIn,
                        db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return _progress_call(db, lambda: custom_plan_meal.analyze(db, user, plan_id, progress_date, slot, payload.name.strip()))
    except llm.LLMError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.put("/{plan_id}/days/{progress_date}/meals/{slot}/custom")
def save_custom_meal(plan_id: UUID, progress_date: date, slot: int, payload: CustomMealSaveIn,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    def action():
        result = custom_plan_meal.save(db, user, plan_id, progress_date, slot, payload.analysis_token, payload.grams)
        db.commit()
        return result
    return _progress_call(db, action)


@router.get("/{plan_id}/days/{progress_date}/meals/{slot}/ingredients")
def meal_ingredients(plan_id: UUID, progress_date: date, slot: int,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _progress_call(db, lambda: plan_meals.ingredient_view(db, user, plan_id, progress_date, slot))


@router.put("/{plan_id}/days/{progress_date}/meals/{slot}/ingredients")
def remove_meal_ingredients(plan_id: UUID, progress_date: date, slot: int, payload: IngredientRemoveIn,
                            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    def action():
        result = plan_meals.remove_ingredients(db, user, plan_id, progress_date, slot,
                                               payload.current_token, payload.removed, payload.scope)
        db.commit()
        return result
    return _progress_call(db, action)


@router.get("/{plan_id}/days/{progress_date}/snacks")
def day_snacks(plan_id: UUID, progress_date: date,
               db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _progress_call(db, lambda: plan_snacks.view(db, user, plan_id, progress_date))


@router.post("/{plan_id}/days/{progress_date}/snacks/analyze")
def analyze_snack(plan_id: UUID, progress_date: date, payload: CustomMealAnalyzeIn,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return _progress_call(db, lambda: custom_plan_meal.analyze_snack(db, user, plan_id, progress_date, payload.name.strip()))
    except llm.LLMError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.put("/{plan_id}/days/{progress_date}/snacks/custom")
def save_snack(plan_id: UUID, progress_date: date, payload: CustomMealSaveIn,
               db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    def action():
        result = custom_plan_meal.save_snack(db, user, plan_id, progress_date, payload.analysis_token, payload.grams)
        db.commit()
        return result
    return _progress_call(db, action)


@router.put("/{plan_id}/days/{progress_date}/meals/{slot}")
def replace_plan_meal(
    plan_id: UUID, progress_date: date, slot: int, payload: MealSwapIn,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    def action():
        result = plan_meals.apply(
            db, user, plan_id, progress_date, slot,
            payload.source_index, payload.current_token, payload.candidate_token,
            scope=payload.scope,
        )
        db.commit()
        return result

    return _progress_call(db, action)


@router.put("/{plan_id}/days/{progress_date}/skipped")
def skip_meal(
    plan_id: UUID, progress_date: date, payload: MealSkipIn,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    def action():
        result = plan_progress.set_meal_skipped(db, user, plan_id, progress_date, payload.slot, payload.skipped)
        db.commit()
        return result

    return _progress_call(db, action)


@router.post("/programs/current/change-duration")
def request_duration_change(
    payload: DurationChangeIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Rút ngắn/kéo dài thời gian (không đổi mục tiêu): nhập lại cân nặng, Expert duyệt lại, vẫn chạy lộ trình cũ."""
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    series = (
        db.query(PlanCheckinSeries)
        .filter(PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == "ACTIVE")  # type: ignore
        .with_for_update()
        .first()
    )
    if series is None:
        raise HTTPException(404, "Không có chương trình đang chạy")
    try:
        risk = plan_change.evaluate_request(series, payload.current_weight_kg, payload.remaining_weeks,
                                            payload.accept_risk,
                                            float(metric.height_cm) if (metric := body_metrics.latest_body_metric(db, user.id)) and metric.height_cm else None)
    except (plan_change.ChangeError, goal_risk.GoalRiskError) as exc:
        raise HTTPException(422, str(exc)) from exc
    plan_change.submit_request(series, payload.current_weight_kg, payload.remaining_weeks, risk)
    body_metrics.upsert_body_metric(db, user.id, weight_kg=payload.current_weight_kg)
    db.commit()
    return {"change_status": "PENDING", "risk": risk,
            "message": "Đã gửi yêu cầu. Bạn vẫn tiếp tục lộ trình hiện tại trong lúc chờ Expert duyệt."}


@router.get("/{plan_id}/days/{progress_date}/progress")
def day_progress(
    plan_id: UUID,
    progress_date: date,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _progress_call(db,
        lambda: plan_progress.get_progress(db, user, plan_id, progress_date)
    )


@router.put("/{plan_id}/days/{progress_date}/progress")
def save_day_progress(
    plan_id: UUID,
    progress_date: date,
    payload: PlanProgressIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    def action():
        result = plan_progress.save_progress(
            db, user, plan_id, progress_date, cast(list[str], payload.checked_items)
        )
        db.commit()
        return result
    return _progress_call(db, action)


@router.post("/{plan_id}/days/{progress_date}/complete")
def complete_day_progress(
    plan_id: UUID,
    progress_date: date,
    payload: PlanProgressIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    def action():
        result = plan_progress.complete_progress(
            db, user, plan_id, progress_date, cast(list[str], payload.checked_items)
        )
        db.commit()
        return result
    return _progress_call(db, action)


@router.delete("/{plan_id}/days/{progress_date}/progress")
def reset_day_progress(
    plan_id: UUID,
    progress_date: date,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    def action():
        result = plan_progress.reset_progress(db, user, plan_id, progress_date)
        db.commit()
        return result
    return _progress_call(db, action)


@router.post("/generate", status_code=202)
def generate_plan(
    payload: PlanGenerateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Sinh thực đơn bằng LLM dựa trên profile + bệnh nền + dị ứng + calo mục tiêu."""
    _require_complete_profile_for_plan(db, user)
    if hasattr(db, "query"):
        user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()  # type: ignore
    baseline = body_metrics.latest_body_metric(db, user.id)
    active = plan_evaluator.active_plan(db, user)

    if hasattr(db, "query"):
        access = plan_access.get_plan_access(db, user, plan=active)
        if not access["can_generate"]:
            # Nếu chỉ định hết hạn & mode cho phép, ghi nhận EXPIRED review rồi chặn 403
            if access["reason_code"] == "MEDICAL_DIRECTIVE_EXPIRED":
                plan_access.ensure_expired_review_if_allowed(db, user)
                db.commit()
            raise HTTPException(403, access["message"] or "Hồ sơ đang chờ duyệt y tế trước khi tạo lộ trình.")
    elif plan_access.needs_medical_review(user, db=None):
        raise HTTPException(403, "Hồ sơ đang chờ duyệt y tế trước khi tạo lộ trình.")

    if active is not None:
        if not payload.confirm_recreate:
            raise HTTPException(409, "Bạn cần xác nhận trước khi kết thúc chương trình hiện tại")
        if payload.expected_active_plan_id != active.id:
            raise HTTPException(409, "Lộ trình hiện tại đã thay đổi; vui lòng tải lại trang")

        safety = guardrails.active_plan_safety_status(db, user, active)
        latest_rev = plan_access.latest_medical_review(db, user.id)
        allow_bypass_undecided = (
            (not safety["allowed"])
            or (not access["can_use_current_plan"])
            or (latest_rev is not None and str(latest_rev.status) == "ADJUSTED")
        )
        if not allow_bypass_undecided:
            current = plan_checkin.get_current_checkin(db, user)
            if current and current.status == "COMPLETED" and not current.decision:
                raise HTTPException(409, CHECKIN_RECREATE_MESSAGE)

    if baseline and baseline.weight_kg is not None:
        previous_weight = float(baseline.weight_kg)
        if abs(payload.weight_kg - previous_weight) / previous_weight > 0.10:
            raise HTTPException(
                422,
                f"Cân nặng thay đổi quá 10% so với lần gần nhất ({previous_weight:g} kg). "
                "Vui lòng kiểm tra hoặc cập nhật số đo tại Hồ sơ.",
            )

    goal_now = str(user.profile.goal) if user.profile and user.profile.goal else "MAINTAIN"
    if goal_now in {"LOSE_WEIGHT", "GAIN_WEIGHT", "GAIN_MUSCLE"} and (payload.target_weight_kg is None or payload.goal_weeks is None):
        raise HTTPException(422, "Cần nhập cân nặng mục tiêu và thời gian mục tiêu (số tuần).")
    risk_level = None
    if payload.target_weight_kg is not None or payload.goal_weeks is not None:
        goal_now = str(user.profile.goal) if user.profile and user.profile.goal else "MAINTAIN"
        if payload.goal_weeks is None:
            raise HTTPException(422, "Cần nhập thời gian mục tiêu (số tuần).")
        try:
            risk = goal_risk.assess_goal(goal_now, payload.weight_kg, payload.target_weight_kg,
                                         payload.goal_weeks, payload.height_cm)
        except goal_risk.GoalRiskError as exc:
            raise HTTPException(422, str(exc)) from exc
        if risk["blocked"]:
            raise HTTPException(422, "Mục tiêu quá nguy hiểm, hệ thống không cho tạo lộ trình. "
                                     + " ".join(risk["messages"]))
        if risk["requires_acceptance"] and not payload.accept_risk:
            raise HTTPException(422, "Cần xác nhận \"Tôi chấp nhận rủi ro\" trước khi tạo lộ trình. "
                                     + " ".join(risk["messages"]))
        risk_level = risk["level"]

    from app.services import medical_records
    if hasattr(db, 'query'):
        medical_records.select_documents(db, user, payload.medical_document_ids)
    target, profile_snapshot = _save_generation_metrics(db, user, payload)
    if hasattr(db, 'query'):
        from app.services import reviewed_health
        reviewed_health.merge_into_generation(db, user, profile_snapshot)
    try:
        job = plan_jobs.enqueue(
            user.id,
            target_kcal=target,
            duration_months=payload.duration_months,
            checkin_count=payload.checkin_count,
            expected_active_plan_id=active.id if active else None,
            profile_data=profile_snapshot,
            baseline_weight_kg=payload.weight_kg,
            target_weight_kg=payload.target_weight_kg,
            goal_weeks=payload.goal_weeks,
            goal_risk_level=risk_level,
            risk_accepted=bool(payload.accept_risk and risk_level == "YELLOW"),
        )
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"job_id": job.id, "status": job.status}


def _save_generation_metrics(
    db: Session,
    user: User,
    payload: PlanGenerateIn,
) -> tuple[int, dict]:
    """Lưu số đo đã xác nhận và trả calorie target làm snapshot cho job."""
    info = user.profile
    if info is None or info.gender is None or info.birth_date is None or info.activity_level is None:
        raise HTTPException(422, "Vui lòng hoàn thiện hồ sơ trước khi tạo lộ trình")

    validate_body_metrics(payload.height_cm, payload.weight_kg)
    activity = get_activity_level(db, int(info.activity_level))
    directive = plan_access.valid_active_directive(db, user.id)
    target = resolve_calorie_target(
        gender=str(info.gender),
        birth_date=info.birth_date,
        height_cm=payload.height_cm,
        weight_kg=payload.weight_kg,
        activity_multiplier=float(activity.calorie_multiplier),
        goal=str(info.goal),
        directive=directive,
    )
    floor = guardrails.min_kcal_for(str(info.gender))
    if target < floor:
        raise HTTPException(
            422,
            f"Mức calo chỉ định ({target} kcal) thấp hơn sàn an toàn ({floor} kcal). "
            "Vui lòng liên hệ bác sĩ trực tiếp trước khi tạo lộ trình.",
        )
    body_metrics.upsert_body_metric(
        db,
        user.id,
        height_cm=payload.height_cm,
        weight_kg=payload.weight_kg,
    )
    target = training_energy.preview_target(db, user, target)
    # Chỉ Expert duyệt mới áp dụng mục tiêu calo của bản nháp.
    db.commit()
    profile_snapshot = dict(gather_context(db, user).get("profile") or {})
    profile_snapshot.update({
        "daily_calorie_target": target,
        "height_cm": payload.height_cm,
        "weight_kg": payload.weight_kg,
        "bmi": round(payload.weight_kg / ((payload.height_cm / 100) ** 2), 2),
        "goal": str(info.goal),
    })
    return target, profile_snapshot


@router.get("/generate/{job_id}")
def generate_plan_status(
    job_id: str,
    user: User = Depends(get_current_user),
):
    job = plan_jobs.get(job_id, user.id)
    if not job:
        raise HTTPException(404, "Không tìm thấy tác vụ sinh lộ trình")
    if job.status == "DONE":
        return {
            "job_id": job.id,
            "job_type": job.job_type,
            "status": job.status,
            "plan_id": job.plan_id,
            "plan_status": job.plan_status,
            "next_checkin_id": job.next_checkin_id,
        }
    if job.status == "FAILED":
        return {
            "job_id": job.id,
            "job_type": job.job_type,
            "status": job.status,
            "error_code": job.error_code,
            "error_message": job.error_message or job.error or "Không thể tạo lộ trình",
            "error": job.error or job.error_message or "Không thể tạo lộ trình",
        }
    return {"job_id": job.id, "job_type": job.job_type, "status": job.status}


@router.post("/evaluate", include_in_schema=False)
def evaluate_plan(
    force: bool = Query(False, description="Chấm ngay dù chưa đủ 7 ngày (dùng để demo)"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Endpoint cũ đã được thay bằng check-in 14 ngày."""
    raise HTTPException(410, "Đánh giá 7 ngày đã được thay bằng check-in tiến độ 14 ngày")


def _current_checkin_or_create(db: Session, user: User) -> PlanCheckin:
    current = plan_checkin.get_current_checkin(db, user)
    if current and current.status == "OPEN":
        return current
    plan = _active_plan_or_404(db, user)
    if current is None:
        return plan_checkin.start_new_series(db, user, plan)
    return current


@router.get("/active/checkin", response_model=PlanCheckinOut)
def active_checkin(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    access = plan_access.get_plan_access(db, user)
    if not access["can_use_current_plan"] or not access["can_generate"]:
        # Khi bị chặn: chỉ đọc check-in hiện có nếu tồn tại, KHÔNG tự tạo series/kỳ mới và không ghi DB
        existing = (
            db.query(PlanCheckin)
            .filter(PlanCheckin.user_id == user.id)  # type: ignore[arg-type]
            .order_by(
                (PlanCheckin.status == "OPEN").desc(),
                PlanCheckin.period_number.desc(),  # type: ignore[attr-defined]
                PlanCheckin.start_date.desc(),  # type: ignore[attr-defined]
            )
            .first()
        )
        if existing is not None:
            return plan_checkin.checkin_to_dict(existing)
        raise HTTPException(403, access["message"] or "Lộ trình đang tạm khóa theo quy trình duyệt y tế.")
    try:
        current = _current_checkin_or_create(db, user)
        db.commit()
        return plan_checkin.checkin_to_dict(current)
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc


@router.get("/checkins/history", response_model=list[PlanCheckinOut])
def checkin_history(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = (
        db.query(PlanCheckin)
        .filter(PlanCheckin.user_id == user.id, PlanCheckin.status != "OPEN")  # type: ignore
        .order_by(PlanCheckin.start_date.desc())  # type: ignore
        .limit(limit)
        .all()
    )
    return [plan_checkin.checkin_to_dict(row) for row in rows]


@router.post("/checkins/preview")
def preview_checkin_result(
    payload: CheckinSubmitIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Chạy thử bộ quy tắc check-in trên dữ liệu thật của người dùng (không ghi DB)."""
    from datetime import timedelta
    from sqlalchemy import func
    from app.models import MealLog, UserProfile

    plan = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")
        .order_by(NutritionPlan.version.desc())
        .first()
    )
    checkin = None
    if plan is not None:
        checkin = (
            db.query(PlanCheckin)
            .filter(PlanCheckin.user_id == user.id, PlanCheckin.plan_id == plan.id)
            .order_by(PlanCheckin.period_number.desc())
            .first()
        )

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    latest_metric = body_metrics.latest_body_metric(db, user.id)

    if checkin is not None:
        baseline = float(checkin.baseline_weight_kg)
        expected_min = float(checkin.expected_weight_min_kg)
        expected_max = float(checkin.expected_weight_max_kg)
        target_kcal = int(checkin.target_kcal_snapshot)
        goal = str(checkin.goal_snapshot)
        period_number = int(checkin.period_number)
        start_date = checkin.start_date
        period_end = checkin.period_end
        days = max(1, (period_end - start_date).days + 1)
    else:
        baseline_raw = (
            float(latest_metric.weight_kg)
            if latest_metric is not None and latest_metric.weight_kg is not None
            else None
        )
        if baseline_raw is None:
            raise HTTPException(
                400,
                "Bạn chưa có cân nặng trong hồ sơ. Vui lòng cập nhật cân nặng trước khi xem trước check-in.",
            )
        baseline = baseline_raw
        goal = str(plan.goal if plan is not None else (profile.goal if profile and profile.goal else "MAINTAIN"))
        target_kcal = int(
            plan.daily_kcal_target
            if plan is not None and plan.daily_kcal_target
            else (profile.daily_calorie_target if profile and profile.daily_calorie_target else 1800)
        )
        period_number = 1
        period_end = date.today()
        start_date = period_end - timedelta(days=plan_checkin.PERIOD_DAYS - 1)
        days = plan_checkin.PERIOD_DAYS
        expected_min, expected_max = plan_checkin.expected_weight_range(baseline, goal, days)

    actual_weight = float(payload.actual_weight_kg)
    max_diff = baseline * 0.20
    if abs(actual_weight - baseline) > max_diff:
        raise HTTPException(
            400,
            f"Chênh lệch quá 20% so với đầu kỳ {baseline:.1f} kg. Vui lòng kiểm tra lại.",
        )

    meal_log_days = int(
        db.query(func.count(func.distinct(MealLog.log_date)))
        .filter(
            MealLog.user_id == user.id,
            MealLog.log_date >= start_date,
            MealLog.log_date <= period_end,
        )
        .scalar()
        or 0
    )
    avg_kcal_row = (
        db.query(func.avg(MealLog.calories_kcal))
        .filter(
            MealLog.user_id == user.id,
            MealLog.log_date >= start_date,
            MealLog.log_date <= period_end,
        )
        .scalar()
    )
    avg_kcal_intake = round(float(avg_kcal_row), 1) if avg_kcal_row is not None else None

    previous_off_track = False
    if checkin is not None and checkin.previous_checkin_id is not None:
        prev = db.query(PlanCheckin).filter(PlanCheckin.id == checkin.previous_checkin_id).first()
        if prev is not None and prev.outcome_result in {"BELOW_EXPECTED_RANGE", "ABOVE_EXPECTED_RANGE"}:
            previous_off_track = True

    data_quality = plan_checkin.derive_data_quality(True, meal_log_days)
    adherence = plan_checkin.derive_adherence(payload.adherence_pct)
    outcome = plan_checkin.derive_outcome(actual_weight, expected_min, expected_max, data_quality, adherence)
    safety_flags = plan_checkin.derive_safety_flags(
        baseline,
        actual_weight,
        payload.energy_level,
        payload.hunger_level,
        payload.sleep_quality,
        goal,
    )
    recommendation = plan_checkin.derive_recommendation(
        data_quality, adherence, outcome, safety_flags, previous_off_track, goal
    )
    gender = profile.gender if profile is not None else None
    proposed_kcal = plan_checkin.propose_kcal_target(target_kcal, goal, recommendation, gender)
    reason = plan_checkin.RECOMMENDATION_REASONS.get(recommendation, "")

    return {
        "id": None,
        "plan_id": str(plan.id) if plan is not None else None,
        "period_number": period_number,
        "period_days": days,
        "start_date": start_date.isoformat(),
        "period_end": period_end.isoformat(),
        "status": "COMPLETED",
        "baseline_weight_kg": round(baseline, 1),
        "expected_weight_min_kg": round(expected_min, 2),
        "expected_weight_max_kg": round(expected_max, 2),
        "target_kcal_snapshot": target_kcal,
        "goal_snapshot": goal,
        "actual_weight_kg": round(actual_weight, 1),
        "actual_activity_level": payload.actual_activity_level,
        "adherence_pct": payload.adherence_pct,
        "notes": payload.notes,
        "meal_log_days": meal_log_days,
        "avg_kcal_intake": avg_kcal_intake,
        "weight_change_kg": round(actual_weight - baseline, 2),
        "data_quality_result": data_quality,
        "adherence_result": adherence,
        "outcome_result": outcome,
        "safety_flags": safety_flags,
        "recommendation": recommendation,
        "recommendation_reason": reason,
        "proposed_kcal_target": proposed_kcal,
        "ai_feedback": (
            f"Đánh giá tự động dựa trên dữ liệu hiện tại của bạn "
            f"(đầu kỳ {baseline:.1f} kg, {meal_log_days} ngày nhật ký trong đợt, "
            f"tuân thủ {payload.adherence_pct}%, mức mục tiêu {target_kcal} kcal/ngày). "
            f"{reason}"
        ),
        "feedback_status": "READY",
        "decision": None,
    }


@router.post("/checkins/current/simulate-due", response_model=PlanCheckinOut)
def simulate_current_checkin_due(
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ADMIN")),
):
    """Công cụ thử nghiệm: đưa kỳ hiện tại đến hạn mà không đổi ngày máy."""
    if settings.APP_ENV.lower() == "production":
        raise HTTPException(404, "Không tìm thấy chức năng này")
    try:
        checkin = plan_checkin.simulate_due_checkin(db, user)
        db.commit()
        db.refresh(checkin)
        return plan_checkin.checkin_to_dict(checkin)
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.post("/checkins/{checkin_id}/submit", response_model=PlanCheckinOut)
def submit_checkin(
    checkin_id: UUID,
    payload: CheckinSubmitIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        checkin = plan_checkin.submit_checkin(db, user, checkin_id, payload)
        db.commit()
        db.refresh(checkin)
        background_tasks.add_task(plan_checkin.process_feedback_now, db.get_bind(), checkin.id)
        return plan_checkin.checkin_to_dict(checkin)
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.post("/checkins/{checkin_id}/reopen", response_model=PlanCheckinOut)
def reopen_submitted_checkin(
    checkin_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        checkin = plan_checkin.reopen_checkin(db, user, checkin_id)
        db.commit()
        db.refresh(checkin)
        return plan_checkin.checkin_to_dict(checkin)
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.post("/checkins/{checkin_id}/decision")
def decide_checkin(
    checkin_id: UUID,
    payload: CheckinDecisionIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        if payload.action == "APPLY_ADJUSTMENT":
            params = plan_checkin.prepare_adjustment_job_params(db, user, checkin_id)
            db.commit()
            job = plan_jobs.enqueue(
                user.id,
                job_type="ADJUSTMENT",
                target_id=params["checkin_id"],
                target_kcal=params["target_kcal"],
                expected_active_plan_id=params["expected_active_plan_id"],
                note=params["note"],
                expected_recommendation=params["expected_recommendation"],
                expected_proposed_kcal=params["expected_proposed_kcal"],
            )
            return JSONResponse(
                status_code=202,
                content={
                    "job_id": job.id,
                    "status": job.status,
                    "job_type": job.job_type,
                },
            )
        checkin, next_period = plan_checkin.decide_checkin(db, user, checkin_id, payload.action)
        db.commit()
        return {
            "checkin": plan_checkin.checkin_to_dict(checkin),
            "next_checkin": (
                plan_checkin.checkin_to_dict(next_period) if next_period is not None else None
            ),
        }
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except (RuntimeError, ValueError) as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/evaluations")
def list_evaluations(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lịch sử chấm điểm các chu kỳ đã qua của người dùng."""
    rows = (
        db.query(PlanEvaluation, NutritionPlan.version)
        .join(NutritionPlan, NutritionPlan.id == PlanEvaluation.plan_id)  # type: ignore
        .filter(NutritionPlan.user_id == user.id)  # type: ignore
        .order_by(PlanEvaluation.period_start.desc())  # type: ignore
        .limit(limit)
        .all()
    )
    return [{**plan_evaluator.evaluation_to_dict(e), "plan_version": v} for e, v in rows]



@router.post("/jobs/evaluate-all", include_in_schema=False)
def evaluate_all(
    db: Session = Depends(get_db),
    _: User = Depends(require_role("ADMIN")),
):
    """Endpoint job cũ đã bị vô hiệu hóa để không sinh plan song song."""
    raise HTTPException(410, "Job đánh giá 7 ngày đã được thay bằng check-in 14 ngày")


# ---------- Duyệt y tế Pha 1 (MEDICAL) cho người dùng ----------

@router.get("/medical-status", response_model=MedicalStatusOut)
def get_medical_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Đọc trạng thái duyệt y tế hiện tại của người dùng (CHỈ ĐỌC, không ghi DB)."""
    active = plan_evaluator.active_plan(db, user)
    access = plan_access.get_plan_access(db, user, plan=active)
    latest = plan_access.latest_medical_review(db, user.id)
    directive = plan_access.active_directive(db, user.id)

    pending_resume = False
    if access["can_generate"] and latest is not None:
        if str(latest.status) == "ADJUSTED" or not access["can_use_current_plan"]:
            pending_resume = True
        elif str(latest.status) == "APPROVED":
            latest_chk = (
                db.query(PlanCheckin)
                .join(PlanCheckinSeries, PlanCheckinSeries.id == PlanCheckin.series_id)  # type: ignore[arg-type]
                .filter(
                    PlanCheckin.user_id == user.id,  # type: ignore[arg-type]
                    PlanCheckinSeries.status == "ACTIVE",  # type: ignore[arg-type]
                )
                .order_by(PlanCheckin.period_number.desc())  # type: ignore[attr-defined]
                .first()
            )
            if latest_chk is not None and (
                (str(latest_chk.status) == "COMPLETED" and latest_chk.decision is None)
                or str(latest_chk.status) == "MISSED"
            ):
                pending_resume = True

    draft_plan = (
        db.query(NutritionPlan)
        .filter(
            NutritionPlan.user_id == user.id,  # type: ignore[arg-type]
            NutritionPlan.status == "PENDING_EXPERT_REVIEW",  # type: ignore[arg-type]
        )
        .order_by(NutritionPlan.created_at.desc())
        .first()
    )
    pending_expert_plan = None
    if draft_plan is not None:
        draft_days = (draft_plan.content or {}).get("days") if isinstance(draft_plan.content, dict) else None
        pending_expert_plan = PendingExpertPlanOut(
            id=draft_plan.id,  # type: ignore[arg-type]
            created_at=draft_plan.created_at,  # type: ignore[arg-type]
            daily_kcal_target=int(draft_plan.daily_kcal_target),
            days_count=len(draft_days) if isinstance(draft_days, list) and draft_days else 7,
            expert_edited=bool(getattr(draft_plan, "expert_edited", False)),
            expert_review_note=getattr(draft_plan, "expert_review_note", None),
        )

    return MedicalStatusOut(
        mode=plan_access.medical_review_mode(),
        can_enter_queue=plan_access.can_enter_medical_queue(user),
        needs_medical_review=plan_access.needs_medical_review(user, db=db),
        under_medical_control=plan_access.is_under_medical_control(db, user),
        has_medical_review_consent=consent.has_consent(db, user.id, "MEDICAL_REVIEW"),
        has_cloud_ai_medical_consent=consent.has_consent(db, user.id, "CLOUD_AI_MEDICAL"),
        access=PlanAccessOut(**access),
        latest_review=latest,  # type: ignore[arg-type]
        active_directive=directive,  # type: ignore[arg-type]
        pending_resume=pending_resume,
        pending_expert_plan=pending_expert_plan,
        disclaimer=plan_access.MEDICAL_DISCLAIMER,
    )


def _require_medical_queue_and_consent(db: Session, user: User) -> None:
    if not plan_access.can_enter_medical_queue(user):
        raise HTTPException(
            403,
            "Hệ thống hiện chưa mở tiếp nhận hồ sơ duyệt y tế mới.",
        )
    if not consent.has_consent(db, user.id, "MEDICAL_REVIEW"):
        raise HTTPException(
            403,
            "Bạn cần bật đồng ý cho phép chuyên gia xem hồ sơ ẩn danh (MEDICAL_REVIEW) trước khi gửi.",
        )


@router.post("/medical-reviews", response_model=MedicalReviewUserOut)
def submit_medical_review(
    payload: MedicalReviewSubmitIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Gửi thông tin bổ sung vào hàng đợi duyệt y tế (chỉ khi mode và đồng ý hợp lệ)."""
    _require_medical_queue_and_consent(db, user)
    user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    db.refresh(user)

    if not (plan_access.is_under_medical_control(db, user) or plan_access.needs_medical_review(user, db=db)):
        raise HTTPException(422, "Hồ sơ của bạn hiện không thuộc diện cần duyệt y tế.")

    latest = plan_access.latest_medical_review(db, user.id)
    if latest is not None and str(latest.status) == "SEE_DOCTOR":
        raise HTTPException(
            409,
            "Hồ sơ đang có khuyến nghị gặp bác sĩ trực tiếp. Vui lòng dùng nút Gửi lại sau khi thăm khám.",
        )

    series_id = None
    checkin_id = None
    trigger_type = "INITIAL"
    if latest is not None:
        if str(latest.status) == "PENDING":
            row = plan_access.create_or_update_pending_review(
                db,
                user,
                trigger_type=str(latest.trigger_type),
                user_submitted=payload.user_submitted,
                allow_replace_pending=False,
            )
            db.commit()
            db.refresh(row)
            return row

        access = plan_access.get_plan_access(db, user)
        if access["reason_code"] == "MEDICAL_DIRECTIVE_EXPIRED":
            trigger_type = "EXPIRED"
        elif access["reason_code"] == "MEDICAL_PROFILE_CHANGED":
            trigger_type = "PROFILE_CHANGED"
        elif access["reason_code"] == "MEDICAL_NEED_MORE_INFO":
            trigger_type = "RESUBMIT"
        elif latest.checkin_id is not None:
            trigger_type = "CHECKIN"
            series_id = latest.series_id
            checkin_id = latest.checkin_id

    if trigger_type == "INITIAL":
        closed = (
            db.query(PlanCheckin)
            .filter(
                PlanCheckin.user_id == user.id,  # type: ignore[arg-type]
                PlanCheckin.status.in_(("COMPLETED", "MISSED")),  # type: ignore[attr-defined]
            )
            .order_by(PlanCheckin.period_number.desc())  # type: ignore[attr-defined]
            .first()
        )
        if closed is not None and (closed.status == "MISSED" or closed.decision is None):
            trigger_type = "MISSED_CHECKIN" if closed.status == "MISSED" else "CHECKIN"
            series_id = closed.series_id
            checkin_id = closed.id

    row = plan_access.create_or_update_pending_review(
        db,
        user,
        trigger_type=trigger_type,
        series_id=series_id,
        checkin_id=checkin_id,
        user_submitted=payload.user_submitted,
        allow_replace_pending=True,
    )
    if row is None:
        raise HTTPException(403, "Không thể tạo yêu cầu duyệt ở trạng thái hiện tại.")
    db.commit()
    db.refresh(row)
    return row


@router.post("/medical-reviews/resubmit", response_model=MedicalReviewUserOut, status_code=201)
def resubmit_medical_review(
    payload: MedicalReviewSubmitIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Tạo BẢN GHI MỚI (trigger RESUBMIT) khi kết quả trước là SEE_DOCTOR; không sửa bản ghi cũ."""
    _require_medical_queue_and_consent(db, user)
    user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    db.refresh(user)

    latest = plan_access.latest_medical_review(db, user.id)
    if latest is None or str(latest.status) != "SEE_DOCTOR":
        raise HTTPException(409, "Chỉ có thể gửi duyệt lại khi kết quả trước đó là SEE_DOCTOR.")

    row = plan_access.create_or_update_pending_review(
        db,
        user,
        trigger_type="RESUBMIT",
        series_id=latest.series_id,
        checkin_id=latest.checkin_id,
        user_submitted=payload.user_submitted,
        allow_replace_pending=False,
    )
    if row is None:
        raise HTTPException(403, "Không thể gửi duyệt lại ở trạng thái hiện tại.")
    db.commit()
    db.refresh(row)
    return row


@router.post("/medical-resume")
def medical_resume(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Tiếp tục lộ trình / mở kỳ mới / báo cần tạo lộ trình mới sau khi chuyên gia duyệt."""
    try:
        out = plan_checkin.resume_after_medical_review(db, user)
        db.commit()
        return out
    except PermissionError as exc:
        db.rollback()
        raise HTTPException(403, str(exc)) from exc
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
