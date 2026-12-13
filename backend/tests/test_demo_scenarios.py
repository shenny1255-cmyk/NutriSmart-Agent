"""Kiểm thử seeder tài khoản demo đa tình huống (Nhóm 4 góp ý 12/12)."""
from datetime import timedelta
import os
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import engine, SessionLocal
from app.main import app
from app.models import (
    ActivityLog,
    BodyMetricHistory,
    MealLog,
    MedicalAttachment,
    MedicalReview,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    PlanDailyProgress,
    User,
    UserProfile,
)
from app.security import hash_password
from app.services import plan_progress
from app.services.demo_scenarios import (
    DEMO_ACCOUNTS,
    DEMO_PASSWORD,
    LEGACY_DEMO_EMAILS,
    build_sample_pdf_bytes,
)

client = TestClient(app)


def _db_up() -> bool:
    if os.getenv("MEDICAL_TEST_ISOLATED") == "1":
        return True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def test_demo_accounts_catalog_covers_all_scenarios_with_shared_password():
    emails = {a["email"] for a in DEMO_ACCOUNTS}
    assert emails == {
        "demo@nutrismart.vn",
        "bacsi@nutrismart.vn",
        "30ngay@nutrismart.vn",
        "bobua@nutrismart.vn",
        "choduyet@nutrismart.vn",
        "taikhoanmoi@nutrismart.vn",
    }
    assert set(LEGACY_DEMO_EMAILS) == {
        "expert1@nutrismart.vn",
        "user1@nutrismart.vn",
        "user2@nutrismart.vn",
        "pending@nutrismart.vn",
        "newuser@nutrismart.vn",
    }
    assert all(a["password"] == DEMO_PASSWORD == "demo1234" for a in DEMO_ACCOUNTS)


def test_sample_pdf_bytes_has_valid_header_and_eof():
    raw = build_sample_pdf_bytes("TEST TITLE", "Glucose 6.4 mmol/L")
    assert raw.startswith(b"%PDF-1.4")
    assert b"%%EOF" in raw


@pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL cục bộ để kiểm thử /api/v1/demo/seed")
def test_demo_seed_creates_all_scenarios_idempotently():
    # Đảm bảo email cũ (nếu từng tồn tại) sẽ bị dọn sạch khi chạy seed
    with SessionLocal() as db:
        if not db.query(User).filter(User.email == "user1@nutrismart.vn").first():
            legacy_u = User(
                id=uuid.uuid4(),
                email="user1@nutrismart.vn",
                password_hash=hash_password(DEMO_PASSWORD),
                role="USER",
            )
            legacy_u.profile = UserProfile(user_id=legacy_u.id, full_name="Legacy User", goal="MAINTAIN")
            db.add(legacy_u)
            db.commit()

    r1 = client.post("/api/v1/demo/seed")
    assert r1.status_code == 200, r1.text
    body1 = r1.json()
    assert body1["email"] == "demo@nutrismart.vn"
    assert len(body1["accounts"]) == 6

    # Chạy lần 2 phải hoàn toàn idempotent, không lỗi FK và hoàn thành nhanh
    t0 = time.perf_counter()
    r2 = client.post("/api/v1/demo/seed")
    elapsed = time.perf_counter() - t0
    assert r2.status_code == 200, r2.text
    assert elapsed < 5.0

    today = plan_progress.today_vn()

    with SessionLocal() as db:
        # Không còn tài khoản demo cũ nào sót lại
        leftover_legacy = db.query(User).filter(User.email.in_(LEGACY_DEMO_EMAILS)).all()
        assert leftover_legacy == []

        demo_u = db.query(User).filter(User.email == "demo@nutrismart.vn").first()
        bacsi_u = db.query(User).filter(User.email == "bacsi@nutrismart.vn").first()
        u30 = db.query(User).filter(User.email == "30ngay@nutrismart.vn").first()
        u_bobua = db.query(User).filter(User.email == "bobua@nutrismart.vn").first()
        u_pend = db.query(User).filter(User.email == "choduyet@nutrismart.vn").first()
        u_new = db.query(User).filter(User.email == "taikhoanmoi@nutrismart.vn").first()
        assert demo_u and bacsi_u and u30 and u_bobua and u_pend and u_new

        # 3. Kiểm tra 30ngay@nutrismart.vn: lộ trình 30 ngày hoàn thành + 3 ngày đang chạy
        u30_plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == u30.id).all()
        assert {p.status for p in u30_plans} == {"COMPLETED", "ACTIVE"}

        u30_comp_series = db.query(PlanCheckinSeries).filter(
            PlanCheckinSeries.user_id == u30.id, PlanCheckinSeries.status == "COMPLETED"
        ).one()
        assert u30_comp_series.started_at == today - timedelta(days=37)
        assert u30_comp_series.planned_end_date == today - timedelta(days=8)
        assert u30_comp_series.period_days == [15, 15]

        u30_comp_checkins = db.query(PlanCheckin).filter(
            PlanCheckin.series_id == u30_comp_series.id
        ).order_by(PlanCheckin.period_number).all()
        assert len(u30_comp_checkins) == 2
        assert all(c.status == "COMPLETED" and c.decision == "CONTINUE" for c in u30_comp_checkins)

        u30_comp_prog = db.query(PlanDailyProgress).filter(
            PlanDailyProgress.series_id == u30_comp_series.id,
            PlanDailyProgress.status == "COMPLETED",
        ).all()
        assert len(u30_comp_prog) == 30

        u30_act_series = db.query(PlanCheckinSeries).filter(
            PlanCheckinSeries.user_id == u30.id, PlanCheckinSeries.status == "ACTIVE"
        ).one()
        assert u30_act_series.started_at == today - timedelta(days=7)
        assert u30_act_series.target_weight_kg is not None
        assert u30_act_series.goal_weeks is not None

        u30_act_prog = db.query(PlanDailyProgress).filter(
            PlanDailyProgress.series_id == u30_act_series.id,
            PlanDailyProgress.status == "COMPLETED",
        ).order_by(PlanDailyProgress.progress_date).all()
        assert [p.progress_date for p in u30_act_prog] == [
            today - timedelta(days=7),
            today - timedelta(days=6),
            today - timedelta(days=5),
        ]

        u30_meal_dates = {
            row[0]
            for row in db.query(MealLog.log_date).filter(MealLog.user_id == u30.id).distinct().all()
        }
        assert len(u30_meal_dates) >= 37
        assert db.query(ActivityLog).filter(ActivityLog.user_id == u30.id).count() >= 37
        u30_weights = db.query(BodyMetricHistory).filter(
            BodyMetricHistory.user_id == u30.id
        ).order_by(BodyMetricHistory.recorded_at).all()
        assert len(u30_weights) >= 38
        assert float(u30_weights[0].weight_kg or 0) == pytest.approx(78.0)
        assert float(u30_weights[-1].weight_kg or 0) == pytest.approx(74.3)
        due = db.query(PlanCheckin).filter(PlanCheckin.series_id == u30_act_series.id, PlanCheckin.status == 'OPEN').one()
        assert due.due_date == today
        due_id = due.id
        assert u30_act_series.period_days == [7,14,14,14,7]
        assert {today-timedelta(days=i) for i in range(1,8)}.issubset(u30_meal_dates)

        # 4. Kiểm tra bobua@nutrismart.vn: lộ trình 14 ngày không hoàn hảo (ngày 7 là hôm nay)
        bobua_plan = db.query(NutritionPlan).filter(NutritionPlan.user_id == u_bobua.id).one()
        bobua_series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.user_id == u_bobua.id).one()
        assert bobua_series.started_at == today - timedelta(days=6)
        assert bobua_series.planned_end_date == today + timedelta(days=7)
        assert bobua_series.period_days == [14]

        bobua_prog = {
            row.progress_date: row
            for row in db.query(PlanDailyProgress).filter(PlanDailyProgress.user_id == u_bobua.id).all()
        }
        day3 = today - timedelta(days=4)  # Ngày 3: bỏ lỡ hoàn toàn
        day4 = today - timedelta(days=3)  # Ngày 4: bỏ bữa sáng + thiếu calo
        day5 = today - timedelta(days=2)  # Ngày 5: tick thiếu bữa

        assert bobua_prog[today - timedelta(days=6)].status == "COMPLETED"
        assert bobua_prog[today - timedelta(days=5)].status == "COMPLETED"
        assert bobua_prog[today - timedelta(days=1)].status == "COMPLETED"
        assert day3 not in bobua_prog
        assert db.query(MealLog).filter(MealLog.user_id == u_bobua.id, MealLog.log_date == day3).count() == 0
        bobua_act_dates = {
            row[0]
            for row in db.execute(
                text("""
                    SELECT DATE(COALESCE(started_at, logged_at) AT TIME ZONE 'Asia/Bangkok')
                    FROM activity_logs
                    WHERE user_id = :uid
                """),
                {"uid": str(u_bobua.id)},
            ).all()
        }
        assert bobua_act_dates == {
            today - timedelta(days=6),
            today - timedelta(days=5),
            day4,
            today - timedelta(days=1),
        }

        assert bobua_prog[day4].skipped_items == ["meal:0"]
        assert bobua_prog[day4].status == "IN_PROGRESS"
        day4_kcal = sum(
            float(m.calories_kcal or 0)
            for m in db.query(MealLog).filter(MealLog.user_id == u_bobua.id, MealLog.log_date == day4).all()
        )
        assert 0 < day4_kcal < float(bobua_plan.daily_kcal_target) * 0.9

        assert bobua_prog[day5].skipped_items == []
        assert bobua_prog[day5].status == "IN_PROGRESS"
        assert len(bobua_prog[day5].checked_items or []) in (1, 2)
        assert bobua_prog[today].status == "IN_PROGRESS"

        bobua_docs = db.query(MedicalAttachment).filter(MedicalAttachment.user_id == u_bobua.id).all()
        assert {d.is_active for d in bobua_docs} == {True, False}
        active_doc = next(d for d in bobua_docs if d.is_active)
        bobua_rev = db.query(MedicalReview).filter(MedicalReview.user_id == u_bobua.id).first()
        assert bobua_rev and bobua_rev.reviewed_by == bacsi_u.id
        assessment = bobua_rev.document_assessment or {}
        assert assessment.get("published_at")
        assert assessment.get("suitability") == "NEEDS_ADJUSTMENT"
        assert assessment.get("document_ids") == [str(active_doc.id)]

        # 5. Kiểm tra choduyet@nutrismart.vn & taikhoanmoi@nutrismart.vn
        pend_plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == u_pend.id).all()
        assert [p.status for p in pend_plans] == ["PENDING_EXPERT_REVIEW"]
        assert db.query(MedicalReview).filter(
            MedicalReview.user_id == u_pend.id, MedicalReview.status == "PENDING"
        ).count() == 1

        assert db.query(NutritionPlan).filter(NutritionPlan.user_id == u_new.id).all() == []
        assert db.query(MedicalReview).filter(MedicalReview.user_id == u_new.id).all() == []
        assert db.query(MedicalAttachment).filter(MedicalAttachment.user_id == u_new.id).all() == []

    # Kiểm tra API dashboard 30 ngày của 30ngay@nutrismart.vn trả dữ liệu mượt
    r_login_30 = client.post("/api/v1/auth/login", json={"email": "30ngay@nutrismart.vn", "password": DEMO_PASSWORD})
    assert r_login_30.status_code == 200
    tok30 = r_login_30.json()["access_token"]
    r_sum = client.get("/api/v1/tracking/summary?days=30", headers={"Authorization": f"Bearer {tok30}"})
    assert r_sum.status_code == 200
    sum_rows = r_sum.json()
    assert sum(1 for row in sum_rows if row["kcal_intake"] > 0 and row["kcal_burned"] > 0) >= 29
    # Nộp thật qua API với form rút gọn, không giả nhãn DUE hoặc bỏ qua lịch kỳ.
    submitted = client.post(f'/api/v1/plans/checkins/{due_id}/submit',headers={'Authorization':f'Bearer {tok30}'},json={'actual_weight_kg':74.3,'actual_activity_level':3,'adherence_pct':80,'notes':'Kiểm thử demo đến hạn'})
    assert submitted.status_code == 200,submitted.text
    assert submitted.json()['status'] == 'COMPLETED'
    assert submitted.json()['meal_log_days'] == 7
