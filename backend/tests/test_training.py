"""Luyện tập nâng cao: tạo lịch 3-7 buổi, lọc bài theo bệnh nền, ghi vào Nhật ký."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import training
from test_chat_flags import ctx, pytestmark  # noqa: F401

BASE = {"forms": ["weight"], "priority_groups": ["legs"], "level": "intermediate",
        "days_per_week": 4, "equipment": "gym"}


pytestmark = pytest.mark.usefixtures("bo_qua_chan_nhat_ky")


def _moves(week):
    return [m for day in week for m in day["exercises"]]


def test_so_buoi_va_nhom_uu_tien():
    for days in range(3, 8):
        week = training.build_week({**BASE, "days_per_week": days}, "LOSE_WEIGHT", set(), 70)
        assert len(week) == days and all(len(d["exercises"]) >= 4 and d["kcal"] > 0 for d in week), days
    assert any(m["sets"][-1]["rir"] == 0 for m in _moves(week)), "người khỏe được tập đến failure"


def test_khong_dung_cu_thi_khong_co_bai_ta():
    week = training.build_week({**BASE, "forms": ["calisthenics"], "equipment": "none"}, "MAINTAIN", set(), 70)
    assert all(training.exercise_data(m)["equipment"] == "none" for m in _moves(week))


def test_tang_huyet_ap_va_khop_bo_bai_rui_ro_va_khong_failure():
    risks = training.risks_from(["Tăng huyết áp", "Thoái hóa khớp gối"])
    assert risks == {"heart", "joint"}
    week = training.build_week({**BASE, "forms": ["weight", "cardio"], "days_per_week": 7}, "LOSE_WEIGHT", risks, 70)
    assert len(week) == 5
    for move in _moves(week):
        assert not (training.exercise_data(move)["avoid"] & risks), move["id"]
        assert all(s["rir"] != 0 for s in move["sets"])


def test_bat_tap_ghi_hiep_hoan_thanh_vao_nhat_ky_roi_tat(ctx, monkeypatch):
    from datetime import datetime, time, timedelta
    from app.routers import training as training_api
    from app.services import plan_progress
    # Fixture có bệnh nền: lịch có thể giảm còn 5 buổi. Cố định thứ Hai để kiểm tra ghi hiệp,
    # không phụ thuộc hôm chạy test có rơi vào ngày nghỉ hay không.
    current = plan_progress.today_vn()
    monday = current - timedelta(days=current.weekday())
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            value = datetime.combine(monday, time(12), training_api._VN)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)
    monkeypatch.setattr(training_api, 'datetime', FixedDateTime)
    h = {"Authorization": f"Bearer {ctx['tok1']}"}
    client = TestClient(app)
    assert client.get("/api/v1/training", headers=h).json()["active"] is False
    r = client.put("/api/v1/training", headers=h, json={**BASE, "days_per_week": 7})
    assert r.status_code == 200, r.text
    today = r.json()["today"]
    assert today, "thứ Hai trong lịch phải có bài"
    assert client.post("/api/v1/training/complete", headers=h).status_code == 422  # chưa tập hiệp nào
    first = today["exercises"][0]
    r = client.put("/api/v1/training/progress", headers=h, json={"exercise_id": first["id"], "sets_done": 99})
    assert r.json()["done"][first["id"]] == len(first["sets"])
    done = client.post("/api/v1/training/complete", headers=h)
    assert done.status_code == 200 and done.json()["completed_today"] is False
    for move in today["exercises"]:
        assert client.put("/api/v1/training/progress", headers=h, json={"exercise_id": move["id"], "sets_done": len(move["sets"])}).status_code == 200
    done = client.post("/api/v1/training/complete", headers=h)
    assert done.status_code == 200 and done.json()["completed_today"] is True
    assert client.post("/api/v1/training/complete", headers=h).status_code == 409
    names = [a for a in client.get(f"/api/v1/tracking/activities?d={monday.isoformat()}", headers=h).json()]
    assert len(names) == 1 and names[0]["calories_burned"] >= 0
    assert client.delete("/api/v1/training", headers=h).status_code == 204
    assert client.get("/api/v1/training", headers=h).json()["active"] is False
    assert client.put("/api/v1/training", headers=h, json={**BASE, "days_per_week": 9}).status_code == 422
