"""Kiểm thử cho luồng HITL 2 cấp duyệt lộ trình AI, duyệt tài liệu đính chính, 30% sở thích và bánh mì/gout."""
from __future__ import annotations

import threading
import uuid
from datetime import date

import pytest

pytestmark = pytest.mark.usefixtures("legacy_medical_evidence")
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal, engine
from app.main import _ensure_auth_schema, app
from app.models import NutritionPlan, PlanCheckin, User, UserProfile
from app.security import create_access_token, hash_password
from app.services import consent, food_preferences, guardrails, plan_access, plan_generator
from app.services.body_metrics import upsert_body_metric


def _db_up() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def _cleanup_users(db, user_ids: list) -> None:
    if not user_ids:
        return
    ids = [str(u) for u in user_ids]
    db.rollback()
    db.execute(text("DELETE FROM audit_logs WHERE actor_id = ANY(CAST(:u AS uuid[]))"), {"u": ids})
    db.execute(text("DELETE FROM users WHERE id = ANY(CAST(:u AS uuid[]))"), {"u": ids})
    db.commit()


def _create_user(db, *, role: str = "USER", goal: str = "MEDICAL", allergens=None, conditions=None) -> tuple[User, str]:
    tag = uuid.uuid4().hex[:8]
    u = User(
        email=f"hitl_{tag}@example.com",
        password_hash=hash_password("Pass1234!"),
        role=role,
        full_name="Người Dùng Kiểm Thử",
    )
    db.add(u)
    db.flush()
    prof = db.query(UserProfile).filter(UserProfile.user_id == u.id).one()
    prof.gender = "FEMALE"
    prof.birth_date = date(1994, 4, 15)
    prof.activity_level = 2
    prof.goal = goal
    prof.custom_conditions = conditions or []
    prof.custom_allergens = allergens or []
    prof.ai_local_only = False
    upsert_body_metric(db, u.id, height_cm=160.0, weight_kg=58.0)

    consent.record(db, u.id, "TERMS", True, source="REGISTER")
    consent.record(db, u.id, "HEALTH_DATA", True, source="REGISTER")
    consent.record(db, u.id, "CLOUD_AI", True, source="REGISTER")
    consent.record(db, u.id, "MEDICAL_REVIEW", True, source="REGISTER")
    db.commit()
    db.refresh(u)
    return u, create_access_token(str(u.id), u.token_version)


def _valid_7_days(kcal_per_meal: int = 500) -> dict:
    return {
        "days": [
            {
                "meals": [
                    {"type": "Sáng", "name": f"Cháo thịt băm ngày {i}", "kcal": kcal_per_meal},
                    {"type": "Trưa", "name": f"Cơm gà xào nấm ngày {i}", "kcal": kcal_per_meal + 100},
                    {"type": "Tối", "name": f"Đậu hũ sốt cà ngày {i}", "kcal": kcal_per_meal - 100},
                ],
                "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
            }
            for i in range(1, 8)
        ]
    }


# ---------- Unit tests không cần PostgreSQL ----------

def test_banh_mi_ngu_coc_va_op_la_khong_bi_bao_nham_gan_cho_benh_gout():
    gout_profile = guardrails.GuardProfile(conditions=("Bệnh gout",))

    for safe_dish in (
        "Bánh mì ngũ cốc [100g bánh mì nguyên cám] + Bơ đậu phộng [20g]",
        "Bánh mì trứng ốp la [80g bánh mì nguyên cám, 2 quả trứng gà]",
        "Bánh mì đen [60g]",
    ):
        warnings = guardrails.check_food_text(safe_dish, gout_profile)
        assert not any("gan" in w["message"].lower() for w in warnings), f"Bắt nhầm 'gan' cho {safe_dish}: {warnings}"

    for pate_dish in ("Bánh mì pate sáng", "Bánh mì thịt đầy đủ"):
        warnings = guardrails.check_food_text(pate_dish, gout_profile)
        assert any("gan" in w["message"].lower() for w in warnings), f"Cần cảnh báo 'gan' cho {pate_dish}"


def test_compute_plan_meta_phan_loai_nguong_30_phan_tram():
    day_fish = {
        "meals": [
            {"type": "Sáng", "name": "Bún chả cá", "kcal": 500},
            {"type": "Trưa", "name": "Cơm cá hồi nướng", "kcal": 600},
            {"type": "Tối", "name": "Cháo cá lóc", "kcal": 500},
        ],
        "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
    }
    day_plain = {
        "meals": [
            {"type": "Sáng", "name": "Xôi đậu xanh", "kcal": 500},
            {"type": "Trưa", "name": "Cơm trắng + Gà nướng", "kcal": 600},
            {"type": "Tối", "name": "Đậu hũ hấp", "kcal": 500},
        ],
        "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
    }

    # 3/21 = 14% (< 27% -> BELOW)
    meta_low = food_preferences.compute_plan_meta([day_fish] * 1 + [day_plain] * 6, active_food_prefs=["FISH"])
    assert meta_low["preference_ratio_pct"] == 14
    assert meta_low["preference_status"] == "BELOW"
    assert "Thấp hơn ~30%" in (meta_low["preference_short_note"] or "")

    # 6/21 = 29% (27%..35% -> ON_TARGET)
    meta_ok = food_preferences.compute_plan_meta([day_fish] * 2 + [day_plain] * 5, active_food_prefs=["FISH"])
    assert meta_ok["preference_ratio_pct"] == 29
    assert meta_ok["preference_status"] == "ON_TARGET"
    assert "Đạt mục tiêu ~30%" in (meta_ok["preference_short_note"] or "")

    # 12/21 = 57% (> 35% -> ABOVE)
    meta_high = food_preferences.compute_plan_meta([day_fish] * 4 + [day_plain] * 3, active_food_prefs=["FISH"])
    assert meta_high["preference_ratio_pct"] == 57
    assert meta_high["preference_status"] == "ABOVE"
    assert "Cao hơn ~30%" in (meta_high["preference_short_note"] or "")

    # Không chọn sở thích -> NONE
    meta_none = food_preferences.compute_plan_meta([day_plain] * 7, active_food_prefs=[])
    assert meta_none["preference_status"] == "NONE"
    assert meta_none["preference_short_note"] is None


# ---------- Integration test luồng HITL 2 cấp cần PostgreSQL ----------

@pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL chạy")
def test_hitl_hai_cap_need_more_info_duyet_sua_kiem_tra_va_kich_hoat(monkeypatch):
    _ensure_auth_schema()
    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: _valid_7_days(kcal_per_meal=500)["days"])
    monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)

    db = SessionLocal()
    u, tok_u = _create_user(
        db,
        goal="MEDICAL",
        allergens=[{"name": "Đậu phộng", "severity": "SEVERE"}],
    )
    exp, tok_e = _create_user(db, role="EXPERT", goal="MAINTAIN")
    try:
        client = TestClient(app)
        hu = {"Authorization": f"Bearer {tok_u}"}
        he = {"Authorization": f"Bearer {tok_e}"}

        # 1. User gửi hồ sơ duyệt cấp 1
        r_sub = client.post(
            "/api/v1/plans/medical-reviews",
            headers=hu,
            json={"user_submitted": {"note": "Mới xét nghiệm tuần trước"}},
        )
        assert r_sub.status_code == 200, r_sub.text
        rev_id = r_sub.json()["id"]

        # 2. Chuyên viên chọn NEED_MORE_INFO nhưng thiếu nhận xét -> 422
        assert client.patch(
            f"/api/v1/expert/medical-reviews/{rev_id}/decide",
            headers=he,
            json={"decision": "NEED_MORE_INFO", "reviewer_note": "  "},
        ).status_code == 422

        # Chọn NEED_MORE_INFO kèm yêu cầu bổ sung -> user bị chặn với MEDICAL_NEED_MORE_INFO
        r_need = client.patch(
            f"/api/v1/expert/medical-reviews/{rev_id}/decide",
            headers=he,
            json={"decision": "NEED_MORE_INFO", "reviewer_note": "Cần ghi rõ chỉ số đường huyết đói."},
        )
        assert r_need.status_code == 200, r_need.text
        assert r_need.json()["status"] == "NEED_MORE_INFO"

        st_blocked = client.get("/api/v1/plans/medical-status", headers=hu).json()
        assert st_blocked["access"]["can_generate"] is False
        assert st_blocked["access"]["reason_code"] == "MEDICAL_NEED_MORE_INFO"

        # 3. User gửi bổ sung hồ sơ -> quay lại PENDING (trigger RESUBMIT) -> Chuyên viên duyệt APPROVED
        r_resub = client.post(
            "/api/v1/plans/medical-reviews",
            headers=hu,
            json={"user_submitted": {"note": "Đường huyết đói 6.8 mmol/L"}},
        )
        assert r_resub.status_code == 200, r_resub.text
        rev2_id = r_resub.json()["id"]
        assert r_resub.json()["trigger_type"] == "RESUBMIT"

        r_app1 = client.patch(
            f"/api/v1/expert/medical-reviews/{rev2_id}/decide",
            headers=he,
            json={"documents_verified": True, "decision": "APPROVED", "approved_kcal_target": 1600, "guideline_notes": "Giảm tinh bột nhanh"},
        )
        assert r_app1.status_code == 200, r_app1.text

        # 4. User bấm tạo lộ trình -> AI tạo lộ trình nháp PENDING_EXPERT_REVIEW (CHƯA kích hoạt ACTIVE)
        r_gen = client.post(
            "/api/v1/plans/generate",
            headers=hu,
            json={"height_cm": 160, "weight_kg": 58, "duration_months": 3, "checkin_count": 6},
        )
        assert r_gen.status_code == 202, r_gen.text
        job_id = r_gen.json()["job_id"]
        st_job = {}
        for _ in range(60):
            st_job = client.get(f"/api/v1/plans/generate/{job_id}", headers=hu).json()
            if st_job["status"] in ("DONE", "FAILED"):
                break
            threading.Event().wait(0.05)
        assert st_job["status"] == "DONE", st_job
        assert st_job["plan_status"] == "PENDING_EXPERT_REVIEW"
        draft_id = st_job["plan_id"]

        # User chưa thấy plan ACTIVE, nhưng /plans/medical-status báo có pending_expert_plan
        assert client.get("/api/v1/plans/active", headers=hu).json()["pending_review"] is True
        med_st = client.get("/api/v1/plans/medical-status", headers=hu).json()
        assert med_st["pending_expert_plan"]["id"] == draft_id

        # 5. Chuyên viên xem danh sách & chi tiết cấp 2
        r_queue = client.get("/api/v1/expert/plan-reviews?status=PENDING_EXPERT_REVIEW", headers=he)
        assert r_queue.status_code == 200, r_queue.text
        assert any(p["id"] == draft_id for p in r_queue.json())

        r_det = client.get(f"/api/v1/expert/plan-reviews/{draft_id}", headers=he)
        assert r_det.status_code == 200, r_det.text
        det = r_det.json()
        assert det["validation"]["ok"] is True

        # 6. Chuyên viên sửa nhầm món chứa dị nguyên "Bơ đậu phộng" -> Backend kiểm tra lại báo validation.ok=False & chặn Approve (422)
        bad_days = list(det["content"]["days"])
        bad_days[0]["meals"][0]["name"] = "Bánh mì bơ đậu phộng"
        r_bad_edit = client.put(
            f"/api/v1/expert/plan-reviews/{draft_id}",
            headers=he,
            json={
                "daily_kcal_target": 1600,
                "days": bad_days,
                "expert_review_note": "Thử thay bữa sáng",
            },
        )
        assert r_bad_edit.status_code == 200, r_bad_edit.text
        assert r_bad_edit.json()["validation"]["ok"] is False

        r_bad_approve = client.post(
            f"/api/v1/expert/plan-reviews/{draft_id}/approve",
            headers=he,
            json={},
        )
        assert r_bad_approve.status_code == 422

        # 7. Chuyên viên sửa lại món an toàn -> validation.ok=True -> Approve thành công -> ACTIVE & mở Check-in!
        good_days = list(r_bad_edit.json()["content"]["days"])
        good_days[0]["meals"][0]["name"] = "Cháo yến mạch thịt nạc băm"
        r_good_edit = client.put(
            f"/api/v1/expert/plan-reviews/{draft_id}",
            headers=he,
            json={
                "daily_kcal_target": 1600,
                "days": good_days,
                "expert_review_note": "Đã thay bữa sáng ngày 1 nhẹ bụng hơn.",
            },
        )
        assert r_good_edit.status_code == 200, r_good_edit.text
        assert r_good_edit.json()["validation"]["ok"] is True
        assert r_good_edit.json()["expert_edited"] is True

        r_ok_approve = client.post(
            f"/api/v1/expert/plan-reviews/{draft_id}/approve",
            headers=he,
            json={"expert_review_note": "Đã kiểm tra an toàn và phê duyệt kích hoạt."},
        )
        assert r_ok_approve.status_code == 200, r_ok_approve.text
        assert r_ok_approve.json()["status"] == "ACTIVE"

        # 8. User tải /plans/active -> thấy lộ trình đã chỉnh sửa + badge expert_reviewed + check-in series 6 đợt
        r_active = client.get("/api/v1/plans/active", headers=hu)
        assert r_active.status_code == 200, r_active.text
        active_data = r_active.json()
        assert active_data["blocked"] is False
        assert active_data["expert_reviewed"] is True
        assert active_data["expert_edited"] is True
        assert active_data["content"]["days"][0]["meals"][0]["name"] == "Cháo yến mạch thịt nạc băm"
        assert active_data["program"]["total_periods"] == 6

        db.expire_all()
        assert db.query(PlanCheckin).filter(PlanCheckin.user_id == u.id, PlanCheckin.status == "OPEN").count() == 1
        assert db.query(NutritionPlan).filter(NutritionPlan.id == uuid.UUID(draft_id)).one().status == "ACTIVE"
    finally:
        _cleanup_users(db, [u.id, exp.id])
        db.close()
