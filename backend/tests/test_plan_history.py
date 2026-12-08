"""Lịch sử lộ trình: danh sách mọi chương trình đã tạo và xem lại từng ngày (chỉ đọc)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.deps import get_current_user
from app.main import app
from tests.test_plan_progress import _create_program, _progress_schema_up

pytestmark = pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL đã áp dụng migration 27")


@pytest.fixture
def client_for():
    def _make(user):
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app)
    yield _make
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def program():
    """Chương trình bắt đầu 3 ngày trước, ngày đầu đã hoàn thành."""
    from app.models import PlanDailyProgress

    db = SessionLocal()
    start = date.today() - timedelta(days=3)
    user, plan, checkin = _create_program(db, started_at=start)
    db.add(PlanDailyProgress(
        user_id=user.id, series_id=checkin.series_id, checkin_id=checkin.id, plan_id=plan.id,
        progress_date=start, template_day_index=0,
        checked_items=["meal:0", "meal:1", "meal:2", "exercise"], status="COMPLETED",
    ))
    db.commit()
    db.refresh(user)
    yield db, user, plan, checkin, start
    db.rollback()
    db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(user.id)})
    db.commit()
    db.close()


def _series(db, checkin):
    from app.models import PlanCheckinSeries
    return db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == checkin.series_id).one()


def test_lich_su_chuong_trinh_dang_chay(program, client_for):
    db, user, plan, checkin, start = program

    res = client_for(user).get("/api/v1/plans/history")

    assert res.status_code == 200
    [item] = res.json()
    assert item["id"] == str(checkin.series_id)
    assert item["goal"] == str(plan.goal)
    assert item["status"] == "ACTIVE"
    assert item["result"] == "IN_PROGRESS"
    assert item["start_date"] == start.isoformat()
    assert item["duration_days"] == 28
    assert item["completed_days"] == 1
    assert item["completion_pct"] == 4
    assert item["created_at"]


@pytest.mark.parametrize(("final_weight", "expected"), [(64.5, "ACHIEVED"), (69, "NOT_ACHIEVED")])
def test_lich_su_ket_qua_theo_can_nang_cuoi(program, client_for, final_weight, expected):
    db, user, plan, checkin, _ = program
    series = _series(db, checkin)
    series.goal = "LOSE_WEIGHT"
    series.status = "COMPLETED"
    series.start_weight_kg = 70
    series.target_weight_kg = 65
    series.final_weight_kg = final_weight
    db.commit()
    db.refresh(user)

    [item] = client_for(user).get("/api/v1/plans/history").json()

    assert item["status"] == "COMPLETED"
    assert item["result"] == expected
    assert item["final_weight_kg"] == final_weight


def test_lich_su_chuong_trinh_bi_huy_moi_nhat_dung_truoc(program, client_for):
    from app.services.plan_checkin import start_new_series

    db, user, plan, checkin, _ = program
    new_checkin = start_new_series(db, user, plan, duration_months=1)
    db.commit()
    db.refresh(user)

    items = client_for(user).get("/api/v1/plans/history").json()

    assert [i["id"] for i in items] == [str(new_checkin.series_id), str(checkin.series_id)]
    assert [i["status"] for i in items] == ["ACTIVE", "CANCELLED"]
    assert items[1]["result"] == "UNRATED"


def test_chi_tiet_tra_ve_tung_ngay_an_va_tap(program, client_for):
    db, user, plan, checkin, start = program

    res = client_for(user).get(f"/api/v1/plans/history/{checkin.series_id}")

    assert res.status_code == 200
    body = res.json()
    assert body["id"] == str(checkin.series_id)
    days = body["days"]
    assert len(days) == 28
    assert days[0]["date"] == start.isoformat()
    assert (days[0]["period"], days[-1]["period"]) == (1, 2)
    assert days[0]["status"] == "COMPLETED"
    assert days[0]["checked_items"] == ["meal:0", "meal:1", "meal:2", "exercise"]
    assert days[0]["meals"] and days[0]["meals"][0]["name"]
    assert "exercise" in days[0]
    assert days[1]["status"] == "MISSED"
    assert days[-1]["status"] == "UPCOMING"


def test_ban_nhap_chua_duyet_khong_lo_noi_dung(program, client_for):
    from app.models import NutritionPlan

    db, user, plan, checkin, _ = program
    draft = NutritionPlan(
        user_id=user.id, version=2, start_date=date.today(), end_date=date.today() + timedelta(days=6),
        daily_kcal_target=1800, goal="MEDICAL", content=plan.content, status="PENDING_EXPERT_REVIEW",
    )
    db.add(draft)
    db.commit()
    db.refresh(user)
    client = client_for(user)

    items = client.get("/api/v1/plans/history").json()
    assert items[0]["id"] == str(draft.id)
    assert items[0]["status"] == "PENDING_EXPERT_REVIEW"
    assert client.get(f"/api/v1/plans/history/{draft.id}").json()["days"] == []


def test_khong_xem_duoc_lich_su_cua_nguoi_khac(program, client_for):
    db, user, plan, checkin, _ = program
    other, _, _ = _create_program(db)
    db.refresh(user)
    try:
        client = client_for(other)
        assert client.get(f"/api/v1/plans/history/{checkin.series_id}").status_code == 404
        assert client.get(f"/api/v1/plans/history/{plan.id}").status_code == 404
        assert str(checkin.series_id) not in [i["id"] for i in client.get("/api/v1/plans/history").json()]
    finally:
        db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(other.id)})
        db.commit()
