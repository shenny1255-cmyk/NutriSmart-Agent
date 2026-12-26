from datetime import date, datetime, time, timedelta, timezone
import logging
from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.deps import get_db, get_current_user
from app.models import (
    User, ActivityLog, MealLog, Food, Exercise, BodyMetricHistory,
    PlanCheckin, PlanDailyProgress, NutritionPlan,
)
from app.schemas import (
    DailySummaryOut, ActivityIn, TodayActivityOut, PlanExerciseSyncOut,
    ManualMealIn, MealLogOut, MealIngredientsIn, ManualActivityIn, ActivityLogOut, WeightIn, WeightOut,
)
from app.services.diary_access import require_diary_plan
from app.services.calorie import calories_burned, manual_calories_limit
from app.services.body_metrics import latest_body_metric, upsert_body_metric
from app.services import food_library, plan_progress, plan_meals

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tracking", tags=["tracking"])
LOCAL_TIMEZONE = timezone(timedelta(hours=7))


def _bo_tick_lien_ket(db: Session, progress_id, item_key: str | None) -> None:
    """Giữ tiến độ và nhật ký đồng nhất khi người dùng xóa mục do lộ trình tạo."""
    if progress_id is None or not item_key:
        return
    progress = db.query(PlanDailyProgress).filter(
        PlanDailyProgress.id == progress_id
    ).with_for_update().first()
    if progress is None:
        return
    checkin = db.query(PlanCheckin).filter(
        PlanCheckin.id == cast(Any, progress.checkin_id)
    ).first()
    if checkin is not None and checkin.status != "OPEN":
        raise HTTPException(409, "Đợt này đã khóa và không còn nhận thay đổi")
    stored_items = cast(list[str], progress.checked_items)
    setattr(progress, "checked_items", [key for key in stored_items if key != item_key])


def _ngay_viet_nam(column):
    """Đổi TIMESTAMPTZ sang ngày Việt Nam trước khi lọc theo lịch địa phương."""
    from sqlalchemy import func
    return func.date(func.timezone("Asia/Bangkok", column))


def _ngay_cua_buoi_tap(log: ActivityLog) -> date:
    """Ngày (giờ Việt Nam) của buổi tập, để tìm đúng ngày trong Lộ trình."""
    moc = log.started_at or log.logged_at or datetime.now(LOCAL_TIMEZONE)
    if moc.tzinfo is None:
        moc = moc.replace(tzinfo=LOCAL_TIMEZONE)
    return moc.astimezone(LOCAL_TIMEZONE).date()


def _today_vn() -> date:
    """Trả về ngày theo múi giờ Việt Nam (Asia/Bangkok)."""
    return datetime.now(LOCAL_TIMEZONE).date()


def _device_estimates(db: Session, user: User, steps: int) -> tuple[float, float]:
    """Tính lại kcal và quãng đường bằng số đo đã lưu, không tin số client tự khai."""
    metric = latest_body_metric(db, user.id)
    weight_kg = float(metric.weight_kg) if metric and metric.weight_kg else 60.0
    height_cm = float(metric.height_cm) if metric and metric.height_cm else 170.0
    calories = round(steps * 0.04 * (weight_kg / 60), 1)
    distance = round(steps * ((height_cm * 0.414) / 100) / 1000, 2)
    return calories, distance


@router.get("/summary", response_model=list[DailySummaryOut])
def summary(
    days: int = 7,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from sqlalchemy import func
    since = _today_vn() - timedelta(days=days - 1)
    zero_plan_logs = (
        db.query(ActivityLog)
        .filter(
            ActivityLog.user_id == user.id,
            ActivityLog.source_type == "PLAN",
            ActivityLog.calories_burned <= 0,
            ActivityLog.duration_min > 0,
            _ngay_viet_nam(func.coalesce(ActivityLog.started_at, ActivityLog.logged_at)) >= since,
        )
        .all()
    )
    if zero_plan_logs:
        for log in zero_plan_logs:
            name = str(log.item_name_snapshot or "Đi bộ")
            _, _, calc_kcal = plan_progress._resolve_exercise_data(
                db, user, {"exercise": {"name": name, "duration_min": log.duration_min, "calories_kcal": 0}}
            )
            if calc_kcal > 0:
                log.calories_burned = calc_kcal
        db.commit()

    sql = text("""
        SELECT day, kcal_intake, kcal_burned,
               daily_calorie_target, kcal_remaining
        FROM v_daily_summary
        WHERE user_id = :uid AND day >= :since
        ORDER BY day
    """)
    rows = [dict(r) for r in db.execute(sql, {"uid": str(user.id), "since": since}).mappings().all()]
    today = datetime.now(LOCAL_TIMEZONE).date()
    if not any(r["day"] == today for r in rows):
        target = (user.profile.daily_calorie_target if user.profile else None) or 2000
        kcal_intake = float(db.query(func.coalesce(func.sum(MealLog.calories_kcal), 0)).filter(
            MealLog.user_id == user.id,  # type: ignore[arg-type]
            MealLog.log_date == today,  # type: ignore[arg-type]
        ).scalar() or 0)
        kcal_burned = float(db.query(func.coalesce(func.sum(ActivityLog.calories_burned), 0)).filter(
            ActivityLog.user_id == user.id,  # type: ignore[arg-type]
            _ngay_viet_nam(func.coalesce(ActivityLog.started_at, ActivityLog.logged_at)) == today,
        ).scalar() or 0)
        rows.append({
            "day": today,
            "kcal_intake": kcal_intake,
            "kcal_burned": kcal_burned,
            "daily_calorie_target": target,
            "kcal_remaining": float(target) - kcal_intake,
        })
        rows.sort(key=lambda x: x["day"])
    from app.services import training_energy
    training_energy.summary_targets(db, user, rows)
    return rows


@router.post("/daily-activity", response_model=TodayActivityOut)
def upsert_daily_activity(
    payload: ActivityIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_diary_plan),
):
    """Mobile gửi bước chân; backend tính kcal và tự tick vận động khi đủ ngưỡng."""
    today_vn = datetime.now(LOCAL_TIMEZONE).date()
    log_date = payload.log_date or today_vn
    if log_date != today_vn:
        raise HTTPException(422, "Ứng dụng chỉ được đồng bộ hoạt động của ngày hôm nay")
    try:
        from sqlalchemy import func

        # Khóa ngắn theo user để hai lần bấm đồng bộ đồng thời không tạo hai log MOBILE.
        db.query(User.id).filter(User.id == user.id).with_for_update().one()  # type: ignore[arg-type]

        # Tìm bản ghi hiện có cho ngày hôm đó (exercise_id IS NULL -> log từ Mobile)
        existing = (
            db.query(ActivityLog)
            .filter(
                ActivityLog.user_id == user.id,  # type: ignore
                _ngay_viet_nam(func.coalesce(ActivityLog.started_at, ActivityLog.logged_at)) == log_date,  # type: ignore
                or_(
                    ActivityLog.source_type == "MOBILE",  # type: ignore
                    ActivityLog.source_type.is_(None),  # type: ignore
                ),
                ActivityLog.exercise_id.is_(None),  # type: ignore
            )
            .first()
        )

        if existing:
            effective_steps = (
                payload.steps if payload.replace
                else max(int(existing.steps or 0), payload.steps)
            )
            existing.steps = effective_steps  # type: ignore
            existing.source_type = "MOBILE"
            if existing.started_at is None:
                setattr(
                    existing,
                    "started_at",
                    datetime.combine(log_date, time(hour=12), tzinfo=LOCAL_TIMEZONE),
                )
        else:
            effective_steps = payload.steps
            existing = ActivityLog(
                user_id=user.id,
                steps=effective_steps,
                started_at=datetime.combine(
                    log_date, time(hour=12), tzinfo=LOCAL_TIMEZONE
                ),
                source_type="MOBILE",
                item_name_snapshot="Hoạt động đồng bộ từ ứng dụng",
            )
            db.add(existing)

        trusted_calories, trusted_distance = _device_estimates(
            db, user, effective_steps
        )
        existing.calories_burned = trusted_calories
        db.flush()
        exercise_status = plan_progress.sync_mobile_exercise(
            db, user, existing, log_date, allow_uncheck=payload.replace
        )

        db.commit()
        db.refresh(existing)

        return TodayActivityOut(
            steps=int(existing.steps or 0),  # type: ignore
            calories_burned=float(existing.calories_burned or 0),  # type: ignore
            distance_km=trusted_distance,
            log_date=log_date,
            plan_exercise=(
                PlanExerciseSyncOut.model_validate(exercise_status)
                if exercise_status is not None else None
            ),
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Lỗi upsert_daily_activity: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/today-activity", response_model=TodayActivityOut)
def get_today_activity(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Web Dashboard gọi để lấy số bước + calo tiêu hao hôm nay từ Mobile."""
    from sqlalchemy import func
    today = datetime.now(LOCAL_TIMEZONE).date()
    log = (
        db.query(ActivityLog)
        .filter(
            ActivityLog.user_id == user.id,  # type: ignore
            _ngay_viet_nam(func.coalesce(ActivityLog.started_at, ActivityLog.logged_at)) == today,  # type: ignore
            or_(
                ActivityLog.source_type == "MOBILE",  # type: ignore
                ActivityLog.source_type.is_(None),  # type: ignore
            ),
            ActivityLog.exercise_id.is_(None),  # type: ignore
        )
        .first()
    )
    steps = int(log.steps) if log and log.steps else 0  # type: ignore
    calories = float(log.calories_burned) if log and log.calories_burned else 0.0  # type: ignore
    _, distance = _device_estimates(db, user, steps)

    return TodayActivityOut(
        steps=steps,
        calories_burned=calories,
        distance_km=distance,
        log_date=today,
        plan_exercise=(
            PlanExerciseSyncOut.model_validate(exercise_status)
            if (exercise_status := plan_progress.mobile_exercise_status(
                db, user, today, calories
            )) is not None else None
        ),
    )


# ---------- Nhật ký bữa ăn thủ công ----------
# Các hàm dưới nhận (db, user) trực tiếp để test gọi được mà không cần dựng HTTP.

def them_bua_an(db: Session, user: User, payload: ManualMealIn) -> MealLogOut:
    """Ghi một bữa ăn. Chọn món có sẵn hoặc gõ tên món mới (món mới được thêm vào danh mục)."""
    log_date = payload.log_date or _today_vn()

    food = None
    if payload.food_id:
        food = db.query(Food).filter(Food.id == payload.food_id).first()  # type: ignore
        if not food:
            raise HTTPException(404, "Không tìm thấy món ăn")
    elif payload.food_name:
        ten = payload.food_name.strip()
        # Trùng tên thì dùng lại, tránh phình bảng foods mỗi lần ghi nhật ký
        # So khớp chính xác (không phân biệt hoa thường): ilike sẽ coi '%' và '_' trong tên món là ký tự đại diện
        food = db.query(Food).filter(func.lower(Food.name) == ten.lower()).first()  # type: ignore
        if not food:
            if payload.calories_kcal is None:
                raise HTTPException(400, "Món mới cần nhập số calo")
            # Chỉ số người dùng không nhập giữ NULL (chưa biết), không ghi thành 0.
            known = payload.model_fields_set
            food = Food(
                name=ten,
                calories_kcal=payload.calories_kcal,
                protein_g=payload.protein_g if "protein_g" in known else None,
                carb_g=payload.carb_g if "carb_g" in known else None,
                fat_g=payload.fat_g if "fat_g" in known else None,
                fiber_g=payload.fiber_g,
                source=food_library.USER_SOURCE,
                created_by=user.id,
            )
            food_library.fill(food)
            db.add(food)
            db.flush()
    else:
        raise HTTPException(400, "Chọn món có sẵn hoặc nhập tên món")

    kcal_moi_phan = payload.calories_kcal if payload.calories_kcal is not None else float(food.calories_kcal)
    tong_kcal = round(kcal_moi_phan * payload.quantity, 2)

    log = MealLog(
        user_id=user.id,
        food_id=food.id,
        meal_type=payload.meal_type,
        quantity=payload.quantity,
        calories_kcal=tong_kcal,
        log_date=log_date,
        source_type="MANUAL",
        item_name_snapshot=str(food.name),
    )
    db.add(log)
    db.flush()
    synced = plan_progress.sync_meal_log_with_plan(db, user, log, log_date)
    db.commit()
    db.refresh(log)

    return MealLogOut(
        id=int(log.id),
        food_name=str(food.name),
        meal_type=str(log.meal_type),  # type: ignore
        quantity=float(log.quantity),
        calories_kcal=float(log.calories_kcal),
        protein_g=round(float(food.protein_g or 0) * float(log.quantity), 1) if food.protein_g is not None else None,
        carb_g=round(float(food.carb_g or 0) * float(log.quantity), 1) if food.carb_g is not None else None,
        fat_g=round(float(food.fat_g or 0) * float(log.quantity), 1) if food.fat_g is not None else None,
        fiber_g=round(float(food.fiber_g) * float(log.quantity), 1) if food.fiber_g is not None else None,
        log_date=log.log_date,  # type: ignore
        source_type=cast(str | None, log.source_type),
        plan_synced=synced is not None,
    )


def danh_sach_bua_an(db: Session, user: User, ngay: date) -> list[MealLogOut]:
    rows = (
        db.query(MealLog, Food.name, Food.protein_g, Food.carb_g, Food.fat_g, Food.fiber_g)  # type: ignore
        .outerjoin(Food, Food.id == MealLog.food_id)  # type: ignore
        .filter(MealLog.user_id == user.id, MealLog.log_date == ngay)  # type: ignore
        .order_by(MealLog.logged_at)
        .all()
    )
    progress_ids = [m.source_progress_id for m, *_ in rows if m.source_type == "PLAN" and m.source_progress_id]
    planned = {}
    if progress_ids:
        linked = (
            db.query(PlanDailyProgress, NutritionPlan)
            .join(NutritionPlan, NutritionPlan.id == PlanDailyProgress.plan_id)
            .filter(PlanDailyProgress.id.in_(progress_ids), PlanDailyProgress.user_id == user.id,
                    NutritionPlan.user_id == user.id)
            .all()
        )
        for progress, plan in linked:
            days = (plan.content or {}).get("days") or []
            index = progress.template_day_index
            if index is not None and 0 <= index < len(days):
                planned[progress.id] = days[index].get("meals") or []
    return [
        MealLogOut(
            id=int(m.id),
            food_name=str(ten or cast(str | None, m.item_name_snapshot) or "Món không rõ"),
            meal_type=str(m.meal_type),  # type: ignore
            quantity=float(m.quantity),
            calories_kcal=float(m.calories_kcal),
            **meal_log_nutrition(m, (prot, carb, fat, fiber), planned.get(m.source_progress_id, [])),
            log_date=m.log_date,  # type: ignore
            source_type=cast(str | None, m.source_type),
        )
        for m, ten, prot, carb, fat, fiber in rows
    ]


def meal_log_nutrition(log, catalog_values, planned_meals):
    """Bữa PLAN không có food_id: lấy số từ đúng món đã ghi, giữ cờ dữ liệu chưa đầy đủ."""
    if getattr(log, 'nutrition_snapshot', None) is not None:
        return {**{key: log.nutrition_snapshot.get(key) for key in ('protein_g', 'carb_g', 'fat_g', 'fiber_g')}, 'nutrition_partial': [], 'components': log.components or []}
    snapshot = str(log.item_name_snapshot or "")
    planned = next((meal for meal in planned_meals if meal.get("name") == snapshot), None)
    description = plan_meals.describe(planned or {"name": snapshot})
    nutrition = description.get("nutrition") or {}
    partial = set(description.get("nutrition_partial") or [])
    output = {}
    for field, catalog in zip(("protein_g", "carb_g", "fat_g", "fiber_g"), (*catalog_values, *([None] if len(catalog_values) == 3 else []))):
        if catalog is not None:
            output[field] = round(float(catalog) * float(log.quantity), 1)
        else:
            value = nutrition.get(field)
            # Nutrition trong món PLAN là tổng khẩu phần, không nhân lại quantity của log PLAN.
            factor = 1 if log.source_type == "PLAN" else float(log.quantity)
            output[field] = round(float(value) * factor, 1) if value is not None else None
    from app.services.diary_ingredients import initial_components
    output["components"] = initial_components(snapshot)
    output["nutrition_partial"] = sorted(field for field in partial if output.get(field) is not None)
    return output


def xoa_bua_an(db: Session, user: User, log_id: int) -> None:
    log = (
        db.query(MealLog)
        .filter(MealLog.id == log_id, MealLog.user_id == user.id)  # type: ignore
        .first()
    )
    if not log:
        raise HTTPException(404, "Không tìm thấy bữa ăn trong nhật ký")
    _bo_tick_lien_ket(
        db,
        cast(Any, log.source_progress_id),
        cast(str | None, log.source_item_key),
    )
    db.delete(log)
    db.commit()


@router.post("/meals", response_model=MealLogOut)
def api_them_bua_an(
    payload: ManualMealIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_diary_plan),
):
    return them_bua_an(db, user, payload)


@router.get("/meals", response_model=list[MealLogOut])
def api_danh_sach_bua_an(
    d: date | None = Query(None, description="Ngày cần xem, mặc định hôm nay"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return danh_sach_bua_an(db, user, d or _today_vn())


@router.delete("/meals/{log_id}", status_code=204)
def api_xoa_bua_an(
    log_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    xoa_bua_an(db, user, log_id)




# ---------- Nhật ký vận động thủ công ----------

def _gan_gio_vn(value: datetime | None) -> datetime | None:
    """Gắn múi giờ Việt Nam cho datetime không kèm múi giờ; giữ nguyên nếu đã có."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=LOCAL_TIMEZONE)


def them_van_dong(db: Session, user: User, payload: ManualActivityIn) -> ActivityLogOut:
    """Ghi một buổi tập. Không nhập calo thì tự tính theo MET × cân nặng × số phút."""
    bai_tap = db.query(Exercise).filter(Exercise.id == payload.exercise_id).first() if payload.exercise_id is not None else None
    if payload.exercise_id is not None and not bai_tap:
        raise HTTPException(404, "Không tìm thấy bài tập")
    exercise_name = str(bai_tap.name) if bai_tap else payload.exercise_name

    metric = latest_body_metric(db, user.id)
    can_nang = metric.weight_kg if metric else None
    kcal_du_kien, kcal_toi_da = manual_calories_limit(
        float(bai_tap.met_value) if bai_tap and bai_tap.met_value else None, float(can_nang) if can_nang else None, payload.duration_min
    )
    kcal = payload.calories_burned
    if kcal is None:
        kcal = kcal_du_kien
        if kcal <= 0:
            raise HTTPException(
                422,
                "Không thể tự tính kcal. Vui lòng cập nhật cân nặng hoặc tự nhập kcal lớn hơn 0.",
            )
    elif kcal > kcal_toi_da:
        du_kien = f" khoảng {round(kcal_du_kien)} kcal" if kcal_du_kien > 0 else ""
        raise HTTPException(
            422,
            f"Kcal nhập vào quá cao so với bài tập và thời gian. Hệ thống ước tính{du_kien}.",
        )

    # Giờ không kèm múi giờ được hiểu là giờ Việt Nam (tránh Postgres coi là UTC → lệch sang hôm sau)
    started_at = _gan_gio_vn(payload.started_at) or datetime.now(LOCAL_TIMEZONE)
    ended_at = _gan_gio_vn(payload.ended_at)
    activity_date = started_at.astimezone(LOCAL_TIMEZONE).date()
    if activity_date > _today_vn():
        raise HTTPException(422, "Không thể ghi buổi tập cho ngày trong tương lai.")

    log = ActivityLog(
        user_id=user.id,
        exercise_id=bai_tap.id if bai_tap else None,
        steps=payload.steps,
        duration_min=payload.duration_min,
        calories_burned=kcal,
        started_at=started_at,
        ended_at=ended_at,
        source_type="MANUAL",
        item_name_snapshot=exercise_name,
    )
    db.add(log)
    db.flush()
    # Đủ kcal bài tập của lộ trình hôm đó → tự tick mục vận động (giống bữa ăn)
    synced = plan_progress.sync_activity_log_with_plan(db, user, activity_date)
    db.commit()
    db.refresh(log)

    return ActivityLogOut(
        id=int(log.id), exercise_name=exercise_name, duration_min=int(log.duration_min or 0),  # type: ignore
        calories_burned=float(log.calories_burned or 0), steps=int(log.steps or 0),  # type: ignore
        started_at=log.started_at, ended_at=log.ended_at, logged_at=log.logged_at,  # type: ignore
        source_type=cast(str | None, log.source_type),
        plan_synced=bool(synced and synced["checked"]),
        plan_remaining_kcal=synced["remaining_kcal"] if synced else None,
    )


def danh_sach_van_dong(db: Session, user: User, ngay: date) -> list[ActivityLogOut]:
    from sqlalchemy import func
    rows = (
        db.query(ActivityLog, Exercise.name)  # type: ignore
        .outerjoin(Exercise, Exercise.id == ActivityLog.exercise_id)  # type: ignore
        .filter(
            ActivityLog.user_id == user.id,
            _ngay_viet_nam(func.coalesce(ActivityLog.started_at, ActivityLog.logged_at)) == ngay,
            or_(
                ActivityLog.exercise_id.isnot(None),  # type: ignore
                ActivityLog.source_type == "PLAN",  # type: ignore
                ActivityLog.source_type == "MOBILE",  # type: ignore
                ActivityLog.source_type == "GYM",  # type: ignore
                ActivityLog.source_type == "MANUAL",
            ),
        )
        .order_by(ActivityLog.id)  # type: ignore
        .all()
    )
    has_repair = False
    for a, ten in rows:
        if a.source_type == "PLAN" and float(a.calories_burned or 0) <= 0 and (a.duration_min or 0) > 0:
            name = str(ten or a.item_name_snapshot or "Đi bộ")
            _, _, calc_kcal = plan_progress._resolve_exercise_data(
                db, user, {"exercise": {"name": name, "duration_min": a.duration_min, "calories_kcal": 0}}
            )
            if calc_kcal > 0:
                a.calories_burned = calc_kcal
                has_repair = True
    if has_repair:
        db.commit()

    return [
        ActivityLogOut(
            id=int(a.id), exercise_name=str(ten or cast(str | None, a.item_name_snapshot) or "Vận động"), duration_min=int(a.duration_min or 0),  # type: ignore
            calories_burned=float(a.calories_burned or 0), steps=int(a.steps or 0),  # type: ignore
            started_at=a.started_at, ended_at=a.ended_at, logged_at=a.logged_at,  # type: ignore
            source_type=cast(str | None, a.source_type),
        )
        for a, ten in rows
    ]


def xoa_van_dong(db: Session, user: User, log_id: int) -> None:
    log = (
        db.query(ActivityLog)
        .filter(ActivityLog.id == log_id, ActivityLog.user_id == user.id)  # type: ignore
        .first()
    )
    if not log:
        raise HTTPException(404, "Không tìm thấy buổi tập trong nhật ký")
    ts = log.started_at or log.logged_at
    activity_date = (
        ts.astimezone(LOCAL_TIMEZONE).date()
        if ts is not None and ts.tzinfo is not None
        else (ts.date() if ts is not None else _today_vn())
    )
    _bo_tick_lien_ket(
        db,
        cast(Any, log.source_progress_id),
        cast(str | None, log.source_item_key),
    )
    ngay = _ngay_cua_buoi_tap(log)
    la_buoi_tap_tu_ghi = log.source_type == "MANUAL"
    db.delete(log)
    db.flush()
    plan_progress.sync_activity_log_with_plan(db, user, activity_date)
    db.commit()


@router.post("/activities", response_model=ActivityLogOut)
def api_them_van_dong(
    payload: ManualActivityIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_diary_plan),
):
    return them_van_dong(db, user, payload)


@router.get("/activities", response_model=list[ActivityLogOut])
def api_danh_sach_van_dong(
    d: date | None = Query(None, description="Ngày cần xem, mặc định hôm nay"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return danh_sach_van_dong(db, user, d or _today_vn())


@router.delete("/activities/{log_id}", status_code=204)
def api_xoa_van_dong(
    log_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    xoa_van_dong(db, user, log_id)


# ---------- Cân nặng ----------

def cap_nhat_can_nang(db: Session, user: User, payload: WeightIn) -> WeightOut:
    """Cập nhật cân nặng trong bảng lịch sử (mỗi ngày một bản ghi).

    Mục tiêu calo KHÔNG đổi ở đây: nó do lộ trình quản lý và được hiệu chỉnh
    sau mỗi chu kỳ check-in 14 ngày (xem services/plan_checkin.py).
    """
    if not user.profile:
        raise HTTPException(400, "Chưa có hồ sơ sức khỏe")

    ngay = payload.recorded_at or _today_vn()

    row = upsert_body_metric(
        db,
        user.id,
        weight_kg=payload.weight_kg,
        recorded_at=ngay,
    )

    db.commit()
    db.refresh(row)
    return WeightOut(
        recorded_at=row.recorded_at,  # type: ignore
        weight_kg=float(row.weight_kg) if row.weight_kg is not None else 0.0,  # type: ignore
        bmi=row.bmi,
    )


def lich_su_can_nang(db: Session, user: User, days: int = 90) -> list[WeightOut]:
    tu_ngay = _today_vn() - timedelta(days=days)
    rows = (
        db.query(BodyMetricHistory)
        .filter(BodyMetricHistory.user_id == user.id, BodyMetricHistory.recorded_at >= tu_ngay)  # type: ignore
        .order_by(BodyMetricHistory.recorded_at)  # type: ignore
        .all()
    )
    return [
        WeightOut(
            recorded_at=r.recorded_at,  # type: ignore
            weight_kg=float(r.weight_kg) if r.weight_kg is not None else 0.0,  # type: ignore
            bmi=r.bmi,
        )
        for r in rows if r.weight_kg is not None
    ]


@router.put("/weight", response_model=WeightOut)
def api_cap_nhat_can_nang(
    payload: WeightIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return cap_nhat_can_nang(db, user, payload)


@router.get("/weight", response_model=list[WeightOut])
def api_lich_su_can_nang(
    days: int = Query(90, ge=7, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return lich_su_can_nang(db, user, days)


@router.get('/ingredients')
def api_ingredients(user: User = Depends(get_current_user)):
    from app.services.diary_ingredients import ingredient_names
    return ingredient_names()


@router.patch('/meals/{log_id}/ingredients', response_model=MealLogOut)
def update_meal_ingredients(log_id: int, payload: MealIngredientsIn, db: Session = Depends(get_db), user: User = Depends(require_diary_plan)):
    from app.services.diary_ingredients import calculate
    # Khóa user trước check-in/progress/log để tuần tự với thao tác tick.
    db.query(User.id).filter(User.id == user.id).with_for_update().one()
    log = db.query(MealLog).filter(MealLog.id == log_id, MealLog.user_id == user.id).with_for_update().first()
    if log is None:
        raise HTTPException(404, 'Không tìm thấy bữa ăn trong nhật ký')
    if log.log_date > _today_vn():
        raise HTTPException(422, 'Không sửa nhật ký của ngày tương lai')
    if log.source_progress_id:
        progress = db.query(PlanDailyProgress).filter(PlanDailyProgress.id == log.source_progress_id).first()
        checkin = db.query(PlanCheckin).filter(PlanCheckin.id == progress.checkin_id).first() if progress else None
        if checkin and checkin.status != 'OPEN':
            raise HTTPException(409, 'Đợt này đã khóa và không còn nhận thay đổi')
    try:
        components, totals = calculate([item.model_dump() for item in payload.components])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    log.components = components
    log.nutrition_snapshot = {key: value for key, value in totals.items() if key != 'energy_kcal'}
    log.calories_kcal = totals['energy_kcal']
    db.commit()
    return next(row for row in danh_sach_bua_an(db, user, log.log_date) if row.id == log.id)
