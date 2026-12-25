"""Seeder idempotent tạo 3 tài khoản test lộ trình + check-in đến hạn (mật khẩu `demo1234`).

Dùng để kiểm thử nhanh luồng CHECK-IN. Nguyên tắc hiển thị của app: một check-in chỉ
"đang mở / đến hạn hôm nay" khi KỲ của nó KẾT THÚC HÔM QUA (opens = period_end + 1 = hôm nay).

Ba tài khoản (đều lộ trình 30 ngày, mục tiêu giảm cân, check-in đến hạn hôm nay):
- lotrinh7@    : đợt [7,8,8,7], đang ở check-in KỲ 1 (đợt đầu 7 ngày), 6 ngày dữ liệu.
- lotrinhdau@  : đợt [15,15], đang ở check-in KỲ 1 (đợt đầu 15 ngày), 15 ngày dữ liệu.
- lotrinh30@   : đợt [15,13,2], KỲ 1 đã CHỐT, đang ở check-in KỲ 2, 29 ngày dữ liệu
                 (ngày mai là ngày thứ 30 của lộ trình).

Gọi bởi CLI `scripts/seed_test_plans.py`. Tái dùng helper của `demo_scenarios`.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models import (
    ActivityLevel, ActivityLog, MealLog,
    NutritionPlan, PlanCheckin, PlanCheckinSeries, PlanDailyProgress, User,
)
from app.security import hash_password
from app.services import demo_scenarios as ds
from app.services import goal_risk, plan_checkin as pc, plan_generator, plan_progress

PASSWORD = "demo1234"

TEST_ACCOUNTS: list[dict[str, str]] = [
    {"email": "lotrinh7@nutrismart.vn", "full_name": "Test Lộ Trình 7 Ngày",
     "scenario": "LT 30 ngày, đang ở check-in KỲ 1 (đợt đầu 7 ngày) đến hạn hôm nay, 6 ngày dữ liệu."},
    {"email": "lotrinhdau@nutrismart.vn", "full_name": "Test Check-in Đầu 30 Ngày",
     "scenario": "LT 30 ngày, đang ở check-in KỲ 1 (đợt đầu 15 ngày) đến hạn hôm nay, 15 ngày dữ liệu."},
    {"email": "lotrinh30@nutrismart.vn", "full_name": "Test Lộ Trình 30 Ngày",
     "scenario": "LT 30 ngày, KỲ 1 đã chốt, đang ở check-in KỲ 2 đến hạn hôm nay, 29 ngày dữ liệu."},
]
_EMAILS = [a["email"] for a in TEST_ACCOUNTS]


def _fill_days(rows_p, rows_m, rows_a, *, user_id, series_id, checkin_id, plan_id,
               days_tpl, start, count, inprogress_offset=None):
    """PlanDailyProgress + MealLog + ActivityLog cho `count` ngày liên tiếp từ `start`."""
    for offset in range(count):
        p_date = start + timedelta(days=offset)
        tpl_idx = offset % len(days_tpl)
        pid = uuid.uuid4()
        in_prog = (offset == inprogress_offset)
        rows_p.append(PlanDailyProgress(
            id=pid, user_id=user_id, series_id=series_id, checkin_id=checkin_id, plan_id=plan_id,
            progress_date=p_date, template_day_index=tpl_idx,
            checked_items=["meal:0", "meal:1"] if in_prog else ["meal:0", "meal:1", "meal:2", "exercise"],
            skipped_items=[],
            status="IN_PROGRESS" if in_prog else "COMPLETED",
            completed_at=None if in_prog else ds._vn_dt(p_date, 20, 30),
        ))
        ds._append_plan_day_logs(
            rows_m, rows_a, user_id=user_id, progress_id=pid, p_date=p_date, day_tpl=days_tpl[tpl_idx],
            meal_slots=(0, 1) if in_prog else (0, 1, 2), include_exercise=not in_prog, ex_id=None,
            kcal_delta=((offset % 5) - 2) * 15.0, steps=6500 + (offset % 6) * 300,
        )


def _new_plan(db: Session, *, email: str, full_name: str, start_weight: float, height: float,
              metric_days: int, multipliers, exercises_catalog, shared_hash,
              start, period_days: list[int]) -> tuple[User, NutritionPlan, PlanCheckinSeries, PlanCheckin, list, int]:
    """Tạo user + hồ sơ + lộ trình ACTIVE + series/kỳ-1 (đã backdate theo period_days)."""
    user, target = ds._create_user_with_profile(
        db, email=email, full_name=full_name, role="USER", password_hash=shared_hash,
        multipliers=multipliers, gender="MALE", height_cm=height, weight_kg=start_weight,
        activity_level=3, goal="LOSE_WEIGHT", target_weight_kg=70.0, goal_weeks=8,
    )
    db.flush()
    today = plan_progress.today_vn()
    db.add_all(ds._build_body_metrics_rows(user.id, today, height_cm=height,
                                           start_weight_kg=start_weight, days=metric_days, step_kg=-0.1))
    db.flush()
    content = ds._validated_content(db, user, target, start_weight, exercises_catalog)
    end = start + timedelta(days=29)
    plan = NutritionPlan(
        user_id=user.id, version=1, start_date=start, end_date=end, daily_kcal_target=target,
        goal="LOSE_WEIGHT", content={**content, "program_config": {"duration_months": 1}},
        status="ACTIVE", created_at=ds._vn_dt(start, 8, 0),
    )
    db.add(plan); db.flush()
    risk = goal_risk.assess_goal("LOSE_WEIGHT", start_weight, 70.0, 8, height)["level"]
    ck = pc.start_new_series(db, user, plan, today=start, duration_months=1,
                             baseline_weight_kg=start_weight, target_weight_kg=70.0,
                             goal_weeks=8, goal_risk_level=risk)
    series = db.get(PlanCheckinSeries, ck.series_id)
    series.period_days = period_days
    series.planned_end_date = end
    plan.start_date = start; plan.end_date = end
    return user, plan, series, ck, content["days"], target


def _open_due_today(ck: PlanCheckin, *, start, period_days_first: int, today):
    """Biến một PlanCheckin thành kỳ đang MỞ, đến hạn HÔM NAY (period_end = hôm qua)."""
    ck.period_number = 1
    ck.start_date = start
    ck.period_end = today - timedelta(days=1)
    ck.due_date = today
    ck.grace_until = today + timedelta(days=pc.GRACE_DAYS)
    lo, hi = pc.expected_weight_range(float(ck.baseline_weight_kg), "LOSE_WEIGHT", period_days_first)
    ck.expected_weight_min_kg = lo; ck.expected_weight_max_kg = hi
    ck.status = "OPEN"


def seed_test_plan_scenarios(db: Session) -> dict[str, Any]:
    """Tạo/làm mới idempotent 3 tài khoản test check-in. Trả về bản tóm tắt."""
    today = plan_progress.today_vn()
    ds._cleanup_demo_users(db, _EMAILS)
    db.flush()

    multipliers = {int(r.id): float(r.calorie_multiplier) for r in db.query(ActivityLevel).all()}
    exercises_catalog = plan_generator.load_exercises_catalog(db)
    shared_hash = hash_password(PASSWORD)
    prog: list = []; meals: list = []; acts: list = []

    # 1) lotrinh7@ — check-in KỲ 1 (đợt đầu 7 ngày) đến hạn hôm nay, 6 ngày dữ liệu
    startA = today - timedelta(days=7)
    uA, planA, serA, ckA, daysA, _ = _new_plan(
        db, email=_EMAILS[0], full_name=TEST_ACCOUNTS[0]["full_name"], start_weight=75.6, height=173.0,
        metric_days=8, multipliers=multipliers, exercises_catalog=exercises_catalog, shared_hash=shared_hash,
        start=startA, period_days=[7, 8, 8, 7])
    _open_due_today(ckA, start=startA, period_days_first=7, today=today)
    db.flush()
    _fill_days(prog, meals, acts, user_id=uA.id, series_id=serA.id, checkin_id=ckA.id, plan_id=planA.id,
               days_tpl=daysA, start=startA, count=6)

    # 2) lotrinhdau@ — check-in KỲ 1 (đợt đầu 15 ngày) đến hạn hôm nay, 15 ngày dữ liệu
    startB = today - timedelta(days=15)
    uB, planB, serB, ckB, daysB, _ = _new_plan(
        db, email=_EMAILS[1], full_name=TEST_ACCOUNTS[1]["full_name"], start_weight=76.0, height=173.0,
        metric_days=16, multipliers=multipliers, exercises_catalog=exercises_catalog, shared_hash=shared_hash,
        start=startB, period_days=[15, 15])
    _open_due_today(ckB, start=startB, period_days_first=15, today=today)
    db.flush()
    _fill_days(prog, meals, acts, user_id=uB.id, series_id=serB.id, checkin_id=ckB.id, plan_id=planB.id,
               days_tpl=daysB, start=startB, count=15)

    # 3) lotrinh30@ — KỲ 1 đã CHỐT + check-in KỲ 2 đến hạn hôm nay, 29 ngày dữ liệu (ngày mai = ngày 30)
    startC = today - timedelta(days=28)
    uC, planC, serC, ck1, daysC, tgtC = _new_plan(
        db, email=_EMAILS[2], full_name=TEST_ACCOUNTS[2]["full_name"], start_weight=76.0, height=173.0,
        metric_days=30, multipliers=multipliers, exercises_catalog=exercises_catalog, shared_hash=shared_hash,
        start=startC, period_days=[15, 13, 2])
    # Kỳ 1 (ngày 1..15) đã chốt
    p1_due = startC + timedelta(days=15)
    c1_lo, c1_hi = pc.expected_weight_range(76.0, "LOSE_WEIGHT", 15)
    ck1.period_number = 1; ck1.start_date = startC
    ck1.period_end = startC + timedelta(days=14); ck1.due_date = p1_due
    ck1.grace_until = p1_due + timedelta(days=pc.GRACE_DAYS)
    ck1.baseline_weight_kg = 76.0
    ck1.expected_weight_min_kg = c1_lo; ck1.expected_weight_max_kg = c1_hi
    ck1.actual_weight_kg = 74.5; ck1.actual_activity_level = 3; ck1.adherence_pct = 95
    ck1.energy_level = 4; ck1.hunger_level = 2; ck1.sleep_quality = 4
    ck1.notes = "Hoàn tất kỳ 1 (15 ngày), giảm 1.5 kg đều đặn."
    ck1.meal_log_days = 15; ck1.avg_kcal_intake = float(tgtC - 15); ck1.weight_change_kg = -1.5
    ck1.data_quality_result = "SUFFICIENT"; ck1.adherence_result = "HIGH"
    ck1.outcome_result = "WITHIN_EXPECTED_RANGE"; ck1.safety_flags = []
    ck1.recommendation = "CONTINUE"; ck1.recommendation_reason = pc.RECOMMENDATION_REASONS["CONTINUE"]
    ck1.ai_feedback = "Tiến độ kỳ 1 ổn định (-1.5 kg), tuân thủ 95%. Tiếp tục duy trì thực đơn."
    ck1.feedback_status = "COMPLETED"; ck1.status = "COMPLETED"; ck1.decision = "CONTINUE"
    ck1.submitted_at = ds._vn_dt(p1_due, 9, 0); ck1.completed_at = ds._vn_dt(p1_due, 9, 0)
    ck1.decision_at = ds._vn_dt(p1_due, 9, 5)
    # Kỳ 2 (ngày 16..28, 13 ngày) — ĐANG MỞ, đến hạn hôm nay
    c2_start = startC + timedelta(days=15)
    c2_lo, c2_hi = pc.expected_weight_range(74.5, "LOSE_WEIGHT", 13)
    ck2 = PlanCheckin(
        id=uuid.uuid4(), series_id=serC.id, user_id=uC.id, plan_id=planC.id, previous_checkin_id=ck1.id,
        period_number=2, start_date=c2_start, period_end=today - timedelta(days=1), due_date=today,
        grace_until=today + timedelta(days=pc.GRACE_DAYS), baseline_weight_kg=74.5,
        goal_snapshot="LOSE_WEIGHT", target_kcal_snapshot=tgtC, activity_target_snapshot=3,
        expected_weight_min_kg=c2_lo, expected_weight_max_kg=c2_hi,
        prediction_rule_version=pc.PREDICTION_RULE_VERSION, status="OPEN",
        created_at=ds._vn_dt(c2_start, 8, 0),
    )
    db.add(ck2); db.flush()
    _fill_days(prog, meals, acts, user_id=uC.id, series_id=serC.id, checkin_id=ck1.id, plan_id=planC.id,
               days_tpl=daysC, start=startC, count=15)
    _fill_days(prog, meals, acts, user_id=uC.id, series_id=serC.id, checkin_id=ck2.id, plan_id=planC.id,
               days_tpl=daysC, start=c2_start, count=14, inprogress_offset=13)

    db.add_all(prog); db.flush()
    db.add_all(meals); db.add_all(acts)
    db.commit()

    return {
        "message": "Đã tạo 3 tài khoản test lộ trình & check-in đến hạn hôm nay (mật khẩu chung: demo1234).",
        "today": today.isoformat(),
        "accounts": [{**a, "password": PASSWORD} for a in TEST_ACCOUNTS],
        "counts": {"progress": len(prog), "meal_logs": len(meals), "activity_logs": len(acts)},
    }
