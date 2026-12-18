"""Quét ảnh: lưu khẩu phần đã sửa đúng bữa, đúng lộ trình và không cộng trùng."""
from copy import deepcopy
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal
from app.main import app
from app.models import Food, MealLog, NutritionPlan, PlanDailyProgress, VisionFeedback
from app.security import create_access_token
from app.services import portion
from app.services.plan_checkin import start_new_series
from app.services.plan_progress import save_progress
from test_plan_progress import _create_program, _progress_schema_up


pytestmark = pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL QA")
client = TestClient(app)


@pytest.fixture
def scanned_program():
    with SessionLocal() as db:
        user, plan, checkin = _create_program(db)
        predicted = portion.build_components([
            {"name": "Cơm trắng", "grams": 200}, {"name": "Thịt bò", "grams": 100},
        ])
        scan = VisionFeedback(user_id=user.id, food_name=f"Cơm QA {user.id}",
                              predicted_kcal=portion.totals(predicted)["energy_kcal"],
                              predicted_components=predicted, few_shot_ids=[])
        db.add(scan); db.commit()
        payload = {
            "food_name": scan.food_name, "calories_kcal": 1, "quantity": 5,
            "scan_id": str(scan.id), "meal_type": "LUNCH", "log_date": str(date.today()),
            # Bỏ thịt bò, giảm cơm còn 100 g; không dùng kcal giả mà client gửi.
            "components": [{"name": "Cơm trắng", "grams": 100, "fct_code": "1004"}],
        }
        headers = {"Authorization": f"Bearer {create_access_token(str(user.id))}"}
        try:
            yield db, user, plan, checkin, scan, payload, headers
        finally:
            db.rollback()
            db.execute(text("DELETE FROM users WHERE id=:uid"), {"uid": str(user.id)})
            db.query(Food).filter(Food.name == payload["food_name"]).delete()
            db.commit()


@pytest.mark.parametrize("meal_type,slot", [
    ("BREAKFAST", 0), ("LUNCH", 1), ("DINNER", 2), ("SNACK", None),
])
def test_bo_thanh_phan_va_chon_bua_khong_cong_trung(scanned_program, meal_type, slot):
    db, user, plan, checkin, scan, payload, headers = scanned_program
    if slot is not None:
        save_progress(db, user, plan.id, date.today(), [f"meal:{slot}"], today=date.today())
        db.commit()
    response = client.post("/api/v1/vision/log-meal", json={**payload, "meal_type": meal_type}, headers=headers)
    assert response.status_code == 200, response.text
    expected = portion.totals(portion.recalculate(payload["components"], scan.predicted_components))["energy_kcal"]
    assert response.json()["added_calories"] == pytest.approx(expected)
    if slot is not None:
        assert response.json()["plan_synced"]["item_key"] == f"meal:{slot}"
    else:
        assert response.json()["plan_synced"] is None
    db.expire_all()
    logs = db.query(MealLog).filter(MealLog.user_id == user.id).all()
    assert len(logs) == 1 and logs[0].source_type == "VISION"
    assert logs[0].meal_type == meal_type and float(logs[0].quantity) == 1
    assert float(logs[0].calories_kcal) == pytest.approx(expected)
    assert [c["name"] for c in logs[0].components] == ["Cơm trắng"]
    if slot is not None:
        progress = db.query(PlanDailyProgress).filter(PlanDailyProgress.user_id == user.id).one()
        assert progress.checked_items == [f"meal:{slot}"]
        assert logs[0].source_progress_id == progress.id
    else:
        from app.services.plan_snacks import view
        assert view(db, user, plan.id, date.today())["logged"][0]["kcal"] == pytest.approx(expected)
    assert db.get(VisionFeedback, scan.id).status == "CORRECTED"
    duplicate = client.post("/api/v1/vision/log-meal", json=payload, headers=headers)
    assert duplicate.status_code == 409


def test_bua_phu_khi_ky_da_khoa_van_luu_nhat_ky(scanned_program):
    db, user, plan, checkin, scan, payload, headers = scanned_program
    checkin.status = "COMPLETED"; db.commit()
    response = client.post("/api/v1/vision/log-meal", json={**payload, "meal_type": "SNACK"}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["plan_synced"] is None
    db.expire_all()
    assert db.query(MealLog).filter(MealLog.user_id == user.id).count() == 1
    assert db.query(PlanDailyProgress).filter(PlanDailyProgress.user_id == user.id).count() == 0


def test_scan_id_khong_duoc_bo_qua_thanh_phan_de_luu_lai(scanned_program):
    db, user, plan, checkin, scan, payload, headers = scanned_program
    missing = {k: v for k, v in payload.items() if k != "components"}
    response = client.post("/api/v1/vision/log-meal", json=missing, headers=headers)
    assert response.status_code == 422
    assert db.query(MealLog).filter(MealLog.user_id == user.id).count() == 0


def test_mat_scan_id_van_luu_thanh_phan_tra_bang(scanned_program):
    db, user, plan, checkin, scan, payload, headers = scanned_program
    missing_id = {k: v for k, v in payload.items() if k != "scan_id"}
    response = client.post("/api/v1/vision/log-meal", json=missing_id, headers=headers)
    assert response.status_code == 200, response.text
    db.expire_all()
    log = db.query(MealLog).filter(MealLog.user_id == user.id).one()
    assert log.components and log.components[0]["name"] == "Cơm trắng"
    assert float(log.calories_kcal) == pytest.approx(122.5, abs=0.1)


def test_quan_he_voi_lo_trinh_moi_sau_khi_doi_cung_ngay(scanned_program):
    db, user, old_plan, old_checkin, scan, payload, headers = scanned_program
    old_plan.status = "COMPLETED"
    db.flush()
    new_plan = NutritionPlan(user_id=user.id, version=2, start_date=date.today(), end_date=date.today(),
                             daily_kcal_target=2000, goal="MAINTAIN", status="ACTIVE",
                             content=deepcopy(old_plan.content))
    db.add(new_plan); db.flush()
    new_checkin = start_new_series(db, user, new_plan, today=date.today(), duration_months=1)
    db.commit()
    response = client.post("/api/v1/vision/log-meal", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["plan_synced"]["plan_id"] == str(new_plan.id)
    db.expire_all()
    row = db.query(PlanDailyProgress).filter(PlanDailyProgress.user_id == user.id).one()
    assert row.plan_id == new_plan.id and row.checkin_id == new_checkin.id
    assert db.get(type(old_checkin), old_checkin.id).status == "CANCELLED"
