"""Duyệt đổi thời lượng: giữ nguyên ngày đã qua, tính lại calo và thay phần còn lại trên chính lộ trình."""
import copy
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.services import plan_progress, plan_remaining
from tests.test_plan_progress import _create_program, _progress_schema_up

pytestmark = pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL đã áp dụng migration 27")


def test_calo_phan_con_lai_theo_toc_do_can_dat():
    # 2 kg trong 4 tuần = 0,5 kg/tuần -> thâm hụt 550 kcal
    assert plan_remaining.pace_delta("LOSE_WEIGHT", 70, 68, 4) == -550
    # Quá gấp hoặc quá thong thả đều bị kẹp trong khoảng an toàn
    assert plan_remaining.pace_delta("LOSE_WEIGHT", 75, 65, 4) == -750
    assert plan_remaining.pace_delta("LOSE_WEIGHT", 66, 65, 20) == -250
    assert plan_remaining.pace_delta("GAIN_WEIGHT", 60, 61, 4) == 275
    assert plan_remaining.pace_delta("GAIN_WEIGHT", 60, 70, 4) == 500


def _fake_content(program_days, **_):
    day = {
        "meals": [
            {"type": "Sáng", "name": "Món mới sáng", "kcal": 500},
            {"type": "Trưa", "name": "Món mới trưa", "kcal": 600},
            {"type": "Tối", "name": "Món mới tối", "kcal": 500},
        ],
        "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 180},
    }
    return {"schedule_version": 1, "days": [copy.deepcopy(day) for _ in range(program_days)], "meta": {}}


@pytest.fixture
def running():
    """Đã chạy 7 ngày của chương trình 4 tuần, xin đổi còn 2 tuần."""
    from app.models import PlanCheckinSeries, PlanDailyProgress

    db = SessionLocal()
    start = plan_progress.today_vn() - timedelta(days=7)
    user, plan, checkin = _create_program(db, started_at=start)
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()
    series.goal = plan.goal = "LOSE_WEIGHT"
    series.start_weight_kg, series.target_weight_kg, series.goal_weeks = 70, 67, 4
    series.change_status, series.requested_weeks = "PENDING", 2
    series.requested_weight_kg, series.requested_risk_level = 68, "GREEN"
    db.add(PlanDailyProgress(
        user_id=user.id, series_id=series.id, checkin_id=checkin.id, plan_id=plan.id,
        progress_date=start, template_day_index=0, checked_items=["meal:0"], status="IN_PROGRESS",
    ))
    db.commit()
    yield db, user, plan, series, start
    db.rollback()
    db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(user.id)})
    db.commit()
    db.close()


def _approve(db, series):
    from app.services import plan_change

    plan_change.approve(series, None, "ok", today=plan_progress.today_vn(), db=db)
    db.commit()


def test_duyet_cap_nhat_chinh_lo_trinh_va_tinh_lai_calo(running):
    from app.models import NutritionPlan, PlanDailyProgress

    db, user, plan, series, start = running
    plan_id, old_kcal = plan.id, plan.daily_kcal_target

    _approve(db, series)

    db.refresh(plan)
    today = plan_progress.today_vn()
    assert db.query(NutritionPlan).filter(NutritionPlan.user_id == user.id).count() == 1
    assert plan.id == plan_id and plan.status == "ACTIVE"
    assert plan.end_date == series.planned_end_date == today + timedelta(days=13)
    assert plan.daily_kcal_target != old_kcal
    assert user.profile.daily_calorie_target == plan.daily_kcal_target
    assert plan.content["schedule_version"] == 1
    assert len(plan.content["days"]) == (plan.end_date - plan.start_date).days + 1 == 21
    change = plan.content["meta"]["duration_change"]
    assert change["status"] == "UPDATING"
    assert change["from_date"] == today.isoformat()
    assert change["kcal_before"] == old_kcal and change["kcal_after"] == plan.daily_kcal_target
    assert db.query(PlanDailyProgress).filter(PlanDailyProgress.series_id == series.id).count() == 1


def test_sinh_lai_chi_thay_phan_tuong_lai(running, monkeypatch):
    from app.services import plan_generator

    db, user, plan, series, start = running
    monkeypatch.setattr(plan_generator, "generate_program_content", _fake_content)
    _approve(db, series)

    plan_remaining.regenerate(series.id)

    db.refresh(plan)
    names = [day["meals"][0]["name"] for day in plan.content["days"]]
    assert names[:7] == ["Phở bò"] * 7
    assert names[7:] == ["Món mới sáng"] * 14
    assert plan.content["meta"]["duration_change"]["status"] == "APPLIED"


def test_hom_nay_da_ghi_nhan_thi_thay_tu_ngay_mai(running):
    from app.models import PlanCheckin, PlanDailyProgress

    db, user, plan, series, start = running
    today = plan_progress.today_vn()
    checkin = db.query(PlanCheckin).filter(PlanCheckin.series_id == series.id).one()
    db.add(PlanDailyProgress(
        user_id=user.id, series_id=series.id, checkin_id=checkin.id, plan_id=plan.id,
        progress_date=today, template_day_index=0, checked_items=["meal:0"], status="IN_PROGRESS",
    ))
    db.commit()

    _approve(db, series)

    db.refresh(plan)
    assert plan.content["meta"]["duration_change"]["from_date"] == (today + timedelta(days=1)).isoformat()


def test_sinh_loi_van_giu_thuc_don_cu(running, monkeypatch):
    from app.services import plan_generator

    db, user, plan, series, start = running

    def boom(**_):
        raise ValueError("không có món an toàn")

    monkeypatch.setattr(plan_generator, "generate_program_content", boom)
    _approve(db, series)

    plan_remaining.regenerate(series.id)

    db.refresh(plan)
    assert plan.content["days"][-1]["meals"][0]["name"] == "Phở bò"
    assert plan.content["meta"]["duration_change"]["status"] == "FAILED"


def test_chuong_trinh_y_te_giu_thuc_don_da_duyet(running):
    db, user, plan, series, start = running
    series.goal = plan.goal = "MEDICAL"
    series.target_weight_kg = 67
    kcal = plan.daily_kcal_target
    db.commit()

    _approve(db, series)

    db.refresh(plan)
    assert plan.daily_kcal_target == kcal
    assert "duration_change" not in (plan.content.get("meta") or {})
    assert len(plan.content["days"]) == 21


def test_api_expert_duyet_thi_chay_sinh_lai(running, monkeypatch):
    from fastapi.testclient import TestClient
    from app.deps import get_current_user
    from app.main import app
    from app.models import User

    db, user, plan, series, start = running
    calls = []
    monkeypatch.setattr(plan_remaining, "regenerate", lambda series_id: calls.append(series_id))
    expert = User(email=f"expert-{uuid.uuid4().hex[:8]}@test.local", password_hash="x", role="EXPERT")
    db.add(expert)
    db.commit()
    db.refresh(expert)
    app.dependency_overrides[get_current_user] = lambda: expert
    try:
        client = TestClient(app)
        [row] = [r for r in client.get("/api/v1/expert/duration-requests").json() if r["series_id"] == str(series.id)]
        assert row["current_kcal_target"] == plan.daily_kcal_target
        assert row["proposed_kcal_target"] != row["current_kcal_target"]
        res = client.post(f"/api/v1/expert/duration-requests/{series.id}/approve", json={"note": "ok"})
        assert res.status_code == 200
        assert calls == [series.id]
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        db.execute(text("DELETE FROM audit_logs WHERE actor_id = :uid"), {"uid": str(expert.id)})
        db.execute(text("UPDATE plan_checkin_series SET change_reviewed_by = NULL WHERE change_reviewed_by = :uid"), {"uid": str(expert.id)})
        db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(expert.id)})
        db.commit()
