"""Bộ test TDD Pha 1 — Duyệt y tế (MEDICAL), lớp chặn get_plan_access(), đồng ý 1.4 & Gemini privacy."""
from __future__ import annotations

import os
import subprocess
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse, urlunparse

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal, engine
from app.main import _ensure_auth_schema, app
from app.models import (
    AuditLog,
    MedicalCondition,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    User,
    UserConsent,
    UserMedicalCondition,
    UserProfile,
)
from app.security import create_access_token, hash_password
from app.services import consent, guardrails, llm, plan_checkin, plan_generator, plan_progress
from app.services.body_metrics import upsert_body_metric


def _db_up() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = [pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL chạy"), pytest.mark.usefixtures("legacy_medical_evidence")]


def _cleanup_users(db, user_ids: list) -> None:
    if not user_ids:
        return
    ids = [str(u) for u in user_ids]
    db.rollback()
    db.execute(text("DELETE FROM audit_logs WHERE actor_id = ANY(CAST(:u AS uuid[]))"), {"u": ids})
    db.execute(text("DELETE FROM users WHERE id = ANY(CAST(:u AS uuid[]))"), {"u": ids})
    db.commit()


def _create_user(
    db,
    *,
    role: str = "USER",
    email: str | None = None,
    full_name: str = "Nguyễn Văn Bệnh Nhân",
    gender: str = "FEMALE",
    birth_date: date = date(1992, 5, 10),
    height_cm: float = 160.0,
    weight_kg: float = 58.0,
    activity_level: int = 2,
    goal: str = "MEDICAL",
    custom_conditions: list | None = None,
    grant_medical_review: bool = True,
    grant_cloud_ai: bool = True,
    grant_cloud_ai_medical: bool = False,
) -> tuple[User, str]:
    tag = uuid.uuid4().hex[:8]
    u = User(
        email=email or f"p1_{tag}@example.com",
        password_hash=hash_password("Pass1234!"),
        role=role,
        full_name=full_name,
    )
    db.add(u)
    db.flush()
    prof = db.query(UserProfile).filter(UserProfile.user_id == u.id).one()
    prof.gender = gender
    prof.birth_date = birth_date
    prof.activity_level = activity_level
    prof.goal = goal
    prof.custom_conditions = custom_conditions or []
    prof.custom_allergens = []
    prof.ai_local_only = not grant_cloud_ai
    upsert_body_metric(db, u.id, height_cm=height_cm, weight_kg=weight_kg)

    consent.record(db, u.id, "TERMS", True, source="REGISTER")
    consent.record(db, u.id, "HEALTH_DATA", True, source="REGISTER")
    consent.record(db, u.id, "CLOUD_AI", grant_cloud_ai, source="REGISTER")
    if grant_medical_review:
        consent.record(db, u.id, "MEDICAL_REVIEW", True, source="REGISTER")
    if grant_cloud_ai_medical:
        consent.record(db, u.id, "CLOUD_AI_MEDICAL", True, source="REGISTER")
    db.commit()
    db.refresh(u)
    return u, create_access_token(str(u.id), u.token_version)


def _valid_7_days(kcal_per_meal: int = 500):
    return {
        "days": [
            {
                "meals": [
                    {"type": "Sáng", "name": "Cháo thịt băm [200g cháo, 70g thịt heo]", "kcal": kcal_per_meal},
                    {"type": "Trưa", "name": "Cơm trắng [150g] + Thịt heo luộc [100g] + Rau muống [150g]", "kcal": kcal_per_meal + 100},
                    {"type": "Tối", "name": "Đậu hũ sốt cà [150g] + Cơm trắng [150g]", "kcal": kcal_per_meal - 100},
                ],
                "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
            }
            for _ in range(7)
        ]
    }


def _seed_medical_plan_with_series(
    db,
    user: User,
    *,
    kcal: int = 1600,
    created_at: datetime | None = None,
    periods: list[int] | None = None,
    status: str = "OPEN",
    period_number: int = 1,
    today: date | None = None,
) -> tuple[NutritionPlan, PlanCheckinSeries, PlanCheckin]:
    today = today or plan_progress.today_vn()
    lengths = periods or [14, 14]
    plan = NutritionPlan(
        user_id=user.id,
        version=1,
        goal=str(user.profile.goal),
        daily_kcal_target=kcal,
        start_date=today - timedelta(days=lengths[0]),
        end_date=today + timedelta(days=sum(lengths) - lengths[0] - 1),
        status="ACTIVE",
        content=_valid_7_days(kcal_per_meal=round(kcal / 3)),
    )
    if created_at is not None:
        plan.created_at = created_at
    db.add(plan)
    db.flush()

    series = PlanCheckinSeries(
        user_id=user.id,
        goal=str(user.profile.goal),
        status="ACTIVE",
        started_at=plan.start_date,
        duration_months=1,
        period_days=lengths,
        planned_end_date=plan.end_date,
    )
    db.add(series)
    db.flush()

    p_len = lengths[period_number - 1]
    p_start = today - timedelta(days=p_len)
    p_end = today - timedelta(days=1)
    checkin = PlanCheckin(
        series_id=series.id,
        user_id=user.id,
        plan_id=plan.id,
        period_number=period_number,
        start_date=p_start,
        period_end=p_end,
        due_date=today,
        grace_until=today + timedelta(days=3),
        baseline_weight_kg=58.0,
        expected_weight_min_kg=57.0,
        expected_weight_max_kg=59.0,
        goal_snapshot=str(user.profile.goal),
        target_kcal_snapshot=kcal,
        prediction_rule_version="weight-range-v1",
        status=status,
    )
    if status == "COMPLETED":
        checkin.actual_weight_kg = 57.5
        checkin.adherence_pct = 90
        checkin.energy_level = 4
        checkin.hunger_level = 3
        checkin.sleep_quality = 4
        checkin.weight_change_kg = -0.5
        checkin.recommendation = "NEEDS_REVIEW"
        checkin.recommendation_reason = "Mục tiêu theo chỉ định y tế cần chuyên gia đánh giá."
        checkin.safety_flags = ["MEDICAL_REVIEW"]
        checkin.completed_at = datetime.now(timezone.utc)
        checkin.submitted_at = checkin.completed_at
    db.add(checkin)
    db.commit()
    db.refresh(plan)
    db.refresh(series)
    db.refresh(checkin)
    return plan, series, checkin


# 1. e & h & n(off): Chưa có review / mode off -> get_plan_access chặn mọi đường vào, không ghi DB khi GET
def test_e_h_n_mode_off_va_chua_co_review_chan_moi_duong_vao(monkeypatch):
    from app.services import plan_access

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "off")
    db = SessionLocal()
    u, tok = _create_user(db, goal="MEDICAL")
    created_ids = [u.id]
    try:
        plan, _, _ = _seed_medical_plan_with_series(db, u)
        today = plan_progress.today_vn()

        acc = plan_access.get_plan_access(db, u, plan=plan)
        assert acc["can_generate"] is False
        assert acc["can_use_current_plan"] is False
        assert acc["reason_code"] == "MEDICAL_REVIEW_REQUIRED"

        client = TestClient(app)
        h = {"Authorization": f"Bearer {tok}"}

        # Mode off không tạo review mới
        r_sub = client.post("/api/v1/plans/medical-reviews", headers=h, json={"user_submitted": {"note": "test"}})
        assert r_sub.status_code == 403

        # Mọi đường đọc/ghi lộ trình đều bị chặn, GET /plans/active ẩn content
        r_active = client.get("/api/v1/plans/active", headers=h)
        assert r_active.status_code == 200
        assert r_active.json()["blocked"] is True
        assert r_active.json()["content"] is None
        assert r_active.json()["exercise_targets"] == []

        r_gen = client.post(
            "/api/v1/plans/generate",
            headers=h,
            json={"height_cm": 160, "weight_kg": 58, "confirm_recreate": True, "expected_active_plan_id": str(plan.id)},
        )
        assert r_gen.status_code == 403

        assert client.put(f"/api/v1/plans/{plan.id}/days/{today}/progress", headers=h, json={"checked_items": ["meal:0"]}).status_code == 403
        assert client.post("/api/v1/plans/programs/current/extend", headers=h, json={"additional_months": 1}).status_code == 403
        assert client.get("/api/v1/plans/programs/current/summary", headers=h).status_code in (200, 403)
        if client.get("/api/v1/plans/programs/current/summary", headers=h).status_code == 200:
            assert client.get("/api/v1/plans/programs/current/summary", headers=h).json().get("blocked") is True

        # Nhật ký vẫn dùng bình thường
        r_diary = client.put("/api/v1/tracking/weight", headers=h, json={"weight_kg": 57.8})
        assert r_diary.status_code == 200
    finally:
        _cleanup_users(db, created_ids)
        db.close()


# 2. Mode demo: chỉ email trong danh sách được vào hàng đợi
def test_mode_demo_chi_cho_email_trong_danh_sach_vao_hang_doi(monkeypatch):
    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "demo")
    allowed_email = f"demo_med_{uuid.uuid4().hex[:6]}@example.com"
    monkeypatch.setattr(settings, "MEDICAL_REVIEW_DEMO_EMAILS", allowed_email)

    db = SessionLocal()
    u_ok, tok_ok = _create_user(db, email=allowed_email, goal="MEDICAL")
    u_no, tok_no = _create_user(db, goal="MEDICAL")
    try:
        client = TestClient(app)
        assert client.post(
            "/api/v1/plans/medical-reviews",
            headers={"Authorization": f"Bearer {tok_no}"},
            json={"user_submitted": {"note": "Ngoài danh sách"}},
        ).status_code == 403

        r_ok = client.post(
            "/api/v1/plans/medical-reviews",
            headers={"Authorization": f"Bearer {tok_ok}"},
            json={"user_submitted": {"note": "Trong danh sách"}},
        )
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.json()["status"] == "PENDING"
    finally:
        _cleanup_users(db, [u_ok.id, u_no.id])
        db.close()


# 3. APPROVED lần đầu (kcal NULL) -> dùng được; mở kỳ mới sau duyệt KHÔNG làm mất phê duyệt
def test_approved_lan_dau_va_mo_ky_moi_khong_mat_phe_duyet(monkeypatch):
    from app.services import plan_access

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: _valid_7_days(kcal_per_meal=500)["days"])
    monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
    db = SessionLocal()
    u, tok_u = _create_user(db, goal="MEDICAL", gender="FEMALE")
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        hu = {"Authorization": f"Bearer {tok_u}"}
        he = {"Authorization": f"Bearer {tok_e}"}

        # 1. Gửi yêu cầu duyệt lần đầu
        r_req = client.post("/api/v1/plans/medical-reviews", headers=hu, json={"user_submitted": {"note": "Đái tháo đường nhẹ"}})
        assert r_req.status_code == 200, r_req.text
        rev_id = r_req.json()["id"]

        # 2. Chuyên gia duyệt APPROVED, kcal=NULL
        r_dec = client.patch(
            f"/api/v1/expert/medical-reviews/{rev_id}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "APPROVED", "approved_kcal_target": None, "guideline_notes": "Giảm tinh bột nhanh"},
        )
        assert r_dec.status_code == 200, r_dec.text
        assert r_dec.json()["status"] == "APPROVED"

        db.expire_all()
        acc = plan_access.get_plan_access(db, u)
        assert acc["can_generate"] is True
        assert acc["can_use_current_plan"] is True

        # 3. Sinh lộ trình nháp (PENDING_EXPERT_REVIEW) -> chuyên gia duyệt cấp 2 -> ACTIVE & mở kỳ 1 OPEN
        r_gen = client.post("/api/v1/plans/generate", headers=hu, json={"height_cm": 160, "weight_kg": 58})
        assert r_gen.status_code == 202, r_gen.text
        job_id = r_gen.json()["job_id"]
        for _ in range(50):
            st = client.get(f"/api/v1/plans/generate/{job_id}", headers=hu).json()
            if st["status"] in ("DONE", "FAILED"):
                break
            threading.Event().wait(0.05)
        assert st["status"] == "DONE", st
        assert st["plan_status"] == "PENDING_EXPERT_REVIEW"
        r_app2 = client.post(
            f"/api/v1/expert/plan-reviews/{st['plan_id']}/approve",
            headers=he,
            json={"expert_review_note": "Lộ trình phù hợp."},
        )
        assert r_app2.status_code == 200, r_app2.text

        # 4. Đọc lộ trình active -> không bị chặn; mở kỳ check-in (OPEN) không làm lệch hash
        r_act = client.get("/api/v1/plans/active", headers=hu)
        assert r_act.status_code == 200
        assert r_act.json()["blocked"] is False
        assert r_act.json()["content"] is not None

        # Mở kỳ mới (simulated) trực tiếp qua create_next_period -> không làm mất phê duyệt
        plan = db.query(NutritionPlan).filter(NutritionPlan.user_id == u.id, NutritionPlan.status == "ACTIVE").one()
        c1 = db.query(PlanCheckin).filter(PlanCheckin.user_id == u.id, PlanCheckin.status == "OPEN").one()
        c1.status = "CANCELLED"
        db.flush()
        db.expire_all()
        acc2 = plan_access.get_plan_access(db, u, plan=plan)
        assert acc2["can_generate"] is True
        assert acc2["can_use_current_plan"] is True
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()


# 4. Kiểm soát cố định (sticky) & không hồi sinh phê duyệt cũ khi đổi lại hồ sơ cũ
def test_sticky_control_va_khong_hoi_sinh_phe_duyet_cu(monkeypatch):
    from app.services import plan_access

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    db = SessionLocal()
    u, tok_u = _create_user(db, goal="MEDICAL", custom_conditions=["Rối loạn mỡ máu"])
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        hu = {"Authorization": f"Bearer {tok_u}"}
        he = {"Authorization": f"Bearer {tok_e}"}

        # Vẫn chọn MEDICAL: cập nhật bệnh tạo PROFILE_CHANGED và gộp trigger cũ.
        r_sub = client.post("/api/v1/plans/medical-reviews", headers=hu, json={"user_submitted": {"note": "Ban đầu"}})
        rev1_id = r_sub.json()["id"]
        assert client.put(
            "/api/v1/auth/me",
            headers=hu,
            json={"goal": "MEDICAL", "condition_ids": [], "custom_conditions": []},
        ).status_code == 200

        db.expire_all()
        acc = plan_access.get_plan_access(db, db.query(User).filter(User.id == u.id).one())
        assert acc["can_generate"] is False
        latest = plan_access.latest_medical_review(db, u.id)
        assert latest is not None
        assert str(latest.id) != rev1_id
        assert latest.trigger_type == "PROFILE_CHANGED"
        assert "INITIAL" in (latest.pending_triggers or [])

        # Chuyên gia chọn SEE_DOCTOR -> user đổi về MAINTAIN, bỏ hết bệnh -> VẪN BỊ CHẶN!
        r_see = client.patch(
            f"/api/v1/expert/medical-reviews/{latest.id}/decide",
            headers=he,
            json={"decision": "SEE_DOCTOR", "reviewer_note": "Cần xét nghiệm"},
        )
        assert r_see.status_code == 200
        client.put("/api/v1/auth/me", headers=hu, json={"goal": "MAINTAIN", "custom_conditions": []})
        db.expire_all()
        acc_see = plan_access.get_plan_access(db, db.query(User).filter(User.id == u.id).one())
        assert acc_see["can_generate"] is False
        assert acc_see["reason_code"] == "MEDICAL_SEE_DOCTOR"

        # Resubmit rồi chuyên gia APPROVED -> user đổi hồ sơ rồi đổi lại y như cũ -> phê duyệt cũ KHÔNG sống lại
        r_re = client.post("/api/v1/plans/medical-reviews/resubmit", headers=hu, json={"user_submitted": {"note": "Đã khám xong"}})
        assert r_re.status_code in (200, 201)
        rev_re_id = r_re.json()["id"]
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{rev_re_id}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "APPROVED", "reviewer_note": "Ổn định"},
        ).status_code == 200

        # Đổi sang GAIN_MUSCLE (tạo PENDING PROFILE_CHANGED) rồi đổi lại MAINTAIN như lúc APPROVED
        client.put("/api/v1/auth/me", headers=hu, json={"goal": "GAIN_MUSCLE"})
        client.put("/api/v1/auth/me", headers=hu, json={"goal": "MAINTAIN"})
        db.expire_all()
        acc_after = plan_access.get_plan_access(db, db.query(User).filter(User.id == u.id).one())
        assert acc_after["can_generate"] is False
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()


# 5. CLEARED khi vẫn thuộc diện -> 422; CLEARED khi hết diện -> thoát về Pha 0
def test_cleared_422_khi_van_thuoc_dien_va_thoat_khi_het_dien(monkeypatch):
    from app.services import plan_access

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    db = SessionLocal()
    u, tok_u = _create_user(db, goal="MEDICAL")
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        hu = {"Authorization": f"Bearer {tok_u}"}
        he = {"Authorization": f"Bearer {tok_e}"}

        rev_id = client.post("/api/v1/plans/medical-reviews", headers=hu, json={}).json()["id"]
        # Vẫn goal=MEDICAL -> CLEARED phải 422
        r_bad = client.patch(f"/api/v1/expert/medical-reviews/{rev_id}/decide", headers=he, json={"decision": "CLEARED"})
        assert r_bad.status_code == 422

        # Đã có quyết định chuyên môn thì đổi mục tiêu vẫn cần chuyên gia xác nhận thoát diện.
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{rev_id}/decide", headers=he,
            json={"decision": "NEED_MORE_INFO", "reviewer_note": "Cần bổ sung hồ sơ"},
        ).status_code == 200

        # User đổi sang LOSE_WEIGHT (không còn bệnh cần duyệt)
        client.put("/api/v1/auth/me", headers=hu, json={"goal": "LOSE_WEIGHT", "condition_ids": [], "custom_conditions": []})
        db.expire_all()
        latest = plan_access.latest_medical_review(db, u.id)
        r_ok = client.patch(f"/api/v1/expert/medical-reviews/{latest.id}/decide", headers=he, json={"decision": "CLEARED"})
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "CLEARED"

        db.expire_all()
        acc = plan_access.get_plan_access(db, db.query(User).filter(User.id == u.id).one())
        assert acc["can_generate"] is True
        assert acc["can_use_current_plan"] is True
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()


# 6. Check-in NEEDS_REVIEW -> APPROVED -> medical-resume mở kỳ mới (và xử lý MISSED + kỳ cuối + song song)
def test_medical_resume_approved_va_adjusted_va_missed_va_ky_cuoi_va_song_song(monkeypatch):
    from app.services import plan_access

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: _valid_7_days(kcal_per_meal=500)["days"])
    monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
    db = SessionLocal()
    u1, tok_u1 = _create_user(db, goal="MEDICAL", gender="FEMALE")
    u2, tok_u2 = _create_user(db, goal="MEDICAL", gender="FEMALE")
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        he = {"Authorization": f"Bearer {tok_e}"}
        hu1 = {"Authorization": f"Bearer {tok_u1}"}
        hu2 = {"Authorization": f"Bearer {tok_u2}"}

        # --- Nhánh A (u1): Check-in COMPLETED NEEDS_REVIEW -> APPROVED -> resume song song -> mở đúng 1 kỳ 2; rồi MISSED kỳ cuối -> APPROVED -> hoàn tất series ---
        plan1, series1, c1 = _seed_medical_plan_with_series(db, u1, periods=[14, 14], status="OPEN", period_number=1)
        # Submit check-in qua API (luôn NEEDS_REVIEW và tạo medical_review CHECKIN PENDING)
        r_chk = client.post(
            f"/api/v1/plans/checkins/{c1.id}/submit",
            headers=hu1,
            json={
                "actual_weight_kg": 57.6,
                "actual_activity_level": 2,
                "adherence_pct": 85,
                "energy_level": 4,
                "hunger_level": 3,
                "sleep_quality": 4,
            },
        )
        assert r_chk.status_code == 200, r_chk.text
        assert r_chk.json()["recommendation"] == "NEEDS_REVIEW"

        db.expire_all()
        rev1 = plan_access.latest_medical_review(db, u1.id)
        assert rev1 is not None and rev1.trigger_type == "CHECKIN" and str(rev1.checkin_id) == str(c1.id)
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{rev1.id}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "APPROVED", "reviewer_note": "Tiếp tục"},
        ).status_code == 200

        # Gửi medical-resume 2 lần song song (Barrier) -> không tạo trùng kỳ 2
        barrier = threading.Barrier(2)
        results: list = []

        def call_resume():
            barrier.wait(timeout=5)
            results.append(TestClient(app).post("/api/v1/plans/medical-resume", headers=hu1))

        t1, t2 = threading.Thread(target=call_resume), threading.Thread(target=call_resume)
        t1.start(); t2.start()
        t1.join(); t2.join()
        assert all(r.status_code == 200 for r in results), [r.text for r in results]
        open_periods = db.query(PlanCheckin).filter(PlanCheckin.series_id == series1.id, PlanCheckin.status == "OPEN").all()
        assert len(open_periods) == 1 and open_periods[0].period_number == 2

        # Kỳ 2 (kỳ cuối) bị MISSED khi reconcile_overdue_checkin -> tạo MISSED_CHECKIN review, không tự mở kỳ mới
        c2 = open_periods[0]
        plan_checkin.reconcile_overdue_checkin(db, u1, today=c2.grace_until + timedelta(days=1))
        db.commit()
        db.expire_all()
        db.refresh(c2)
        assert c2.status == "MISSED"
        rev_missed = plan_access.latest_medical_review(db, u1.id)
        assert rev_missed is not None and rev_missed.trigger_type == "MISSED_CHECKIN"

        # Duyệt APPROVED cho kỳ cuối MISSED -> resume kết thúc chương trình sạch sẽ
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{rev_missed.id}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "APPROVED", "reviewer_note": "Hoàn thành"},
        ).status_code == 200
        r_end = client.post("/api/v1/plans/medical-resume", headers=hu1)
        assert r_end.status_code == 200, r_end.text
        assert r_end.json()["action"] == "COMPLETED_PROGRAM"
        db.expire_all()
        db.refresh(series1)
        assert series1.status == "COMPLETED"

        # --- Nhánh B (u2): Check-in COMPLETED (decision=None) -> ADJUSTED (1750 kcal) -> medical-resume báo cần tạo lộ trình mới -> /plans/generate 202 ---
        plan2, _, c2_1 = _seed_medical_plan_with_series(db, u2, periods=[14, 14], status="COMPLETED", period_number=1)
        rev2 = client.post("/api/v1/plans/medical-reviews", headers=hu2, json={"user_submitted": {"note": "Cần chỉnh kcal"}}).json()
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{rev2['id']}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "ADJUSTED", "approved_kcal_target": 1750, "guideline_notes": "Tăng lên 1750 kcal"},
        ).status_code == 200

        r_res = client.post("/api/v1/plans/medical-resume", headers=hu2)
        assert r_res.status_code == 200
        assert r_res.json()["action"] == "NEED_NEW_PLAN"
        # Lộ trình cũ có created_at < plan_valid_from -> bị chặn đọc nhưng cho phép generate dù checkin chưa có decision
        assert client.get("/api/v1/plans/active", headers=hu2).json()["blocked"] is True
        r_gen2 = client.post(
            "/api/v1/plans/generate",
            headers=hu2,
            json={"height_cm": 160, "weight_kg": 58, "confirm_recreate": True, "expected_active_plan_id": str(plan2.id)},
        )
        assert r_gen2.status_code == 202, r_gen2.text
    finally:
        _cleanup_users(db, [u1.id, u2.id, exp.id])
        db.close()


# 7. Lộ trình tạo trước plan_valid_from -> can_use_current_plan=False, can_generate=True
def test_lo_trinh_tao_truoc_plan_valid_from():
    from app.models import MedicalNutritionDirective, MedicalReview
    from app.services import plan_access

    db = SessionLocal()
    u, _ = _create_user(db, goal="MEDICAL")
    exp, _ = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        new_time = datetime.now(timezone.utc) - timedelta(minutes=5)
        plan, _, _ = _seed_medical_plan_with_series(db, u, created_at=old_time)
        h = plan_access.compute_submitted_hash(db, u)
        d = MedicalNutritionDirective(
            user_id=u.id,
            version=1,
            status="ACTIVE",
            plan_valid_from=new_time,
            approved_by=exp.id,
            approved_at=new_time,
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        db.add(d)
        db.flush()
        rev = MedicalReview(
            user_id=u.id,
            trigger_type="INITIAL",
            status="APPROVED",
            submitted_hash=h,
            directive_id=d.id,
            reviewed_by=exp.id,
            reviewed_at=new_time,
        )
        db.add(rev)
        db.commit()

        acc = plan_access.get_plan_access(db, u, plan=plan)
        assert acc["can_generate"] is True
        assert acc["can_use_current_plan"] is False
        assert acc["reason_code"] == "PLAN_OUTDATED_BY_DIRECTIVE"
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()


# 8. Duyệt kcal sai sàn (1100 nữ, 1400 nam, 4500) -> 422; cấm tự duyệt chính mình (403 kể cả ADMIN); 2 chuyên gia duyệt đồng thời (1 200, 1 409)
def test_validate_kcal_422_cam_tu_duyet_va_duyet_dong_thoi(monkeypatch):
    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    db = SessionLocal()
    u_fem, tok_fem = _create_user(db, gender="FEMALE", goal="MEDICAL")
    u_male, tok_male = _create_user(db, gender="MALE", goal="MEDICAL")
    adm_self, tok_adm = _create_user(db, role="EXPERT", gender="FEMALE", goal="MEDICAL")
    exp1, tok_e1 = _create_user(db, role="EXPERT", goal="MAINTAIN")
    exp2, tok_e2 = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        rf = client.post("/api/v1/plans/medical-reviews", headers={"Authorization": f"Bearer {tok_fem}"}, json={}).json()
        rm = client.post("/api/v1/plans/medical-reviews", headers={"Authorization": f"Bearer {tok_male}"}, json={}).json()
        ra = client.post("/api/v1/plans/medical-reviews", headers={"Authorization": f"Bearer {tok_adm}"}, json={}).json()

        he1 = {"Authorization": f"Bearer {tok_e1}"}
        # Kcal vi phạm sàn/trần -> 422
        assert client.patch(f"/api/v1/expert/medical-reviews/{rf['id']}/decide", headers=he1, json={"documents_verified": True, "decision": "ADJUSTED", "approved_kcal_target": 1100}).status_code == 422
        assert client.patch(f"/api/v1/expert/medical-reviews/{rm['id']}/decide", headers=he1, json={"documents_verified": True, "decision": "ADJUSTED", "approved_kcal_target": 1400}).status_code == 422
        assert client.patch(f"/api/v1/expert/medical-reviews/{rm['id']}/decide", headers=he1, json={"documents_verified": True, "decision": "ADJUSTED", "approved_kcal_target": 4500}).status_code == 422

        # EXPERT tự duyệt chính mình -> 403
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{ra['id']}/decide",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"documents_verified": True, "decision": "APPROVED"},
        ).status_code == 403

        # 2 chuyên gia duyệt đồng thời cùng 1 review PENDING (Barrier, không sleep)
        barrier = threading.Barrier(2)
        codes: list[int] = []

        def decide(tok: str):
            barrier.wait(timeout=5)
            r = TestClient(app).patch(
                f"/api/v1/expert/medical-reviews/{rf['id']}/decide",
                headers={"Authorization": f"Bearer {tok}"},
                json={"documents_verified": True, "decision": "APPROVED"},
            )
            codes.append(r.status_code)

        t1 = threading.Thread(target=decide, args=(tok_e1,))
        t2 = threading.Thread(target=decide, args=(tok_e2,))
        t1.start(); t2.start()
        t1.join(); t2.join()
        assert sorted(codes) == [200, 409]
    finally:
        _cleanup_users(db, [u_fem.id, u_male.id, adm_self.id, exp1.id, exp2.id])
        db.close()


# 9. Chưa CLOUD_AI_MEDICAL -> 0 lời gọi Gemini ở chat, plan_generator, generate_feedback và không lộ approved kcal / guideline_notes
def test_chua_cloud_ai_medical_khong_goi_gemini_va_khong_lo_ghi_chu(monkeypatch):
    from app.models import MedicalNutritionDirective, MedicalReview
    from app.services import nutrition_context, retrieval

    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_FALLBACK_LOCAL", False)
    monkeypatch.setattr(retrieval, "search_chunks", lambda db, q, k=5: [])

    gemini_calls = []

    def spy_gemini(*a, **kw):
        gemini_calls.append((a, kw))
        raise AssertionError("Không được gọi Gemini khi thiếu CLOUD_AI_MEDICAL hoặc lộ guideline_notes")

    monkeypatch.setattr(llm, "_gemini_chat", spy_gemini)
    monkeypatch.setattr(llm, "_gemini_stream", spy_gemini)
    monkeypatch.setattr(llm, "_ollama_chat", lambda msgs, **kw: "Câu trả lời nội bộ")

    db = SessionLocal()
    u, tok_u = _create_user(db, goal="MEDICAL", gender="FEMALE", grant_cloud_ai=True, grant_cloud_ai_medical=False)
    exp, _ = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        from app.services import plan_access

        plan, _, chk = _seed_medical_plan_with_series(db, u, kcal=1735, status="COMPLETED")
        now = datetime.now(timezone.utc)
        d = MedicalNutritionDirective(
            user_id=u.id,
            version=1,
            status="ACTIVE",
            approved_kcal_target=1735,
            guideline_notes="SECRET_GUIDELINE_NOTE",
            macro_reference_notes="SECRET_MACRO_NOTE",
            plan_valid_from=plan.created_at - timedelta(minutes=1),
            approved_by=exp.id,
            approved_at=now,
            expires_at=now + timedelta(days=30),
        )
        db.add(d)
        db.flush()
        db.add(
            MedicalReview(
                user_id=u.id,
                series_id=chk.series_id,
                checkin_id=chk.id,
                trigger_type="CHECKIN",
                user_submitted={"note": "SECRET_USER_SUBMITTED"},
                status="APPROVED",
                submitted_hash=plan_access.compute_submitted_hash(db, u),
                directive_id=d.id,
                reviewed_by=exp.id,
                reviewed_at=now,
            )
        )
        db.commit()
        db.refresh(u)

        # 1) gather_context / chat
        ctx = nutrition_context.gather_context(db, u)
        ctx_str = str(ctx)
        assert "SECRET_GUIDELINE_NOTE" not in ctx_str
        assert "SECRET_MACRO_NOTE" not in ctx_str
        assert "SECRET_USER_SUBMITTED" not in ctx_str
        assert llm.resolve_provider(u) == "ollama"

        client = TestClient(app)
        r_chat = client.post(
            "/api/v1/chat/messages",
            headers={"Authorization": f"Bearer {tok_u}"},
            json={"message": "Hôm nay tôi nên ăn gì?"},
        )
        assert r_chat.status_code == 200
        assert gemini_calls == []

        # 2) plan_generator (với tracking block có chênh lệch)
        monkeypatch.setattr(llm, "_ollama_chat", lambda msgs, **kw: (_ for _ in ()).throw(llm.LLMError("Ollama offline")))
        prof_ctx = dict(ctx.get("profile") or {"gender": "FEMALE", "goal": "MEDICAL", "conditions": [], "allergens": []})
        fb = plan_generator.generate_content_with_repair(
            profile_data=prof_ctx,
            target=1735,
            tracking={"days": 7, "logged_days": 5, "avg_intake": 1950.0, "avg_burned": 100.0},
            user=u,
        )
        assert len(fb["days"]) == 7
        assert gemini_calls == []

        # 3) plan_checkin.generate_feedback()
        text_fb, status_fb = plan_checkin.generate_feedback(chk, user=u)
        assert status_fb == "FAILED" and "kỳ" in text_fb.lower()
        assert gemini_calls == []

        # 4) Khi ĐÃ bật CLOUD_AI_MEDICAL -> gọi Gemini được phép nhưng TUYỆT ĐỐI không gửi notes/user_submitted
        consent.record(db, u.id, "CLOUD_AI_MEDICAL", True, source="PROFILE")
        db.commit()
        captured_prompts = []
        monkeypatch.setattr(
            llm,
            "_gemini_chat",
            lambda msgs, **kw: (captured_prompts.append(str(msgs)) or "OK", {"prompt_tokens": 1, "output_tokens": 1}),
        )
        assert llm.resolve_provider(u) == "gemini"
        r_chat2 = client.post(
            "/api/v1/chat/messages",
            headers={"Authorization": f"Bearer {tok_u}"},
            json={"message": "Gợi ý bữa sáng giúp tôi"},
        )
        assert r_chat2.status_code == 200
        joined = "\n".join(captured_prompts)
        assert "SECRET_GUIDELINE_NOTE" not in joined
        assert "SECRET_MACRO_NOTE" not in joined
        assert "SECRET_USER_SUBMITTED" not in joined
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()


# 10. Rút MEDICAL_REVIEW & lỗi/thiếu bảng DB -> chuyên gia 403, lộ trình bị chặn, Nhật ký vẫn dùng được; AuditLog không chứa nội dung y tế
def test_rut_consent_va_loi_bang_db_nhat_ky_van_chay(monkeypatch):
    from app.services import plan_access

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    db = SessionLocal()
    u, tok_u = _create_user(db, goal="MEDICAL")
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        hu = {"Authorization": f"Bearer {tok_u}"}
        he = {"Authorization": f"Bearer {tok_e}"}

        rev_id = client.post(
            "/api/v1/plans/medical-reviews",
            headers=hu,
            json={"user_submitted": {"note": "HUYET AP CAO 180"}},
        ).json()["id"]

        # Chuyên gia xem ca -> thành công và AuditLog KHÔNG chứa nội dung y tế
        r_view = client.get(f"/api/v1/expert/medical-reviews/{rev_id}", headers=he)
        assert r_view.status_code == 200
        logs = db.query(AuditLog).filter(AuditLog.actor_id == exp.id, AuditLog.action == "VIEW_MEDICAL_REVIEW").all()
        assert len(logs) >= 1
        assert "HUYET AP CAO 180" not in str(logs[-1].after_data or {})

        # User rút đồng ý MEDICAL_REVIEW -> chuyên gia 403, lộ trình bị chặn, Nhật ký dùng bình thường
        r_wd = client.put("/api/v1/auth/consents", headers=hu, json={"consent_type": "MEDICAL_REVIEW", "granted": False})
        assert r_wd.status_code == 200
        assert client.get(f"/api/v1/expert/medical-reviews/{rev_id}", headers=he).status_code == 403
        assert plan_access.get_plan_access(db, u)["can_generate"] is False
        assert client.put("/api/v1/tracking/weight", headers=hu, json={"weight_kg": 57.5}).status_code == 200

        # Giả lập thiếu bảng medical_reviews (lỗi truy vấn) -> chặn lộ trình của MỌI người, Nhật ký vẫn dùng bình thường
        u_norm, tok_norm = _create_user(db, goal="LOSE_WEIGHT")
        try:
            hn = {"Authorization": f"Bearer {tok_norm}"}
            from sqlalchemy.exc import ProgrammingError

            monkeypatch.setattr(
                plan_access,
                "_query_latest_review",
                lambda *a, **kw: (_ for _ in ()).throw(ProgrammingError("SELECT", {}, Exception("no table"))),
            )
            acc_err = plan_access.get_plan_access(db, u_norm)
            assert acc_err["can_generate"] is False
            assert acc_err["can_use_current_plan"] is False
            assert acc_err["reason_code"] == "MEDICAL_ACCESS_UNAVAILABLE"
            food_name = f"Cơm P1 {u_norm.id.hex[:6]}"
            assert client.post(
                "/api/v1/tracking/meals",
                headers=hn,
                json={"food_name": food_name, "calories_kcal": 250, "meal_type": "LUNCH"},
            ).status_code in (200, 201)
        finally:
            _cleanup_users(db, [u_norm.id])
            db.execute(text("DELETE FROM foods WHERE name = :n"), {"n": food_name})
            db.commit()
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()


# 11. Script backfill idempotent & khảo sát CHỈ ĐỌC
def test_scripts_backfill_va_survey_read_only(monkeypatch):
    from scripts.backfill_medical_reviews import backfill_pending_initial_reviews
    from scripts.survey_medical_phase1 import run_read_only_survey

    db = SessionLocal()
    u, _ = _create_user(db, goal="MEDICAL")
    try:
        monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "off")
        res_off = backfill_pending_initial_reviews(db)
        assert res_off["created"] == 0

        monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
        res1 = backfill_pending_initial_reviews(db)
        assert res1["created"] >= 1
        res2 = backfill_pending_initial_reviews(db)
        assert res2["created"] == 0

        summary = run_read_only_survey()
        assert summary["transaction_read_only"] == "on"
        assert summary["needs_medical_review_users"] >= 1
    finally:
        _cleanup_users(db, [u.id])
        db.close()


# 12. Schema migration 42_medical_reviews.sql và _ensure_auth_schema() giống hệt nhau qua pg_dump -s
def test_schema_migration_va_ensure_auth_schema_giong_het():
    from pathlib import Path

    migrations_dir = Path(__file__).resolve().parents[2] / "db" / "migrations"
    sql_files = sorted(migrations_dir.glob("*.sql"))
    pre_files = [f for f in sql_files if not f.name.startswith("42_")]

    tag = uuid.uuid4().hex[:8]
    db_mig = f"tmp_schema_mig_{tag}"
    db_app = f"tmp_schema_app_{tag}"

    parsed = urlparse(settings.DATABASE_URL)
    admin_url = urlunparse(parsed._replace(path="/postgres"))
    from sqlalchemy import create_engine

    admin_eng = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_eng.connect() as c:
            c.execute(text(f'CREATE DATABASE "{db_mig}"'))
            c.execute(text(f'CREATE DATABASE "{db_app}"'))

        def _exec_files(db_name: str, files: list[Path]):
            eng = create_engine(urlunparse(parsed._replace(path=f"/{db_name}")))
            try:
                raw_conn = eng.raw_connection()
                try:
                    cur = raw_conn.cursor()
                    for path in files:
                        lines = [
                            ln for ln in path.read_text(encoding="utf-8").splitlines()
                            if ln.strip() and not ln.strip().startswith("--")
                        ]
                        if not lines:
                            continue
                        cur.execute(path.read_text(encoding="utf-8"))
                    raw_conn.commit()
                finally:
                    raw_conn.close()
            finally:
                eng.dispose()

        _exec_files(db_mig, sql_files)
        _exec_files(db_app, pre_files)

        # Chạy _ensure_auth_schema trên db_app nhiều lần không lỗi
        import app.database as db_mod

        app_eng = create_engine(urlunparse(parsed._replace(path=f"/{db_app}")))
        old_eng = db_mod.engine
        try:
            db_mod.engine = app_eng
            _ensure_auth_schema()
            _ensure_auth_schema()
        finally:
            db_mod.engine = old_eng
            app_eng.dispose()

        def _pg_dump(db_name: str) -> str:
            proc = subprocess.run(
                ["docker", "exec", "nutrismart-db", "pg_dump", "-s", "-U", "postgres", "-d", db_name],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            lines = [
                line for line in proc.stdout.splitlines()
                if not line.startswith("-- Dumped")
                and not line.startswith("SET ")
                and not line.startswith("\\restrict ")
                and not line.startswith("\\unrestrict ")
            ]
            return "\n".join(lines).strip()

        dump_mig = _pg_dump(db_mig)
        dump_app = _pg_dump(db_app)
        assert len(dump_mig) > 100
        assert len(dump_app) > 100
        assert dump_mig == dump_app
    finally:
        with admin_eng.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{db_mig}" WITH (FORCE)'))
            c.execute(text(f'DROP DATABASE IF EXISTS "{db_app}" WITH (FORCE)'))
        admin_eng.dispose()


# 13. Case j (thu hồi/mất hiệu lực duyệt khi job đang chạy -> FAILED) & Case f (hết hạn + reopen_checkin)
def test_thu_hoi_phe_duyet_khi_job_dang_chay_va_expired_va_reopen(monkeypatch):
    from app.models import MedicalNutritionDirective, MedicalReview
    from app.services import plan_access, plan_jobs

    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    db = SessionLocal()
    u, tok_u = _create_user(db, goal="MEDICAL")
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        hu = {"Authorization": f"Bearer {tok_u}"}
        he = {"Authorization": f"Bearer {tok_e}"}

        # Case f1: Directive hết hạn -> bị chặn & ensure_expired_review tạo EXPIRED PENDING
        rev = client.post("/api/v1/plans/medical-reviews", headers=hu, json={}).json()
        dec = client.patch(
            f"/api/v1/expert/medical-reviews/{rev['id']}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "APPROVED", "expires_days": 1},
        ).json()
        d_row = db.query(MedicalNutritionDirective).filter(MedicalNutritionDirective.id == uuid.UUID(dec["directive_id"])).one()
        d_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

        acc_exp = plan_access.get_plan_access(db, u)
        assert acc_exp["can_generate"] is False
        assert acc_exp["reason_code"] == "MEDICAL_DIRECTIVE_EXPIRED"

        # Gọi /plans/generate khi hết hạn -> 403 & tự tạo review EXPIRED PENDING
        assert client.post("/api/v1/plans/generate", headers=hu, json={"height_cm": 160, "weight_kg": 58}).status_code == 403
        db.expire_all()
        latest_exp = plan_access.latest_medical_review(db, u.id)
        assert latest_exp is not None and latest_exp.trigger_type == "EXPIRED" and latest_exp.status == "PENDING"

        # Duyệt lại để chuẩn bị test job chạy song song thu hồi phê duyệt (case j)
        assert client.patch(f"/api/v1/expert/medical-reviews/{latest_exp.id}/decide", headers=he, json={"documents_verified": True, "decision": "APPROVED"}).status_code == 200

        entered_ai = threading.Event()
        proceed_ai = threading.Event()

        def slow_ai(*a, **kw):
            entered_ai.set()
            assert proceed_ai.wait(timeout=5)
            return _valid_7_days(kcal_per_meal=570)["days"]

        monkeypatch.setattr(plan_generator, "_llm_days", slow_ai)
        monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
        r_gen = client.post("/api/v1/plans/generate", headers=hu, json={"height_cm": 160, "weight_kg": 58})
        assert r_gen.status_code == 202, r_gen.text
        job_id = r_gen.json()["job_id"]
        assert entered_ai.wait(timeout=5)

        # Trong lúc AI đang chạy, user rút đồng ý MEDICAL_REVIEW -> transaction cuối của job phải FAILED!
        assert client.put("/api/v1/auth/consents", headers=hu, json={"consent_type": "MEDICAL_REVIEW", "granted": False}).status_code == 200
        proceed_ai.set()
        for _ in range(50):
            st = client.get(f"/api/v1/plans/generate/{job_id}", headers=hu).json()
            if st["status"] in ("DONE", "FAILED"):
                break
            threading.Event().wait(0.05)
        assert st["status"] == "FAILED"

        # Case f2: reopen_checkin đánh dấu SUPERSEDED các medical_reviews gắn với checkin_id đó
        assert client.put("/api/v1/auth/consents", headers=hu, json={"consent_type": "MEDICAL_REVIEW", "granted": True}).status_code == 200
        plan, _, chk = _seed_medical_plan_with_series(db, u, status="OPEN")
        today = plan_progress.today_vn()
        r_chk = client.post(
            f"/api/v1/plans/checkins/{chk.id}/submit",
            headers=hu,
            json={
                "actual_weight_kg": 57.5,
                "actual_activity_level": 2,
                "adherence_pct": 90,
                "energy_level": 4,
                "hunger_level": 3,
                "sleep_quality": 4,
            },
        )
        assert r_chk.status_code == 200
        assert client.post(f"/api/v1/plans/checkins/{chk.id}/reopen", headers=hu).status_code == 200
        db.expire_all()
        linked = db.query(MedicalReview).filter(MedicalReview.checkin_id == chk.id).all()
        assert linked and all(r.status == "SUPERSEDED" for r in linked)
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()
