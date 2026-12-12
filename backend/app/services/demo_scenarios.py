"""Seeder idempotent tạo bộ tài khoản demo đa tình huống (dùng chung mật khẩu `demo1234`).

Được gọi bởi `POST /api/v1/demo/seed` và CLI `scripts/seed_demo_scenarios.py`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import random
from typing import Any
import uuid

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import (
    MedicalAttachment,
    MedicalReview,
    NutritionPlan,
    PlanDailyProgress,
    StaffProfile,
    User,
    UserAllergen,
    UserConsent,
    UserMedicalCondition,
    UserProfile,
)
from app.security import create_access_token, hash_password
from app.services import guardrails, medical_records, plan_checkin, plan_generator
from app.services.activity_levels import get_activity_level
from app.services.calorie import resolve_calorie_target

DEMO_EMAIL = "demo@nutrismart.vn"
DEMO_PASSWORD = "demo1234"
DEMO_NAME = "Người dùng Demo"

DEMO_ACCOUNTS: list[dict[str, str]] = [
    {
        "email": "demo@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "ADMIN",
        "full_name": DEMO_NAME,
        "scenario": "Admin + dữ liệu mẫu 7 ngày & kỳ check-in 14 ngày đến hạn",
    },
    {
        "email": "expert1@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "EXPERT",
        "full_name": "BS. Lê Minh Quang",
        "scenario": "Chuyên gia dinh dưỡng (duyệt hồ sơ y tế & lộ trình AI)",
    },
    {
        "email": "user1@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Nguyễn Văn An",
        "scenario": "Có lộ trình đã hoàn thành + lộ trình đang chạy dở 3 ngày đã tick",
    },
    {
        "email": "user2@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Trần Thị Bích",
        "scenario": "Có nhiều hồ sơ y tế (Đang áp dụng & Ngừng áp dụng) + lộ trình đang chạy",
    },
    {
        "email": "pending@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Phạm Minh Khôi",
        "scenario": "Có hồ sơ y tế chờ duyệt & Lộ trình đang chờ duyệt",
    },
    {
        "email": "newuser@nutrismart.vn",
        "password": DEMO_PASSWORD,
        "role": "USER",
        "full_name": "Lê Thảo Vy",
        "scenario": "Tài khoản mới chưa có lộ trình & chưa có hồ sơ y tế (ẩn tab Lịch sử)",
    },
]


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
    old_users = db.query(User).filter(User.email.in_(emails)).all()  # type: ignore
    for old in old_users:
        uid = str(old.id)
        db.execute(text("DELETE FROM audit_logs WHERE actor_id = :uid"), {"uid": uid})
        db.execute(text("UPDATE documents SET uploaded_by = NULL WHERE uploaded_by = :uid"), {"uid": uid})
        db.execute(text("UPDATE documents SET approved_by = NULL WHERE approved_by = :uid"), {"uid": uid})
        db.delete(old)
    db.flush()


def _create_user_with_profile(
    db: Session,
    *,
    email: str,
    full_name: str,
    role: str,
    gender: str = "MALE",
    birth_date: date = date(1998, 5, 15),
    height_cm: float = 170.0,
    weight_kg: float = 68.0,
    activity_level: int = 3,
    goal: str = "LOSE_WEIGHT",
) -> tuple[User, int]:
    """Tạo tài khoản kèm hồ sơ `user_profile` và mốc cân nặng ban đầu."""
    user = User(
        email=email,
        password_hash=hash_password(DEMO_PASSWORD),
        full_name=full_name if role == "ADMIN" else None,
        role=role,
    )
    db.add(user)
    db.flush()

    target = resolve_calorie_target(
        gender=gender,
        birth_date=birth_date,
        height_cm=height_cm,
        weight_kg=weight_kg,
        activity_multiplier=float(get_activity_level(db, activity_level).calorie_multiplier),
        goal=goal,
    )
    user.profile = UserProfile(
        user_id=user.id,
        full_name=full_name,
        gender=gender,
        birth_date=birth_date,
        activity_level=activity_level,
        goal=goal,
        daily_calorie_target=target,
    )
    db.flush()
    return user, target


def _seed_body_metrics_series(db: Session, user: User, height_cm: float, weight_kg: float, days: int = 7) -> None:
    for d in range(days - 1, -1, -1):
        db.execute(
            text("""
                INSERT INTO body_metrics_history (user_id, recorded_at, height_cm, weight_kg)
                VALUES (:uid, :d, :h, :w)
                ON CONFLICT (user_id, recorded_at) DO UPDATE
                SET height_cm = EXCLUDED.height_cm, weight_kg = EXCLUDED.weight_kg
            """),
            {
                "uid": str(user.id),
                "d": date.today() - timedelta(days=d),
                "h": height_cm,
                "w": round(float(weight_kg) + d * 0.1, 2),
            },
        )


def _seed_logs_series(db: Session, user: User, target: int, mon_an: list[Any], ex_ids: list[Any], days: int = 7) -> None:
    for d in range(days - 1, -1, -1):
        day = date.today() - timedelta(days=d)
        if mon_an:
            for meal, ratio in [("BREAKFAST", 0.3), ("LUNCH", 0.4), ("DINNER", 0.3)]:
                fid, kcal_mon = random.choice(mon_an)
                phan = max(0.5, round((target * ratio) / float(kcal_mon) * 2) / 2)
                kcal = round(float(kcal_mon) * phan, 1)
                db.execute(
                    text("""
                        INSERT INTO meal_logs
                            (user_id, food_id, meal_type, quantity, calories_kcal, logged_at, log_date)
                        VALUES (:uid, :fid, :mt, :qty, :kcal, :ts, :d)
                    """),
                    {"uid": str(user.id), "fid": str(fid), "mt": meal, "qty": phan, "kcal": kcal, "ts": f"{day} 12:00:00", "d": day},
                )
        if ex_ids:
            dur = random.randint(20, 50)
            db.execute(
                text("""
                    INSERT INTO activity_logs
                        (user_id, exercise_id, steps, duration_min, calories_burned, started_at, ended_at, logged_at)
                    VALUES (:uid, :eid, :steps, :dur, :burn, :s_at, :e_at, :l_at)
                """),
                {
                    "uid": str(user.id), "eid": random.choice(ex_ids),
                    "steps": random.randint(4000, 9000), "dur": dur,
                    "burn": random.randint(180, 400),
                    "s_at": f"{day} 07:00:00", "e_at": f"{day} 07:{dur:02d}:00", "l_at": f"{day} 08:00:00",
                },
            )


def _validated_content(db: Session, user: User, target: int, weight_kg: float, exercises_catalog: Any) -> dict[str, Any]:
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
    _cleanup_demo_users(db, [a["email"] for a in DEMO_ACCOUNTS])

    mon_an = db.execute(text("SELECT id, calories_kcal FROM foods WHERE calories_kcal > 0 ORDER BY name LIMIT 12")).all()
    ex_ids = [r[0] for r in db.execute(text("SELECT id FROM exercises LIMIT 3")).all()]
    exercises_catalog = plan_generator.load_exercises_catalog(db)
    today = date.today()
    now = datetime.now(timezone.utc)

    # 1. demo@nutrismart.vn (ADMIN)
    admin_u, admin_target = _create_user_with_profile(
        db, email=DEMO_EMAIL, full_name=DEMO_NAME, role="ADMIN",
        gender="MALE", birth_date=date(2000, 1, 1), height_cm=170.0, weight_kg=68.0, activity_level=3, goal="LOSE_WEIGHT",
    )
    db.add(StaffProfile(
        user_id=admin_u.id, staff_code=f"STF-ADM{uuid.uuid4().hex[:4].upper()}",
        full_name=DEMO_NAME, employment_status="ACTIVE",
    ))
    if db.execute(text("SELECT 1 FROM medical_conditions WHERE id = 1")).first():
        db.add(UserMedicalCondition(user_id=admin_u.id, condition_id=1))
    if db.execute(text("SELECT 1 FROM allergens WHERE id = 1")).first():
        db.add(UserAllergen(user_id=admin_u.id, allergen_id=1))
    _seed_body_metrics_series(db, admin_u, 170.0, 68.0)
    _seed_logs_series(db, admin_u, admin_target, mon_an, ex_ids)
    db.flush()
    admin_content = _validated_content(db, admin_u, admin_target, 68.0, exercises_catalog)
    admin_plan = NutritionPlan(
        user_id=admin_u.id, version=1, start_date=today - timedelta(days=14), end_date=today - timedelta(days=1),
        daily_kcal_target=admin_target, goal="LOSE_WEIGHT", content=admin_content, status="ACTIVE",
    )
    db.add(admin_plan); db.flush()
    plan_checkin.start_new_series(db, admin_u, admin_plan, today=today - timedelta(days=14))

    # 2. expert1@nutrismart.vn (EXPERT)
    expert_u, _ = _create_user_with_profile(
        db, email="expert1@nutrismart.vn", full_name="BS. Lê Minh Quang", role="EXPERT",
        gender="MALE", birth_date=date(1988, 3, 12), height_cm=172.0, weight_kg=67.0, activity_level=3, goal="MAINTAIN",
    )
    db.add(StaffProfile(
        user_id=expert_u.id, staff_code="STF-EXP001", full_name="BS. Lê Minh Quang",
        specialization="Dinh dưỡng lâm sàng", qualification="Thạc sĩ Y học", employment_status="ACTIVE",
    ))

    # 3. user1@nutrismart.vn: Có lộ trình đã hoàn thành + đang chạy dở 3 ngày đã tick
    u1, u1_target = _create_user_with_profile(
        db, email="user1@nutrismart.vn", full_name="Nguyễn Văn An", role="USER",
        gender="MALE", birth_date=date(1996, 8, 20), height_cm=173.0, weight_kg=76.0, activity_level=3, goal="LOSE_WEIGHT",
    )
    _seed_body_metrics_series(db, u1, 173.0, 76.0)
    _seed_logs_series(db, u1, u1_target, mon_an, ex_ids, days=4)
    db.flush()
    u1_content = _validated_content(db, u1, u1_target, 76.0, exercises_catalog)
    u1_old_plan = NutritionPlan(
        user_id=u1.id, version=1, start_date=today - timedelta(days=35), end_date=today - timedelta(days=6),
        daily_kcal_target=u1_target, goal="LOSE_WEIGHT",
        content={**u1_content, "program_config": {"duration_months": 1}}, status="COMPLETED",
    )
    db.add(u1_old_plan); db.flush()
    u1_active_plan = NutritionPlan(
        user_id=u1.id, version=2, start_date=today - timedelta(days=3), end_date=today + timedelta(days=56),
        daily_kcal_target=u1_target, goal="LOSE_WEIGHT",
        content={**u1_content, "program_config": {"duration_months": 2}}, status="ACTIVE",
    )
    db.add(u1_active_plan); db.flush()
    u1_checkin = plan_checkin.start_new_series(
        db, u1, u1_active_plan, today=today - timedelta(days=3), duration_months=2, baseline_weight_kg=76.0,
    )
    for offset in range(3):
        p_date = today - timedelta(days=3 - offset)
        db.add(PlanDailyProgress(
            user_id=u1.id, series_id=u1_checkin.series_id, checkin_id=u1_checkin.id, plan_id=u1_active_plan.id,
            progress_date=p_date, template_day_index=(offset % 7) + 1,
            checked_items=["meal:0", "meal:1", "meal:2", "exercise"], skipped_items=[],
            status="COMPLETED", completed_at=now - timedelta(days=3 - offset),
        ))

    # 4. user2@nutrismart.vn: Nhiều hồ sơ y tế (Đang áp dụng + Ngừng áp dụng) + Đang chạy lộ trình
    u2, u2_target = _create_user_with_profile(
        db, email="user2@nutrismart.vn", full_name="Trần Thị Bích", role="USER",
        gender="FEMALE", birth_date=date(1994, 4, 10), height_cm=160.0, weight_kg=62.0, activity_level=2, goal="LOSE_WEIGHT",
    )
    _seed_body_metrics_series(db, u2, 160.0, 62.0)
    db.add(UserConsent(user_id=u2.id, consent_type="MEDICAL_REVIEW", granted=True, version="v1", source="DEMO"))
    db.flush()
    u2_content = _validated_content(db, u2, u2_target, 62.0, exercises_catalog)
    u2_plan = NutritionPlan(
        user_id=u2.id, version=1, start_date=today - timedelta(days=5), end_date=today + timedelta(days=24),
        daily_kcal_target=u2_target, goal="LOSE_WEIGHT",
        content={**u2_content, "program_config": {"duration_months": 1}}, status="ACTIVE",
    )
    db.add(u2_plan); db.flush()
    plan_checkin.start_new_series(db, u2, u2_plan, today=today - timedelta(days=5), duration_months=1, baseline_weight_kg=62.0)
    u2_plan_snapshot = medical_records.current_plan(db, u2) or {"id": str(u2_plan.id), "version": "demo-v1", "items": []}

    old_pdf = build_sample_pdf_bytes("HO SO Y TE CU - 2025", "Kham tong quat: Cholesterol nhe, chi so on dinh.")
    cur_pdf = build_sample_pdf_bytes("HO SO Y TE MOI - 2026", "Glucose doi 6.4 mmol/L; giam tinh bot nhanh, han che do ngot.")
    u2_review = MedicalReview(
        user_id=u2.id, trigger_type="DOCUMENT_UPLOAD", status="APPROVED",
        submitted_hash=f"demo-{uuid.uuid4().hex[:16]}", reviewed_by=expert_u.id, reviewed_at=now - timedelta(days=1),
        reviewer_note="Đã đối chiếu hồ sơ y tế mới và đưa ra lưu ý điều chỉnh thực đơn.",
    )
    db.add(u2_review); db.flush()
    doc_old = MedicalAttachment(
        user_id=u2.id, review_id=u2_review.id, mime_type="application/pdf", size_bytes=len(old_pdf),
        content=old_pdf, is_active=False, created_at=now - timedelta(days=45),
    )
    doc_cur = MedicalAttachment(
        user_id=u2.id, review_id=u2_review.id, mime_type="application/pdf", size_bytes=len(cur_pdf),
        content=cur_pdf, is_active=True, created_at=now - timedelta(days=2),
    )
    db.add_all([doc_old, doc_cur]); db.flush()
    first_meal = (((u2_content.get("days") or [{}])[0]).get("meals") or [{}])[0].get("name", "Bữa sáng ngày 1")
    u2_review.document_assessment = {
        "document_ids": [str(doc_cur.id)],
        "suitability": "NEEDS_ADJUSTMENT",
        "nutrition_notes": "Hạn chế đường đơn, nước ngọt và tinh bột tinh chế vào bữa sáng; tăng rau xanh trước bữa.",
        "exercise_notes": "Duy trì đi bộ nhanh hoặc đạp xe nhẹ 30 phút/ngày sau ăn 60 phút.",
        "conflicts": [
            {"item_id": "meal:0:0", "name": first_meal, "day": 1, "kind": "meal",
             "reason": "Nên ưu tiên phiên bản ít đường / nhiều chất xơ hơn theo hồ sơ đường huyết mới."}
        ],
        "plan_id": u2_plan_snapshot["id"],
        "plan_version": u2_plan_snapshot["version"],
        "published_at": (now - timedelta(days=1)).isoformat(),
        "published_by": str(expert_u.id),
    }

    # 5. pending@nutrismart.vn: Lộ trình đang chờ duyệt & hồ sơ y tế chờ duyệt
    u_pend, pend_target = _create_user_with_profile(
        db, email="pending@nutrismart.vn", full_name="Phạm Minh Khôi", role="USER",
        gender="MALE", birth_date=date(1990, 11, 5), height_cm=168.0, weight_kg=74.0, activity_level=2, goal="LOSE_WEIGHT",
    )
    _seed_body_metrics_series(db, u_pend, 168.0, 74.0)
    db.add(UserConsent(user_id=u_pend.id, consent_type="MEDICAL_REVIEW", granted=True, version="v1", source="DEMO"))
    db.flush()
    pend_pdf = build_sample_pdf_bytes("PHIEU KHAM Y TE - CHO DUYET", "Tang huyet ap nhe 138/86 mmHg; han che muoi duoi 5g/ngay.")
    pend_review = MedicalReview(
        user_id=u_pend.id, trigger_type="DOCUMENT_UPLOAD", status="PENDING",
        submitted_hash=f"demo-{uuid.uuid4().hex[:16]}",
        user_submitted={"note": "Hồ sơ khám mới nhất, nhờ chuyên gia xem và duyệt lộ trình giúp tôi."},
    )
    db.add(pend_review); db.flush()
    db.add(MedicalAttachment(
        user_id=u_pend.id, review_id=pend_review.id, mime_type="application/pdf", size_bytes=len(pend_pdf),
        content=pend_pdf, is_active=True, created_at=now - timedelta(hours=3),
    ))
    pend_content = _validated_content(db, u_pend, pend_target, 74.0, exercises_catalog)
    db.add(NutritionPlan(
        user_id=u_pend.id, version=1, start_date=today, end_date=today + timedelta(days=29),
        daily_kcal_target=pend_target, goal="LOSE_WEIGHT",
        content={**pend_content, "generated_by": "demo-seed", "program_config": {"duration_months": 1}},
        status="PENDING_EXPERT_REVIEW",
    ))

    # 6. newuser@nutrismart.vn: Tài khoản mới chưa có lộ trình & hồ sơ y tế (ẩn tab Lịch sử)
    u_new, _ = _create_user_with_profile(
        db, email="newuser@nutrismart.vn", full_name="Lê Thảo Vy", role="USER",
        gender="FEMALE", birth_date=date(2001, 2, 14), height_cm=162.0, weight_kg=54.0, activity_level=3, goal="MAINTAIN",
    )
    _seed_body_metrics_series(db, u_new, 162.0, 54.0, days=2)

    db.commit()

    return {
        "access_token": create_access_token(str(admin_u.id), admin_u.token_version),
        "email": DEMO_EMAIL,
        "message": "Đã tạo đầy đủ 6 tài khoản demo cho các tình huống kiểm thử (mật khẩu chung: demo1234).",
        "accounts": DEMO_ACCOUNTS,
    }
