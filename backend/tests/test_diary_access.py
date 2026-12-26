"""Chưa có lộ trình hoặc lộ trình bị khóa thì không được lưu kcal nạp và tiêu hao."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app
from app.models import ActivityLog, Food, MealLog
from app.security import create_access_token
from app.services import plan_access
from test_plan_progress import _create_program, _progress_schema_up


pytestmark = pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL QA")
client = TestClient(app)
MON_QA = "Món QA chốt nhật ký"


@pytest.fixture
def program():
    with SessionLocal() as db:
        user, plan, _ = _create_program(db)
        headers = {"Authorization": f"Bearer {create_access_token(str(user.id))}"}
        try:
            yield db, user, plan, headers
        finally:
            db.rollback()
            db.execute(text("DELETE FROM users WHERE id=:uid"), {"uid": str(user.id)})
            db.query(Food).filter(Food.name == MON_QA).delete()
            db.commit()


def _cac_lan_ghi(headers):
    """Mọi đường người dùng ghi kcal vào nhật ký."""
    meal = {"food_name": MON_QA, "calories_kcal": 200, "meal_type": "SNACK"}
    scan = {"food_name": MON_QA, "calories_kcal": 200, "meal_type": "SNACK", "log_date": str(date.today())}
    activity = {"exercise_name": "Đi bộ QA", "duration_min": 10, "calories_burned": 40}
    return [
        client.post("/api/v1/tracking/meals", json=meal, headers=headers),
        client.post("/api/v1/tracking/activities", json=activity, headers=headers),
        client.post("/api/v1/tracking/daily-activity", json={"steps": 500}, headers=headers),
        client.patch("/api/v1/tracking/meals/1/ingredients",
                     json={"components": [{"name": "cơm trắng", "grams": 100}]}, headers=headers),
        client.post("/api/v1/vision/log-meal", json=scan, headers=headers),
        client.post("/api/v1/training/complete", headers=headers),
    ]


def _khong_co_gi_duoc_luu(db, user):
    db.expire_all()
    assert db.query(MealLog).filter(MealLog.user_id == user.id).count() == 0
    assert db.query(ActivityLog).filter(ActivityLog.user_id == user.id).count() == 0


@pytest.mark.parametrize("status,code", [
    (None, "PLAN_REQUIRED"),
    ("COMPLETED", "PLAN_REQUIRED"),
    ("PENDING_EXPERT_REVIEW", "PLAN_PENDING_REVIEW"),
])
def test_chua_co_lo_trinh_dang_chay_thi_chan_moi_duong_ghi(program, status, code):
    db, user, plan, headers = program
    if status is None:
        db.delete(plan)
    else:
        plan.status = status
    db.commit()
    for response in _cac_lan_ghi(headers):
        assert response.status_code == 403, response.text
        assert response.json()["detail"]["code"] == code, response.text
        assert "lộ trình" in response.json()["detail"]["message"].lower()
    _khong_co_gi_duoc_luu(db, user)


def test_lo_trinh_bi_khoa_thi_chan_va_noi_ro_ly_do(program, monkeypatch):
    db, user, _, headers = program
    monkeypatch.setattr(plan_access, "get_plan_access", lambda *a, **k: {
        "can_generate": False, "can_use_current_plan": False,
        "reason_code": "MEDICAL_REVIEW_PENDING", "message": "Hồ sơ đang chờ chuyên gia.",
    })
    for response in _cac_lan_ghi(headers):
        assert response.status_code == 403, response.text
        detail = response.json()["detail"]
        assert detail["code"] == "PLAN_LOCKED"
        assert detail["reason"] == "Hồ sơ đang chờ chuyên gia."
    _khong_co_gi_duoc_luu(db, user)


def test_lo_trinh_dang_chay_thi_van_ghi_binh_thuong(program):
    _, _, _, headers = program
    meal = {"food_name": MON_QA, "calories_kcal": 200, "meal_type": "SNACK"}
    response = client.post("/api/v1/tracking/meals", json=meal, headers=headers)
    assert response.status_code == 200, response.text
