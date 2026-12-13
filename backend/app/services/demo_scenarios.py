"""Seeder idempotent tạo bộ tài khoản demo đa tình huống (dùng chung mật khẩu `demo1234`).

Được gọi bởi `POST /api/v1/demo/seed` và CLI `scripts/seed_demo_scenarios.py`.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import random
from typing import Any
import uuid

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import (
    ActivityLevel,
    ActivityLog,
    BodyMetricHistory,
    MealLog,
    MedicalAttachment,
    MedicalReview,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    PlanDailyProgress,
    StaffProfile,
    User,
    UserAllergen,
    UserConsent,
    UserMedicalCondition,
    UserProfile,
)
from app.security import create_access_token, hash_password
from app.services import goal_risk, guardrails, medical_records, plan_checkin, plan_generator, plan_progress
from app.services.calorie import resolve_calorie_target

DEMO_EMAIL = "demo@nutrismart.vn"
DEMO_PASSWORD = "demo1234"
DEMO_NAME = "Người dùng Demo"
LOCAL_TIMEZONE = plan_progress.LOCAL_TIMEZONE

LEGACY_DEMO_EMAILS: tuple[str, ...] = (
    "expert1@nutrismart.vn",
    "user1@nutrismart.vn",
    "user2@nutrismart.vn",
    "pending@nutrismart.vn",
    "newuser@nutrismart.vn",
)

DEMO_ACCOUNTS: list[dict[str, str]] = [
    {
        "email": "demo@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "ADMIN",
        "full_name": DEMO_NAME,
        "scenario": "Admin mặc định + dữ liệu mẫu 7 ngày & kỳ check-in 14 ngày đến hạn",
    },
    {
        "email": "bacsi@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "EXPERT",
        "full_name": "BS. Lê Minh Quang",
        "scenario": "Chuyên gia dinh dưỡng (kiểm duyệt hồ sơ y tế & lộ trình AI)",
    },
    {
        "email": "30ngay@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Nguyễn Văn An",
        "scenario": "Lộ trình 30 ngày hoàn thành & chương trình đang chạy có 3 ngày hoàn thành, đủ 7 ngày nhật ký và check-in đến hạn hôm nay",
    },
    {
        "email": "bobua@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Trần Thị Bích",
        "scenario": "Lộ trình 14 ngày không hoàn hảo (lỡ ngày 3, bỏ bữa sáng ngày 4 thiếu calo, tick thiếu ngày 5, hôm nay ngày 7) + 2 hồ sơ y tế",
    },
    {
        "email": "choduyet@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Phạm Minh Khôi",
        "scenario": "Hồ sơ y tế PDF chờ duyệt & Lộ trình đang chờ duyệt",
    },
    {
        "email": "taikhoanmoi@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Lê Thảo Vy",
        "scenario": "Tài khoản mới chưa có lộ trình & chưa có hồ sơ y tế (ẩn tab Lịch sử lộ trình)",
    },
]

_MEAL_SLOT_CONFIG: dict[int, tuple[str, int, int]] = {
    0: ("BREAKFAST", 7, 30),
    1: ("LUNCH", 12, 15),
    2: ("DINNER", 18, 45),
}


def _vn_dt(day: date, hour: int, minute: int = 0) -> datetime:
    """Tạo mốc thời gian có múi giờ Việt Nam (UTC+7)."""
    return datetime.combine(day, time(hour=hour, minute=minute), tzinfo=LOCAL_TIMEZONE)


def build_sample_pdf_bytes(title_line: str, body_line: str) -> bytes:
    """Tạo tệp PDF 1 trang hợp lệ tối giản để xem tại chỗ và tải xuống."""
    safe_title = title_line.replace("\\", " ").replace("(", "[").replace(")", "]")
    safe_body = body_line.replace("\\", " ").replace("(", "[").replace(")", "]")
    stream = f"BT\n/F1 14 Tf\n50 760 Td\n({safe_title}) Tj\n0 -24 Td\n({safe_body}) Tj\nET\n".encode("latin-1", "replace")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def _cleanup_demo_users(db: Session, emails: list[str]) -> None:
    """Xóa hàng loạt các tài khoản demo (gồm cả email cũ) trong ít truy vấn nhất."""
    uid_rows = db.execute(
        text("SELECT id FROM users WHERE lower(email) = ANY(CAST(:emails AS text[]))"),
        {"emails": [e.lower() for e in emails]},
    ).all()
    uids = [str(r[0]) for r in uid_rows]
    if not uids:
        return
    db.execute(text("DELETE FROM audit_logs WHERE actor_id = ANY(CAST(:uids AS uuid[]))"), {"uids": uids})
    db.execute(text("UPDATE documents SET uploaded_by = NULL WHERE uploaded_by = ANY(CAST(:uids AS uuid[]))"), {"uids": uids})
    db.execute(text("UPDATE documents SET approved_by = NULL WHERE approved_by = ANY(CAST(:uids AS uuid[]))"), {"uids": uids})
    db.execute(text("DELETE FROM users WHERE id = ANY(CAST(:uids AS uuid[]))"), {"uids": uids})
    db.flush()


def _create_user_with_profile(
    db: Session,
    *,
    email: str,
    full_name: str,
    role: str,
    password_hash: str,
    multipliers: dict[int, float],
    gender: str = "MALE",
    birth_date: date = date(1998, 5, 15),
    height_cm: float = 170.0,
    weight_kg: float = 68.0,
    activity_level: int = 3,
    goal: str = "LOSE_WEIGHT",
    target_weight_kg: float | None = None,
    goal_weeks: int | None = None,
) -> tuple[User, int]:
    """Tạo tài khoản kèm hồ sơ `user_profile` (chưa flush để gom batch)."""
    target = resolve_calorie_target(
        gender=gender,
        birth_date=birth_date,
        height_cm=height_cm,
        weight_kg=weight_kg,
        activity_multiplier=multipliers.get(activity_level, 1.55),
        goal=goal,
    )
    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=password_hash,
        role=role,
    )
    user.profile = UserProfile(
        user_id=user.id,
        full_name=full_name,
        gender=gender,
        birth_date=birth_date,
        activity_level=activity_level,
        goal=goal,
        daily_calorie_target=target,
        target_weight_kg=target_weight_kg,
        goal_weeks=goal_weeks,
    )
    db.add(user)
    return user, target


def _build_body_metrics_rows(
    user_id: uuid.UUID,
    today: date,
    *,
    height_cm: float,
    start_weight_kg: float,
    days: int,
    step_kg: float = -0.1,
) -> list[BodyMetricHistory]:
    """Tạo chuỗi số đo cơ thể theo từng ngày từ quá khứ tới `today`."""
    start_day = today - timedelta(days=days - 1)
    return [
        BodyMetricHistory(
            user_id=user_id,
            recorded_at=start_day + timedelta(days=offset),
            height_cm=height_cm,
            weight_kg=round(float(start_weight_kg) + offset * step_kg, 2),
        )
        for offset in range(days)
    ]


def _append_manual_logs(
    meal_rows: list[MealLog],
    activity_rows: list[ActivityLog],
    *,
    user_id: uuid.UUID,
    today: date,
    target: int,
    mon_an: list[Any],
    ex_ids: list[Any],
    days: int = 7,
) -> None:
    """Sinh nhật ký ăn uống & vận động mẫu theo giờ Việt Nam để gom batch insert."""
    rng = random.Random(str(user_id))
    for d in range(days - 1, -1, -1):
        day = today - timedelta(days=d)
        if mon_an:
            for meal, ratio, hour in [("BREAKFAST", 0.3, 7), ("LUNCH", 0.4, 12), ("DINNER", 0.3, 19)]:
                fid, kcal_mon, food_name = rng.choice(mon_an)
                phan = max(0.5, round((target * ratio) / float(kcal_mon) * 2) / 2)
                kcal = round(float(kcal_mon) * phan, 1)
                meal_rows.append(MealLog(
                    user_id=user_id,
                    food_id=fid,
                    meal_type=meal,
                    quantity=phan,
                    calories_kcal=kcal,
                    logged_at=_vn_dt(day, hour, 15),
                    log_date=day,
                    source_type="MANUAL",
                    item_name_snapshot=str(food_name),
                ))
        if ex_ids:
            dur = rng.randint(20, 45)
            started = _vn_dt(day, 7, 0)
            activity_rows.append(ActivityLog(
                user_id=user_id,
                exercise_id=rng.choice(ex_ids),
                steps=rng.randint(4500, 9000),
                duration_min=dur,
                calories_burned=rng.randint(180, 380),
                started_at=started,
                ended_at=started + timedelta(minutes=dur),
                logged_at=_vn_dt(day, 8, 0),
                source_type="MANUAL",
                item_name_snapshot="Vận động hằng ngày",
            ))


def _append_plan_day_logs(
    meal_rows: list[MealLog],
    activity_rows: list[ActivityLog],
    *,
    user_id: uuid.UUID,
    progress_id: uuid.UUID,
    p_date: date,
    day_tpl: dict[str, Any],
    meal_slots: tuple[int, ...],
    include_exercise: bool,
    ex_id: int | None,
    kcal_delta: float = 0.0,
    steps: int = 6500,
) -> None:
    """Sinh MealLog & ActivityLog gắn `PlanDailyProgress` cho một ngày trong lộ trình."""
    meals = day_tpl.get("meals") or []
    for slot in meal_slots:
        if slot >= len(meals) or slot not in _MEAL_SLOT_CONFIG:
            continue
        meal = meals[slot]
        mtype, hour, minute = _MEAL_SLOT_CONFIG[slot]
        base_kcal = float(meal.get("kcal") or 0)
        kcal = round(max(120.0, base_kcal + kcal_delta / max(1, len(meal_slots))), 1)
        meal_rows.append(MealLog(
            user_id=user_id,
            meal_type=mtype,
            quantity=1,
            calories_kcal=kcal,
            log_date=p_date,
            logged_at=_vn_dt(p_date, hour, minute),
            source_type="PLAN",
            source_progress_id=progress_id,
            source_item_key=f"meal:{slot}",
            item_name_snapshot=str(meal.get("name") or "Bữa ăn theo lộ trình"),
        ))

    if include_exercise:
        ex_info = day_tpl.get("exercise")
        if isinstance(ex_info, dict):
            ex_name = str(ex_info.get("name") or "Đi bộ nhanh")
            dur = max(15, int(ex_info.get("duration_min") or 30))
            burn = max(120.0, float(ex_info.get("calories_kcal") or 220))
        else:
            ex_name = str(ex_info or "Đi bộ nhanh")
            dur = 30
            burn = 220.0
        started = _vn_dt(p_date, 17, 30)
        activity_rows.append(ActivityLog(
            user_id=user_id,
            exercise_id=ex_id,
            steps=steps,
            duration_min=dur,
            calories_burned=round(burn, 1),
            started_at=started,
            ended_at=started + timedelta(minutes=dur),
            logged_at=_vn_dt(p_date, 18, 15),
            source_type="PLAN",
            source_progress_id=progress_id,
            source_item_key="exercise",
            item_name_snapshot=ex_name,
        ))


def _validated_content(db: Session, user: User, target: int, weight_kg: float, exercises_catalog: Any) -> dict[str, Any]:
    """Sinh thực đơn mẫu 7 ngày vượt qua đầy đủ guardrail an toàn."""
    db.refresh(user)
    gp = guardrails.profile_from_user(user)
    raw = plan_generator.fallback_content(target, profile=gp)
    ok, reasons, sanitized = guardrails.validate_plan_for_activation(
        raw, gp, target_kcal=target, exercises_catalog=exercises_catalog, weight_kg=weight_kg,
    )
    if not ok or sanitized is None:
        raise HTTPException(422, f"Thực đơn demo không đạt kiểm tra an toàn: {reasons}")
    return sanitized


def seed_all_demo_scenarios(db: Session) -> dict[str, Any]:
    """Tạo/làm mới idempotent bộ 6 tài khoản demo cho toàn bộ tình huống kiểm thử."""
    all_emails = [a["email"] for a in DEMO_ACCOUNTS] + list(LEGACY_DEMO_EMAILS)
    _cleanup_demo_users(db, all_emails)

    mon_an = db.execute(text("SELECT id, calories_kcal, name FROM foods WHERE calories_kcal > 0 ORDER BY name LIMIT 12")).all()
    ex_ids = [r[0] for r in db.execute(text("SELECT id FROM exercises ORDER BY id LIMIT 5")).all()]
    multipliers = {
        int(row.id): float(row.calorie_multiplier)
        for row in db.query(ActivityLevel).all()
    }
    exercises_catalog = plan_generator.load_exercises_catalog(db)
    shared_hash = hash_password(DEMO_PASSWORD)
    today = plan_progress.today_vn()
    now = datetime.now(timezone.utc)

    # Tạo 6 tài khoản & hồ sơ nền trước trong cùng một batch
    admin_u, admin_target = _create_user_with_profile(
        db, email=DEMO_EMAIL, full_name=DEMO_NAME, role="ADMIN", password_hash=shared_hash, multipliers=multipliers,
        gender="MALE", birth_date=date(2000, 1, 1), height_cm=170.0, weight_kg=68.0, activity_level=3,
        goal="LOSE_WEIGHT", target_weight_kg=64.0, goal_weeks=8,
    )
    expert_u, _ = _create_user_with_profile(
        db, email="bacsi@nutrismart.vn", full_name="BS. Lê Minh Quang", role="EXPERT", password_hash=shared_hash, multipliers=multipliers,
        gender="MALE", birth_date=date(1988, 3, 12), height_cm=172.0, weight_kg=67.0, activity_level=3, goal="MAINTAIN",
    )
    u30, u30_target = _create_user_with_profile(
        db, email="30ngay@nutrismart.vn", full_name="Nguyễn Văn An", role="USER", password_hash=shared_hash, multipliers=multipliers,
        gender="MALE", birth_date=date(1996, 8, 20), height_cm=173.0, weight_kg=75.0, activity_level=3,
        goal="LOSE_WEIGHT", target_weight_kg=70.0, goal_weeks=8,
    )
    u_bobua, u_bobua_target = _create_user_with_profile(
        db, email="bobua@nutrismart.vn", full_name="Trần Thị Bích", role="USER", password_hash=shared_hash, multipliers=multipliers,
        gender="FEMALE", birth_date=date(1994, 4, 10), height_cm=160.0, weight_kg=62.0, activity_level=2,
        goal="LOSE_WEIGHT", target_weight_kg=58.0, goal_weeks=8,
    )
    u_pend, pend_target = _create_user_with_profile(
        db, email="choduyet@nutrismart.vn", full_name="Phạm Minh Khôi", role="USER", password_hash=shared_hash, multipliers=multipliers,
        gender="MALE", birth_date=date(1990, 11, 5), height_cm=168.0, weight_kg=74.0, activity_level=2,
        goal="LOSE_WEIGHT", target_weight_kg=68.0, goal_weeks=12,
    )
    u_new, _ = _create_user_with_profile(
        db, email="taikhoanmoi@nutrismart.vn", full_name="Lê Thảo Vy", role="USER", password_hash=shared_hash, multipliers=multipliers,
        gender="FEMALE", birth_date=date(2001, 2, 14), height_cm=162.0, weight_kg=54.0, activity_level=3, goal="MAINTAIN",
    )
    db.flush()

    exp_code_taken = db.execute(text("SELECT 1 FROM staff_profiles WHERE staff_code = 'STF-EXP001'")).first() is not None
    extra_records: list[Any] = [
        StaffProfile(
            user_id=admin_u.id, staff_code=f"STF-ADM{uuid.uuid4().hex[:4].upper()}",
            full_name=DEMO_NAME, employment_status="ACTIVE",
        ),
        StaffProfile(
            user_id=expert_u.id,
            staff_code=f"STF-EXP{uuid.uuid4().hex[:4].upper()}" if exp_code_taken else "STF-EXP001",
            full_name="BS. Lê Minh Quang",
            specialization="Dinh dưỡng lâm sàng", qualification="Thạc sĩ Y học", employment_status="ACTIVE",
        ),
        UserConsent(user_id=u_bobua.id, consent_type="MEDICAL_REVIEW", granted=True, version="v1", source="DEMO"),
        UserConsent(user_id=u_pend.id, consent_type="MEDICAL_REVIEW", granted=True, version="v1", source="DEMO"),
    ]
    if db.execute(text("SELECT 1 FROM medical_conditions WHERE id = 1")).first():
        extra_records.append(UserMedicalCondition(user_id=admin_u.id, condition_id=1))
    if db.execute(text("SELECT 1 FROM allergens WHERE id = 1")).first():
        extra_records.append(UserAllergen(user_id=admin_u.id, allergen_id=1))
    db.add_all(extra_records)

    # Gom toàn bộ BodyMetricHistory (38 ngày cho 30ngay, 7 ngày cho demo/bobua/choduyet, 2 ngày cho taikhoanmoi)
    body_metrics_rows: list[BodyMetricHistory] = [
        *_build_body_metrics_rows(admin_u.id, today, height_cm=170.0, start_weight_kg=68.6, days=7, step_kg=-0.1),
        BodyMetricHistory(user_id=expert_u.id, recorded_at=today, height_cm=172.0, weight_kg=67.0),
        *_build_body_metrics_rows(u30.id, today, height_cm=173.0, start_weight_kg=78.0, days=38, step_kg=-0.1),
        *_build_body_metrics_rows(u_bobua.id, today, height_cm=160.0, start_weight_kg=62.2, days=7, step_kg=-0.05),
        *_build_body_metrics_rows(u_pend.id, today, height_cm=168.0, start_weight_kg=74.6, days=7, step_kg=-0.1),
        *_build_body_metrics_rows(u_new.id, today, height_cm=162.0, start_weight_kg=54.1, days=2, step_kg=-0.1),
    ]
    db.add_all(body_metrics_rows)
    db.flush()

    progress_rows: list[PlanDailyProgress] = []
    meal_log_rows: list[MealLog] = []
    activity_log_rows: list[ActivityLog] = []

    # 1. demo@nutrismart.vn (ADMIN): dữ liệu mẫu 7 ngày & kỳ check-in 14 ngày đến hạn
    _append_manual_logs(
        meal_log_rows, activity_log_rows,
        user_id=admin_u.id, today=today, target=admin_target, mon_an=mon_an, ex_ids=ex_ids, days=7,
    )
    admin_content = _validated_content(db, admin_u, admin_target, 68.0, exercises_catalog)
    admin_plan = NutritionPlan(
        user_id=admin_u.id, version=1, start_date=today - timedelta(days=14), end_date=today - timedelta(days=1),
        daily_kcal_target=admin_target, goal="LOSE_WEIGHT", content=admin_content, status="ACTIVE",
    )
    db.add(admin_plan); db.flush()
    admin_risk = goal_risk.assess_goal("LOSE_WEIGHT", 68.0, 64.0, 8, 170.0)["level"]
    plan_checkin.start_new_series(
        db, admin_u, admin_plan, today=today - timedelta(days=14),
        baseline_weight_kg=68.0, target_weight_kg=64.0, goal_weeks=8, goal_risk_level=admin_risk,
    )

    # 3. 30ngay@nutrismart.vn: Lộ trình 30 ngày COMPLETED + Lộ trình ACTIVE đã tick 3 ngày đầu
    u30_content = _validated_content(db, u30, u30_target, 75.0, exercises_catalog)
    u30_days = u30_content["days"]
    old_start = today - timedelta(days=37)
    old_end = today - timedelta(days=8)

    u30_old_plan = NutritionPlan(
        id=uuid.uuid4(), user_id=u30.id, version=1,
        start_date=old_start, end_date=old_end,
        daily_kcal_target=u30_target, goal="LOSE_WEIGHT",
        content={**u30_content, "program_config": {"duration_months": 1, "checkin_count": 2}},
        status="COMPLETED", created_at=_vn_dt(old_start, 8, 0),
    )
    u30_old_series = PlanCheckinSeries(
        id=uuid.uuid4(), user_id=u30.id, goal="LOSE_WEIGHT", status="COMPLETED",
        started_at=old_start, duration_months=1, period_days=[15, 15], planned_end_date=old_end,
        closed_at=old_end, completed_at=_vn_dt(old_end, 21, 0), completion_reason="DURATION_REACHED",
        start_weight_kg=78.0, target_weight_kg=75.0, goal_weeks=4, goal_risk_level="GREEN",
        risk_accepted=False, final_weight_kg=75.0, created_at=_vn_dt(old_start, 8, 0),
    )
    db.add_all([u30_old_plan, u30_old_series]); db.flush()

    c1_min, c1_max = plan_checkin.expected_weight_range(78.0, "LOSE_WEIGHT", 15)
    c1_due = old_start + timedelta(days=15)
    c1 = PlanCheckin(
        id=uuid.uuid4(), series_id=u30_old_series.id, user_id=u30.id, plan_id=u30_old_plan.id,
        period_number=1, start_date=old_start, period_end=old_start + timedelta(days=14),
        due_date=c1_due, grace_until=c1_due + timedelta(days=plan_checkin.GRACE_DAYS),
        baseline_weight_kg=78.0, goal_snapshot="LOSE_WEIGHT", target_kcal_snapshot=u30_target,
        activity_target_snapshot=3, expected_weight_min_kg=c1_min, expected_weight_max_kg=c1_max,
        prediction_rule_version=plan_checkin.PREDICTION_RULE_VERSION,
        actual_weight_kg=76.5, actual_activity_level=3, adherence_pct=96,
        energy_level=4, hunger_level=2, sleep_quality=4,
        notes="Đã quen nhịp ăn mới, giảm đều 1.5 kg sau 15 ngày đầu.",
        meal_log_days=15, avg_kcal_intake=float(u30_target - 20), weight_change_kg=-1.5,
        data_quality_result="SUFFICIENT", adherence_result="HIGH", outcome_result="WITHIN_EXPECTED_RANGE",
        safety_flags=[], recommendation="CONTINUE",
        recommendation_reason=plan_checkin.RECOMMENDATION_REASONS["CONTINUE"],
        ai_feedback="Tiến độ kỳ 1 rất ổn định (-1.5 kg), mức tuân thủ 96%. Tiếp tục duy trì thực đơn hiện tại.",
        feedback_status="COMPLETED", status="COMPLETED", decision="CONTINUE",
        submitted_at=_vn_dt(c1_due, 9, 0), completed_at=_vn_dt(c1_due, 9, 0), decision_at=_vn_dt(c1_due, 9, 5),
        created_at=_vn_dt(old_start, 8, 0),
    )
    c2_start = old_start + timedelta(days=15)
    c2_due = old_end + timedelta(days=1)
    c2_min, c2_max = plan_checkin.expected_weight_range(76.5, "LOSE_WEIGHT", 15)
    c2 = PlanCheckin(
        id=uuid.uuid4(), series_id=u30_old_series.id, user_id=u30.id, plan_id=u30_old_plan.id,
        previous_checkin_id=c1.id,
        period_number=2, start_date=c2_start, period_end=old_end,
        due_date=c2_due, grace_until=c2_due + timedelta(days=plan_checkin.GRACE_DAYS),
        baseline_weight_kg=76.5, goal_snapshot="LOSE_WEIGHT", target_kcal_snapshot=u30_target,
        activity_target_snapshot=3, expected_weight_min_kg=c2_min, expected_weight_max_kg=c2_max,
        prediction_rule_version=plan_checkin.PREDICTION_RULE_VERSION,
        actual_weight_kg=75.0, actual_activity_level=3, adherence_pct=98,
        energy_level=5, hunger_level=2, sleep_quality=4,
        notes="Hoàn tất 30 ngày đúng mốc cân nặng mục tiêu 75.0 kg.",
        meal_log_days=15, avg_kcal_intake=float(u30_target - 10), weight_change_kg=-1.5,
        data_quality_result="SUFFICIENT", adherence_result="HIGH", outcome_result="WITHIN_EXPECTED_RANGE",
        safety_flags=[], recommendation="CONTINUE",
        recommendation_reason=plan_checkin.RECOMMENDATION_REASONS["CONTINUE"],
        ai_feedback="Xuất sắc! Bạn đã hoàn thành trọn vẹn lộ trình 30 ngày và giảm tổng cộng 3.0 kg an toàn.",
        feedback_status="COMPLETED", status="COMPLETED", decision="CONTINUE",
        submitted_at=_vn_dt(c2_due, 9, 0), completed_at=_vn_dt(c2_due, 9, 0), decision_at=_vn_dt(c2_due, 9, 5),
        created_at=_vn_dt(c2_start, 8, 0),
    )
    db.add_all([c1, c2]); db.flush()

    for offset in range(30):
        p_date = old_start + timedelta(days=offset)
        tpl_idx = offset % len(u30_days)
        prog_id = uuid.uuid4()
        progress_rows.append(PlanDailyProgress(
            id=prog_id, user_id=u30.id, series_id=u30_old_series.id,
            checkin_id=c1.id if offset < 15 else c2.id, plan_id=u30_old_plan.id,
            progress_date=p_date, template_day_index=tpl_idx,
            checked_items=["meal:0", "meal:1", "meal:2", "exercise"], skipped_items=[],
            status="COMPLETED", completed_at=_vn_dt(p_date, 20, 30),
        ))
        _append_plan_day_logs(
            meal_log_rows, activity_log_rows,
            user_id=u30.id, progress_id=prog_id, p_date=p_date, day_tpl=u30_days[tpl_idx],
            meal_slots=(0, 1, 2), include_exercise=True,
            ex_id=ex_ids[offset % len(ex_ids)] if ex_ids else None,
            kcal_delta=((offset % 5) - 2) * 18.0, steps=6200 + (offset % 6) * 450,
        )

    u30_active_start = today - timedelta(days=7)
    u30_active_plan = NutritionPlan(
        user_id=u30.id, version=2, start_date=u30_active_start, end_date=u30_active_start + timedelta(days=55),
        daily_kcal_target=u30_target, goal="LOSE_WEIGHT",
        content={**u30_content, "program_config": {"duration_months": 2}}, status="ACTIVE",
        created_at=_vn_dt(u30_active_start, 9, 30),
    )
    db.add(u30_active_plan); db.flush()
    u30_risk = goal_risk.assess_goal("LOSE_WEIGHT", 75.0, 70.0, 8, 173.0)["level"]
    u30_active_checkin = plan_checkin.start_new_series(
        db, u30, u30_active_plan, today=u30_active_start, duration_months=2,
        baseline_weight_kg=75.0, target_weight_kg=70.0, goal_weeks=8, goal_risk_level=u30_risk,
    )
    u30_active_series = db.get(PlanCheckinSeries, u30_active_checkin.series_id)
    u30_active_series.period_days = [7, 14, 14, 14, 7]
    u30_active_checkin.period_end = today - timedelta(days=1)
    u30_active_checkin.due_date = today
    u30_active_checkin.grace_until = today + timedelta(days=plan_checkin.GRACE_DAYS)
    lo, hi = plan_checkin.expected_weight_range(75.0, 'LOSE_WEIGHT', 7)
    u30_active_checkin.expected_weight_min_kg = lo
    u30_active_checkin.expected_weight_max_kg = hi
    for offset in range(7):
        p_date = u30_active_start + timedelta(days=offset)
        tpl_idx = offset % len(u30_days)
        prog_id = uuid.uuid4()
        progress_rows.append(PlanDailyProgress(
            id=prog_id, user_id=u30.id, series_id=u30_active_checkin.series_id,
            checkin_id=u30_active_checkin.id, plan_id=u30_active_plan.id,
            progress_date=p_date, template_day_index=tpl_idx,
            checked_items=["meal:0", "meal:1", "meal:2", "exercise"] if offset < 3 else ["meal:0", "meal:1"], skipped_items=[],
            status="COMPLETED" if offset < 3 else "IN_PROGRESS", completed_at=_vn_dt(p_date, 20, 30) if offset < 3 else None,
        ))
        _append_plan_day_logs(
            meal_log_rows, activity_log_rows,
            user_id=u30.id, progress_id=prog_id, p_date=p_date, day_tpl=u30_days[tpl_idx],
            meal_slots=(0, 1, 2), include_exercise=True,
            ex_id=ex_ids[offset % len(ex_ids)] if ex_ids else None,
            kcal_delta=(offset - 1) * 15.0, steps=7000 + offset * 300,
        )

    # 4. bobua@nutrismart.vn: Lộ trình 14 ngày (hôm nay là ngày 7) nhiều tình huống thực tế + 2 hồ sơ y tế
    u_bobua_content = _validated_content(db, u_bobua, u_bobua_target, 62.0, exercises_catalog)
    u_bobua_days = u_bobua_content["days"]
    bobua_start = today - timedelta(days=6)
    u_bobua_plan = NutritionPlan(
        user_id=u_bobua.id, version=1, start_date=bobua_start, end_date=bobua_start + timedelta(days=13),
        daily_kcal_target=u_bobua_target, goal="LOSE_WEIGHT",
        content={**u_bobua_content, "program_config": {"duration_months": 1, "checkin_count": 1}}, status="ACTIVE",
        created_at=_vn_dt(bobua_start, 8, 0),
    )
    db.add(u_bobua_plan); db.flush()
    bobua_risk = goal_risk.assess_goal("LOSE_WEIGHT", 62.2, 58.0, 8, 160.0)["level"]
    u_bobua_checkin = plan_checkin.start_new_series(
        db, u_bobua, u_bobua_plan, today=bobua_start, duration_months=1,
        baseline_weight_kg=62.2, target_weight_kg=58.0, goal_weeks=8, goal_risk_level=bobua_risk,
    )
    u_bobua_series = db.get(PlanCheckinSeries, u_bobua_checkin.series_id)
    if u_bobua_series is not None:
        u_bobua_series.period_days = [14]  # type: ignore[assignment]
        u_bobua_series.planned_end_date = bobua_start + timedelta(days=13)  # type: ignore[assignment]
        u_bobua_plan.end_date = u_bobua_series.planned_end_date  # type: ignore[assignment]
    db.flush()

    bobua_schedule: dict[int, tuple[list[str], list[str], str, tuple[int, ...], bool]] = {
        0: (["meal:0", "meal:1", "meal:2", "exercise"], [], "COMPLETED", (0, 1, 2), True),   # Ngày 1: 100%
        1: (["meal:0", "meal:1", "meal:2", "exercise"], [], "COMPLETED", (0, 1, 2), True),   # Ngày 2: 100%
        # Ngày 3 (offset 2): Bỏ lỡ hoàn toàn -> không tạo PlanDailyProgress/MealLog/ActivityLog
        3: (["meal:1", "meal:2", "exercise"], ["meal:0"], "IN_PROGRESS", (1, 2), True),      # Ngày 4: Bỏ bữa sáng + thiếu calo
        4: (["meal:0", "meal:1"], [], "IN_PROGRESS", (0, 1), False),                         # Ngày 5: Tick thiếu bữa, chưa tập
        5: (["meal:0", "meal:1", "meal:2", "exercise"], [], "COMPLETED", (0, 1, 2), True),   # Ngày 6: 100%
        6: (["meal:0"], [], "IN_PROGRESS", (0,), False),                                     # Ngày 7 (hôm nay): Đang làm dở
    }
    for offset, (checked, skipped, status_val, meal_slots, has_ex) in bobua_schedule.items():
        p_date = bobua_start + timedelta(days=offset)
        tpl_idx = offset % len(u_bobua_days)
        prog_id = uuid.uuid4()
        progress_rows.append(PlanDailyProgress(
            id=prog_id, user_id=u_bobua.id, series_id=u_bobua_checkin.series_id,
            checkin_id=u_bobua_checkin.id, plan_id=u_bobua_plan.id,
            progress_date=p_date, template_day_index=tpl_idx,
            checked_items=checked, skipped_items=skipped,
            status=status_val,
            completed_at=_vn_dt(p_date, 20, 30) if status_val == "COMPLETED" else None,
        ))
        _append_plan_day_logs(
            meal_log_rows, activity_log_rows,
            user_id=u_bobua.id, progress_id=prog_id, p_date=p_date, day_tpl=u_bobua_days[tpl_idx],
            meal_slots=meal_slots, include_exercise=has_ex,
            ex_id=ex_ids[offset % len(ex_ids)] if ex_ids else None,
            steps=5800 + offset * 250,
        )

    u_bobua_snapshot = medical_records.current_plan(db, u_bobua) or {"id": str(u_bobua_plan.id), "version": "demo-v1", "items": []}
    old_pdf = build_sample_pdf_bytes("HO SO Y TE CU - 2025", "Kham tong quat: Cholesterol nhe, chi so on dinh.")
    cur_pdf = build_sample_pdf_bytes("HO SO Y TE MOI - 2026", "Glucose doi 6.4 mmol/L; giam tinh bot nhanh, han che do ngot.")
    u_bobua_review = MedicalReview(
        user_id=u_bobua.id, trigger_type="DOCUMENT_UPLOAD", status="APPROVED",
        submitted_hash=f"demo-{uuid.uuid4().hex[:16]}", reviewed_by=expert_u.id, reviewed_at=now - timedelta(days=1),
        reviewer_note="Đã đối chiếu hồ sơ y tế mới và đưa ra lưu ý điều chỉnh thực đơn.",
    )
    db.add(u_bobua_review); db.flush()
    doc_old = MedicalAttachment(
        id=uuid.uuid4(), user_id=u_bobua.id, review_id=u_bobua_review.id, mime_type="application/pdf", size_bytes=len(old_pdf),
        content=old_pdf, is_active=False, created_at=now - timedelta(days=45),
    )
    doc_cur = MedicalAttachment(
        id=uuid.uuid4(), user_id=u_bobua.id, review_id=u_bobua_review.id, mime_type="application/pdf", size_bytes=len(cur_pdf),
        content=cur_pdf, is_active=True, created_at=now - timedelta(days=2),
    )
    first_meal = (((u_bobua_content.get("days") or [{}])[0]).get("meals") or [{}])[0].get("name", "Bữa sáng ngày 1")
    u_bobua_review.document_assessment = {
        "document_ids": [str(doc_cur.id)],
        "suitability": "NEEDS_ADJUSTMENT",
        "nutrition_notes": "Hạn chế đường đơn, nước ngọt và tinh bột tinh chế vào bữa sáng; tăng rau xanh trước bữa.",
        "exercise_notes": "Duy trì đi bộ nhanh hoặc đạp xe nhẹ 30 phút/ngày sau ăn 60 phút.",
        "conflicts": [
            {"item_id": "meal:0:0", "name": first_meal, "day": 1, "kind": "meal",
             "reason": "Nên ưu tiên phiên bản ít đường / nhiều chất xơ hơn theo hồ sơ đường huyết mới."}
        ],
        "plan_id": u_bobua_snapshot["id"],
        "plan_version": u_bobua_snapshot["version"],
        "published_at": (now - timedelta(days=1)).isoformat(),
        "published_by": str(expert_u.id),
    }

    # 5. choduyet@nutrismart.vn: Hồ sơ y tế & lộ trình đang chờ Expert duyệt
    pend_pdf = build_sample_pdf_bytes("PHIEU KHAM Y TE - CHO DUYET", "Tang huyet ap nhe 138/86 mmHg; han che muoi duoi 5g/ngay.")
    pend_review = MedicalReview(
        user_id=u_pend.id, trigger_type="DOCUMENT_UPLOAD", status="PENDING",
        submitted_hash=f"demo-{uuid.uuid4().hex[:16]}",
        user_submitted={"note": "Hồ sơ khám mới nhất, nhờ chuyên gia xem và duyệt lộ trình giúp tôi."},
    )
    db.add(pend_review); db.flush()
    pend_att = MedicalAttachment(
        user_id=u_pend.id, review_id=pend_review.id, mime_type="application/pdf", size_bytes=len(pend_pdf),
        content=pend_pdf, is_active=True, created_at=now - timedelta(hours=3),
    )
    pend_content = _validated_content(db, u_pend, pend_target, 74.0, exercises_catalog)
    pend_plan = NutritionPlan(
        user_id=u_pend.id, version=1, start_date=today, end_date=today + timedelta(days=29),
        daily_kcal_target=pend_target, goal="LOSE_WEIGHT",
        content={**pend_content, "generated_by": "demo-seed", "program_config": {"duration_months": 1}},
        status="PENDING_EXPERT_REVIEW",
    )

    # 6. taikhoanmoi@nutrismart.vn: Tài khoản mới (đã tạo profile + 2 mốc cân nặng ở trên, không có lộ trình/hồ sơ y tế)
    db.add_all([doc_old, doc_cur, pend_att, pend_plan])
    db.add_all(progress_rows)
    db.flush()  # Bảo đảm FK `plan_daily_progress.id` đã tồn tại trước khi chèn log con
    db.add_all(meal_log_rows)
    db.add_all(activity_log_rows)
    db.commit()

    return {
        "access_token": create_access_token(str(admin_u.id), admin_u.token_version),
        "email": DEMO_EMAIL,
        "message": "Đã tạo đầy đủ 6 tài khoản demo cho các tình huống kiểm thử (mật khẩu chung: demo1234).",
        "accounts": DEMO_ACCOUNTS,
    }
