"""Seed 4 tài khoản demo cho bảng đánh giá một Đợt và bảng tổng kết cả lộ trình (mật khẩu `demo1234`).

Chạy từ thư mục `backend/`:
    PYTHONUTF8=1 python scripts/seed_plan_evaluation_demos.py
    PYTHONUTF8=1 python scripts/seed_plan_evaluation_demos.py --last-day tomorrow

- dot1tot@ / dot1kem@       : Đợt 1 (15 ngày) của lộ trình 2 tháng, tuân thủ tốt / kém.
- lotrinhtot@ / lotrinhkem@ : lộ trình 56 ngày (4 Đợt 14 ngày), đang ở Đợt cuối.

Cả bốn chỉ còn đúng ngày cuối (`--last-day`) chưa tick. Chạy lại để dời mốc sang ngày mới:
script chỉ xóa và dựng lại đúng 4 email trên, trong một transaction. Mặc định chỉ chạy trên
database local; database khác phải thêm `--confirm`.
"""
from __future__ import annotations

import argparse
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import (
    ActivityLevel, ActivityLog, BodyMetricHistory, MealLog, NutritionPlan,
    PlanCheckinSeries, PlanDailyProgress, User,
)
from app.security import hash_password
from app.services import demo_scenarios as ds
from app.services import goal_risk, plan_checkin as pc, plan_generator, plan_progress

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
PASSWORD = "demo1234"
HEIGHT_CM = 172.0
START_KG = 76.0
TARGET_KG = 72.0
ALL_ITEMS = "FULL"

# Lịch tuân thủ kém, lặp theo chu kỳ 14 ngày: (mục đã tick, bữa đánh dấu bỏ).
# Ngày không có trong bảng = không ghi nhận gì. Bữa bỏ không liền nhau nên không bị khóa đỏ.
POOR_PATTERN: dict[int, tuple[tuple[str, ...] | str, tuple[str, ...]]] = {
    0: (ALL_ITEMS, ()),
    1: (("meal:0", "meal:1"), ()),
    3: (("meal:1", "meal:2"), ("meal:0",)),
    4: (("meal:1",), ()),
    7: (ALL_ITEMS, ()),
    8: (("meal:1", "meal:2"), ("meal:0",)),
    9: (("meal:0",), ()),
    11: (("meal:2",), ("meal:0",)),
    13: (("meal:0", "meal:1"), ()),
}
POOR_KCAL_DELTA = (420.0, -380.0, 150.0, -520.0, 610.0, -240.0, 330.0)

GOOD_FEEDBACK = "Bạn ghi nhận đều đặn và cân nặng đi đúng hướng. Hãy duy trì thực đơn và lịch vận động hiện tại."
POOR_FEEDBACK = "Nhiều ngày chưa được ghi nhận và có bữa bị bỏ. Hãy ưu tiên ăn đủ ba bữa chính trước khi nghĩ đến đổi lộ trình."

ACCOUNTS = [
    {"email": "dot1tot@nutrismart.vn", "name": "Demo Đợt 1 Tốt", "program": False, "good": True},
    {"email": "dot1kem@nutrismart.vn", "name": "Demo Đợt 1 Kém", "program": False, "good": False},
    {"email": "lotrinhtot@nutrismart.vn", "name": "Demo Lộ Trình Tốt", "program": True, "good": True},
    {"email": "lotrinhkem@nutrismart.vn", "name": "Demo Lộ Trình Kém", "program": True, "good": False},
]
EMAILS = [a["email"] for a in ACCOUNTS]


def check_target(database_url: str, confirmed: bool) -> str:
    """Trả về `host:port/db` nếu được phép ghi, ngược lại dừng chương trình."""
    url = make_url(database_url)
    # `?host=` trong chuỗi kết nối được driver ưu tiên hơn host chính.
    host = url.query.get("host") or url.host
    target = f"{host}:{url.port}/{url.database}"
    if host not in LOCAL_HOSTS and not confirmed:
        raise SystemExit(f"DATABASE_URL trỏ tới {target}, không phải máy local. Thêm --confirm nếu thật sự muốn ghi.")
    return target


def weight_at(good: bool, offset: int) -> float:
    """Tốt: giảm 0,5 kg/tuần. Kém: gần như đứng yên, lên xuống nhẹ."""
    if good:
        return round(START_KG - offset / 14, 2)
    return round(START_KG - offset * 0.005 + (0.0, 0.2, -0.1, 0.1, -0.2)[offset % 5], 2)


def build_days(user: User, series_id, checkin_id, plan_id, days_tpl: list, start: date,
               offsets: range, good: bool, ex_id: int | None):
    """Tiến độ và nhật ký của các ngày `offsets` (tính từ ngày bắt đầu chương trình)."""
    progress: list[PlanDailyProgress] = []
    meals: list[MealLog] = []
    activities: list[ActivityLog] = []
    for offset in offsets:
        entry = (ALL_ITEMS, ()) if good else POOR_PATTERN.get(offset % 14)
        if entry is None:
            continue
        ticked, skipped = entry
        day = start + timedelta(days=offset)
        idx = offset % len(days_tpl)
        if ticked == ALL_ITEMS:
            checked = ["meal:0", "meal:1", "meal:2"]
            if plan_progress.exercise_required(days_tpl[idx]):
                checked.append("exercise")
        else:
            checked = list(ticked)
        done = ticked == ALL_ITEMS
        progress_id = uuid.uuid4()
        progress.append(PlanDailyProgress(
            id=progress_id, user_id=user.id, series_id=series_id, checkin_id=checkin_id, plan_id=plan_id,
            progress_date=day, template_day_index=idx, checked_items=checked, skipped_items=list(skipped),
            status="COMPLETED" if done else "IN_PROGRESS",
            completed_at=ds._vn_dt(day, 20, 30) if done else None,
        ))
        ds._append_plan_day_logs(
            meals, activities, user_id=user.id, progress_id=progress_id, p_date=day, day_tpl=days_tpl[idx],
            meal_slots=tuple(int(k[-1]) for k in checked if k.startswith("meal:")),
            include_exercise="exercise" in checked, ex_id=ex_id,
            kcal_delta=((offset % 5) - 2) * 18.0 if good else POOR_KCAL_DELTA[offset % 7],
        )
    return progress, meals, activities


def close_period(db: Session, user: User, plan: NutritionPlan, checkin, *, good: bool, actual_kg: float):
    """Chốt một Đợt cũ bằng đúng nghiệp vụ thật rồi mở Đợt kế tiếp."""
    due = checkin.due_date
    payload = SimpleNamespace(
        actual_weight_kg=actual_kg, actual_waist_cm=None, actual_activity_level=3,
        adherence_pct=90 if good else (30, 50, 30)[checkin.period_number - 1],
        energy_level=4 if good else 3, hunger_level=2 if good else 4, sleep_quality=4 if good else 3,
        notes="Ăn đúng thực đơn, tập đều." if good else "Bận việc nên bỏ nhiều ngày và ăn không đúng giờ.",
    )
    done = pc.submit_checkin(db, user, checkin.id, payload, today=due)
    done.ai_feedback = GOOD_FEEDBACK if good else POOR_FEEDBACK
    done.feedback_status = "COMPLETED"
    done.decision = "CONTINUE"
    done.submitted_at = done.completed_at = ds._vn_dt(due, 9, 0)
    done.decision_at = ds._vn_dt(due, 9, 5)
    db.flush()
    return pc.create_next_period(db, user, done, plan, today=due)


def seed_account(db: Session, account: dict, *, last_day: date, multipliers: dict,
                 catalog, password_hash: str, ex_id: int | None) -> None:
    good, program = account["good"], account["program"]
    user, target = ds._create_user_with_profile(
        db, email=account["email"], full_name=account["name"], role="USER", password_hash=password_hash,
        multipliers=multipliers, height_cm=HEIGHT_CM, weight_kg=START_KG, activity_level=3,
        goal="LOSE_WEIGHT", target_weight_kg=TARGET_KG, goal_weeks=8,
    )
    db.flush()

    # Đợt đang mở: 15 ngày (nhóm Đợt 1) hoặc Đợt 4 dài 14 ngày (nhóm lộ trình 56 ngày).
    start = last_day - timedelta(days=55 if program else 14)
    logged = (last_day - start).days  # mọi ngày trước ngày cuối
    db.add_all(
        BodyMetricHistory(user_id=user.id, recorded_at=start + timedelta(days=i),
                          height_cm=HEIGHT_CM, weight_kg=weight_at(good, i))
        for i in range(logged)
    )
    db.flush()

    content = ds._validated_content(db, user, target, START_KG, catalog)
    config = {"duration_months": 2} if program else {"duration_months": 2, "checkin_count": 4}
    plan = NutritionPlan(
        user_id=user.id, version=1, start_date=start, end_date=start + timedelta(days=55 if program else 59),
        daily_kcal_target=target, goal="LOSE_WEIGHT", content={**content, "program_config": config},
        status="ACTIVE", created_at=ds._vn_dt(start, 8, 0),
    )
    db.add(plan)
    db.flush()
    checkin = pc.start_new_series(
        db, user, plan, today=start, duration_months=2, checkin_count=None if program else 4,
        baseline_weight_kg=START_KG, target_weight_kg=TARGET_KG, goal_weeks=8,
        goal_risk_level=goal_risk.assess_goal("LOSE_WEIGHT", START_KG, TARGET_KG, 8, HEIGHT_CM)["level"],
    )
    series_id = checkin.series_id

    first = 0
    for number in range(1, 5 if program else 2):
        end = min(logged, first + (14 if program else 15))
        progress, meals, activities = build_days(
            user, series_id, checkin.id, plan.id, content["days"], start, range(first, end), good, ex_id)
        db.add_all(progress)
        db.flush()  # FK `source_progress_id` của nhật ký
        db.add_all(meals)
        db.add_all(activities)
        db.flush()
        if program and number < 4:
            checkin = close_period(db, user, plan, checkin, good=good, actual_kg=weight_at(good, end))
        first = end

    # Cho gửi đánh giá ngay trong ngày cuối (mặc định phải đợi sang hôm sau).
    checkin.due_date = last_day
    checkin.grace_until = last_day + timedelta(days=pc.GRACE_DAYS)
    db.flush()


def seed(db: Session, last_day: date) -> None:
    """Xóa và dựng lại 4 tài khoản. Chỉ flush; caller quyết định commit/rollback."""
    taken = db.query(User.email, User.role).filter(func.lower(User.email).in_(EMAILS)).all()
    foreign = [email for email, role in taken if str(role) != "USER"]
    if foreign:
        raise SystemExit(f"Không ghi đè: {', '.join(foreign)} đang có vai trò khác USER.")
    ds._cleanup_demo_users(db, EMAILS)
    db.expire_all()

    multipliers = {int(r.id): float(r.calorie_multiplier) for r in db.query(ActivityLevel).all()}
    catalog = plan_generator.load_exercises_catalog(db)
    password_hash = hash_password(PASSWORD)
    for account in ACCOUNTS:
        seed_account(db, account, last_day=last_day, multipliers=multipliers, catalog=catalog,
                     password_hash=password_hash, ex_id=None)


def report(db: Session, last_day: date) -> None:
    for account in ACCOUNTS:
        user = db.query(User).filter(User.email == account["email"]).one()
        series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.user_id == user.id).one()
        summary = pc.program_summary(db, user, series)
        current = summary["checkins"][-1]
        latest = db.query(BodyMetricHistory).filter(BodyMetricHistory.user_id == user.id).order_by(
            BodyMetricHistory.recorded_at.desc()).first()
        print(f"\n{account['email']}  ({account['name']})")
        print(f"  Đợt {current['period_number']}/{summary['total_periods']}: {current['start_date']} → "
              f"{current['period_end']}, gửi đánh giá từ {current['due_date']}, hạn cuối {current['grace_until']}")
        print(f"  Cân nặng: bắt đầu {summary['start_weight_kg']} kg, gần nhất {float(latest.weight_kg)} kg; "
              f"khoảng kỳ vọng của Đợt {current['expected_weight_min_kg']}–{current['expected_weight_max_kg']} kg")
        print(f"  Ngày hoàn thành {summary['completed_days']}, ngày có nhật ký {summary['logged_days']}, "
              f"tỷ lệ mục {summary['completion_rate_pct']}%")
        print(f"  Kcal nạp TB {summary['avg_kcal_intake']}, tiêu hao TB {summary['avg_kcal_burned']}")
    print(f"\nMật khẩu chung: {PASSWORD}. Ngày cuối chưa tick: {last_day}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--confirm", action="store_true", help="cho phép ghi vào database không phải local")
    parser.add_argument("--last-day", choices=("today", "tomorrow"), default="today",
                        help="ngày cuối (chưa tick) của Đợt đang mở")
    args = parser.parse_args()

    print(f"Database: {check_target(settings.DATABASE_URL, args.confirm)}")
    last_day = plan_progress.today_vn() + timedelta(days=args.last_day == "tomorrow")
    with SessionLocal() as db:
        try:
            seed(db, last_day)
            db.commit()
        except BaseException:
            db.rollback()
            raise
        report(db, last_day)


if __name__ == "__main__":
    main()
