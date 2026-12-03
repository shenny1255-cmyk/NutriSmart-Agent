"""Bộ test TDD Pha 2 — Cá nhân hóa thực đơn & vận động, không ăn (food_dislikes), chống lặp 7 ngày."""
from __future__ import annotations

import json
import subprocess
import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import settings
from app.database import SessionLocal, engine
from app.main import _ensure_auth_schema, app
from app.models import (
    Exercise,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    User,
    UserProfile,
)
from app.security import create_access_token, create_pin_verified_token, hash_password
from app.services import consent, guardrails, plan_access, plan_generator, plan_jobs
from app.services.body_metrics import upsert_body_metric


def _db_up() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL đang chạy")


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
    goal: str = "MAINTAIN",
    gender: str = "FEMALE",
    custom_conditions: list | None = None,
    custom_allergens: list | None = None,
    food_preferences: list[str] | None = None,
    food_dislikes: list[str] | None = None,
    exercise_preferences: list[str] | None = None,
) -> tuple[User, str]:
    tag = uuid.uuid4().hex[:8]
    u = User(
        email=f"p2_{tag}@nutrismart.vn",
        password_hash=hash_password("Pass1234!"),
        role="USER",
        full_name="Người dùng Pha 2",
    )
    db.add(u)
    db.flush()
    prof = db.query(UserProfile).filter(UserProfile.user_id == u.id).one()
    prof.gender = gender
    prof.birth_date = date(1995, 4, 15)
    prof.activity_level = 2
    prof.goal = goal
    prof.daily_calorie_target = 1600
    prof.custom_conditions = custom_conditions or []
    prof.custom_allergens = custom_allergens or []
    prof.food_preferences = food_preferences or []
    prof.food_dislikes = food_dislikes or []
    prof.exercise_preferences = exercise_preferences or []
    upsert_body_metric(db, u.id, height_cm=160.0, weight_kg=56.0)
    consent.record(db, u.id, "TERMS", True, source="REGISTER")
    consent.record(db, u.id, "HEALTH_DATA", True, source="REGISTER")
    consent.record(db, u.id, "CLOUD_AI", True, source="REGISTER")
    db.commit()
    db.refresh(u)
    return u, create_access_token(str(u.id), u.token_version)


def _distinct_7_days(kcal: int = 1600) -> list[dict]:
    """7 ngày với các món chính hoàn toàn khác nhau, an toàn, không trùng lặp."""
    k1 = round(kcal * 0.3)
    k2 = round(kcal * 0.4)
    k3 = kcal - k1 - k2
    breakfasts = [
        "Yến mạch sữa hạt [60g yến mạch, 200ml sữa hạt]",
        "Xôi đậu xanh [150g gạo nếp, 40g đậu xanh]",
        "Bánh mì ốp la [80g bánh mì, 2 quả trứng gà]",
        "Cháo gà [200g cháo gạo, 80g ức gà xé]",
        "Phở bò [150g bánh phở, 80g thịt bò nạc]",
        "Bún mọc thịt heo [150g bún, 70g thịt heo]",
        "Khoai lang luộc + Trứng luộc [150g khoai lang, 2 quả trứng]",
    ]
    lunches = [
        "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g cá] + Rau cải luộc [150g]",
        "Cơm trắng [150g] + Ức gà áp chảo [120g ức gà] + Bông cải xanh luộc [150g]",
        "Cơm trắng [150g] + Thịt bò xào cần tây [90g thịt bò, 120g cần tây]",
        "Cơm gạo lứt [150g] + Đậu hũ sốt cà chua [150g đậu hũ] + Cải thìa luộc [150g]",
        "Cơm trắng [150g] + Cá thu sốt cà [120g cá] + Bầu luộc [150g]",
        "Bún thịt nướng [150g bún, 100g thịt heo nạc, rau sống]",
        "Cơm trắng [150g] + Salad ức gà nướng [120g ức gà, 150g rau]",
    ]
    dinners = [
        "Cơm trắng [120g] + Canh bí xanh nấu thịt heo [200ml canh, 60g thịt heo]",
        "Cơm trắng [120g] + Đậu hũ hấp nấm [150g đậu hũ, 60g nấm] + Rau muống luộc [150g]",
        "Miến gà [60g miến dong, 80g ức gà xé, 200ml nước dùng]",
        "Cơm trắng [120g] + Trứng hấp thịt [2 quả trứng gà] + Canh cải xanh [200ml]",
        "Cơm gạo lứt [120g] + Cá lóc kho tiêu [120g cá] + Rau lang luộc [150g]",
        "Cơm trắng [120g] + Gà luộc xé phay [120g thịt gà] + Canh mồng tơi [200ml]",
        "Khoai lang hấp [150g] + Bò áp chảo [90g thịt bò] + Xà lách trộn [120g]",
    ]
    exercises = ["Đi bộ", "Đi bộ nhanh", "Yoga", "Cầu lông", "Tập tạ", "Đi bộ", "Yoga"]
    return [
        {
            "meals": [
                {"type": "Sáng", "name": breakfasts[i], "kcal": k1},
                {"type": "Trưa", "name": lunches[i], "kcal": k2},
                {"type": "Tối", "name": dinners[i], "kcal": k3},
            ],
            "exercise": {"name": exercises[i], "duration_min": 30, "calories_kcal": 120},
        }
        for i in range(7)
    ]


def _register_payload(email: str, *, food_preferences=None, food_dislikes=None) -> dict:
    return {
        "email": email,
        "password": "Password123!",
        "full_name": "Nguyễn Văn Test",
        "pin_token": create_pin_verified_token(email),
        "profile": {
            "gender": "FEMALE",
            "birth_date": "1995-05-10",
            "height_cm": 160.0,
            "weight_kg": 56.0,
            "activity_level": 2,
            "goal": "MAINTAIN",
            "condition_ids": [],
            "allergen_ids": [],
            "custom_conditions": [],
            "custom_allergens": [],
            "food_preferences": food_preferences if food_preferences is not None else [],
            "food_dislikes": food_dislikes if food_dislikes is not None else [],
            "exercise_preferences": [],
            "custom_exercise_preferences": [],
        },
        "consents": {"terms": True, "health_data": True, "cloud_ai": True},
    }


# 1. Validation 422: mã lạ, trùng lặp, vượt tối đa, và cùng mã nằm ở thích + không ăn
def test_schema_validation_422_food_preferences_va_dislikes():
    from app.services.food_preferences import FOOD_PREFERENCE_LABELS, MAX_FOOD_PREFERENCES

    client = TestClient(app)
    db = SessionLocal()
    u, tok = _create_user(db)
    headers = {"Authorization": f"Bearer {tok}"}
    created_emails: list[str] = []
    try:
        all_codes = list(FOOD_PREFERENCE_LABELS.keys())
        assert 15 <= len(all_codes) <= 25

        # Mã lạ ở đăng ký và cập nhật hồ sơ -> 422
        for bad in (["MA_KHONG_TON_TAI"], ["Phở bò tự do"], ["chicken"]):
            r_reg = client.post("/api/v1/auth/register", json=_register_payload(f"bad_{uuid.uuid4().hex[:6]}@gmail.com", food_preferences=bad))
            assert r_reg.status_code == 422
            assert "food_preferences" in r_reg.text
            r_upd = client.put("/api/v1/auth/me", headers=headers, json={"food_dislikes": bad})
            assert r_upd.status_code == 422
            assert "food_dislikes" in r_upd.text

        # Trùng mã trong cùng danh sách -> 422 (không tự lọc ngầm)
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_preferences": ["CHICKEN", "CHICKEN"]}).status_code == 422
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_dislikes": ["PORK", "PORK"]}).status_code == 422

        # Vượt số lượng MAX -> 422
        too_many = all_codes[: MAX_FOOD_PREFERENCES + 1]
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_preferences": too_many}).status_code == 422
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_dislikes": too_many}).status_code == 422

        # Cùng mã vừa thích vừa không ăn -> 422 khi đăng ký và khi cập nhật cùng lúc
        r_ov = client.post(
            "/api/v1/auth/register",
            json=_register_payload(f"ov_{uuid.uuid4().hex[:6]}@gmail.com", food_preferences=["BEEF"], food_dislikes=["BEEF"]),
        )
        assert r_ov.status_code == 422
        assert client.put(
            "/api/v1/auth/me",
            headers=headers,
            json={"food_preferences": ["FISH"], "food_dislikes": ["FISH", "PORK"]},
        ).status_code == 422

        # Lưu food_dislikes trước -> sau đó gửi riêng food_preferences trùng mã đó -> 422
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_dislikes": ["BEEF"]}).status_code == 200
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_preferences": ["BEEF"]}).status_code == 422

        # Đăng ký hợp lệ và GET /auth/me trả đúng
        ok_email = f"ok_{uuid.uuid4().hex[:6]}@gmail.com"
        created_emails.append(ok_email)
        r_ok = client.post(
            "/api/v1/auth/register",
            json=_register_payload(ok_email, food_preferences=["CHICKEN", "FISH"], food_dislikes=["BEEF"]),
        )
        assert r_ok.status_code == 201, r_ok.text
        me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {r_ok.json()['access_token']}"})
        assert me_res.status_code == 200
        assert me_res.json()["profile"]["food_preferences"] == ["CHICKEN", "FISH"]
        assert me_res.json()["profile"]["food_dislikes"] == ["BEEF"]
    finally:
        if created_emails:
            extra_ids = [
                row[0] for row in db.query(User.id).filter(User.email.in_(created_emails)).all()
            ]
            _cleanup_users(db, [u.id, *extra_ids])
        else:
            _cleanup_users(db, [u.id])
        db.close()


# 2. Thích SHRIMP nhưng dị ứng tôm -> loại tôm, có thông báo lý do, không 500
def test_thich_tom_nhung_di_ung_tom_bi_bo_qua_khong_500(monkeypatch):
    db = SessionLocal()
    u, _ = _create_user(
        db,
        custom_allergens=[{"name": "Tôm", "severity": "SEVERE"}],
        food_preferences=["SHRIMP"],
    )
    try:
        # AI trả về món có tôm -> phải bị chặn sửa hoặc fallback không tôm
        bad_days = _distinct_7_days(1600)
        monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: bad_days)
        prof_data = {
            "gender": "FEMALE",
            "goal": "MAINTAIN",
            "conditions": [],
            "allergens": ["Tôm"],
            "food_preferences": ["SHRIMP"],
            "food_dislikes": [],
            "exercise_preferences": [],
            "weight_kg": 56.0,
        }
        res = plan_generator.generate_content_with_repair(
            profile_data=prof_data,
            target=1600,
            exercises_catalog=[{"name": "Đi bộ", "met": 3.5}],
        )
        # Fallback hoặc kết quả hợp lệ không chứa tôm
        for d in res["days"]:
            for m in d["meals"]:
                assert "tôm" not in m["name"].lower()
        meta = res["meta"]
        assert meta["preference_target"] == 0
        assert any("SHRIMP" in r or "Tôm" in r or "tôm" in r for r in meta["reasons"])
    finally:
        _cleanup_users(db, [u.id])
        db.close()


# 3. AI trả món thuộc food_dislikes -> sửa đúng ngày lỗi 1 lần; vẫn lỗi -> fallback; hết món tránh -> vẫn lưu với lý do
def test_food_dislikes_sua_ngay_loi_fallback_va_het_lua_chon(monkeypatch):
    # Case A: Chỉ ngày 2 vi phạm food_dislikes=["PORK"] -> gọi _llm_partial_days đúng 1 lần cho [2]
    calls: list[list[int]] = []
    days_with_pork = _distinct_7_days(1600)
    # Đảm bảo chỉ duy nhất ngày 2 có thịt heo (bỏ bún mọc ở ngày 6 và canh bí ở ngày 1 khỏi test case)
    days_with_pork[0]["meals"][2]["name"] = "Cơm trắng [120g] + Cá hấp [120g] + Canh bí xanh [200ml]"
    days_with_pork[5]["meals"][0]["name"] = "Bún bò Huế [150g bún, 80g thịt bò nạc]"
    days_with_pork[5]["meals"][1]["name"] = "Cơm trắng [150g] + Cá kho tộ [120g] + Rau luộc [150g]"
    days_with_pork[1]["meals"][1]["name"] = "Cơm trắng [150g] + Thịt heo kho tiêu [100g thịt heo] + Cải luộc [150g]"

    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: days_with_pork)
    fixed_day2 = {
        "meals": [
            {"type": "Sáng", "name": "Bánh mì trứng [80g bánh mì, 2 quả trứng gà]", "kcal": 480},
            {"type": "Trưa", "name": "Cơm trắng [150g] + Cá hồi áp chảo [120g cá] + Bông cải xanh [150g]", "kcal": 640},
            {"type": "Tối", "name": "Đậu hũ sốt nấm [150g đậu hũ, 60g nấm] + Cơm trắng [120g]", "kcal": 480},
        ],
        "exercise": {"name": "Đi bộ nhanh", "duration_min": 30, "calories_kcal": 120},
    }

    def fake_partial(prompt, day_indices, **kw):
        calls.append(list(day_indices))
        return {idx: fixed_day2 for idx in day_indices}

    monkeypatch.setattr(plan_generator, "_llm_partial_days", fake_partial)
    prof_data = {
        "gender": "FEMALE",
        "goal": "MAINTAIN",
        "conditions": [],
        "allergens": [],
        "food_preferences": [],
        "food_dislikes": ["PORK"],
        "exercise_preferences": [],
        "weight_kg": 56.0,
    }
    res_fixed = plan_generator.generate_content_with_repair(
        profile_data=prof_data, target=1600, exercises_catalog=[{"name": "Đi bộ", "met": 3.5}, {"name": "Đi bộ nhanh", "met": 4.3}]
    )
    assert calls == [[2]]
    assert res_fixed["meta"]["fallback_used"] is False
    assert res_fixed["meta"]["dislike_violations_fixed"] >= 1
    assert "thịt heo" not in json.dumps(res_fixed["days"], ensure_ascii=False).lower()

    # Case B: Repair vẫn trả thịt heo -> chuyển sang fallback tránh cả dị ứng lẫn food_dislikes
    still_pork = {
        "meals": [
            {"type": "Sáng", "name": "Bánh mì kẹp giò", "kcal": 480},
            {"type": "Trưa", "name": "Cơm trắng [150g] + Thịt heo quay [120g]", "kcal": 640},
            {"type": "Tối", "name": "Canh bí đỏ [200ml] + Cơm trắng [120g]", "kcal": 480},
        ],
        "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
    }
    monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: {2: still_pork})
    prof_b = {**prof_data, "allergens": ["Thịt bò"]}
    res_fb = plan_generator.generate_content_with_repair(
        profile_data=prof_b, target=1600, exercises_catalog=[{"name": "Đi bộ", "met": 3.5}]
    )
    assert res_fb["meta"]["fallback_used"] is True
    all_text_fb = json.dumps(res_fb["days"], ensure_ascii=False).lower()
    assert "thịt heo" not in all_text_fb
    assert "bò" not in all_text_fb

    # Case C: User "không ăn" toàn bộ mã thực phẩm fallback -> vẫn chọn được món an toàn dị ứng + ghi lý do
    from app.services.food_preferences import FOOD_PREFERENCE_LABELS

    all_codes = list(FOOD_PREFERENCE_LABELS.keys())
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: None)
    res_relaxed = plan_generator.generate_content_with_repair(
        profile_data={**prof_data, "food_dislikes": all_codes[:10]},
        target=1600,
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}],
    )
    assert len(res_relaxed["days"]) == 7
    assert res_relaxed["meta"]["fallback_used"] is True
    assert any("không ăn" in r.lower() for r in res_relaxed["meta"]["reasons"])


# 4. Đổi food_dislikes khi job tạo lộ trình đang chạy -> job FAILED (2 session + threading.Event)
def test_doi_food_dislikes_khi_job_dang_chay_thi_job_failed(monkeypatch):
    db1 = SessionLocal()
    db2 = SessionLocal()
    u, _ = _create_user(db1, food_dislikes=[])
    db1.commit()
    try:
        entered_ai = threading.Event()
        proceed_ai = threading.Event()

        def slow_ai(*a, **kw):
            entered_ai.set()
            assert proceed_ai.wait(timeout=5)
            return _distinct_7_days(1600)

        monkeypatch.setattr(plan_generator, "_llm_days", slow_ai)

        job = plan_jobs.PlanJob(
            id=uuid.uuid4().hex,
            user_id=u.id,
            target_kcal=1600,
            duration_months=3,
            expected_active_plan_id=None,
            baseline_weight_kg=56.0,
        )
        plan_jobs._jobs[job.id] = job
        t = threading.Thread(target=plan_jobs._run, args=(job.id,))
        t.start()

        assert entered_ai.wait(timeout=5)
        u2 = db2.query(User).filter(User.id == u.id).with_for_update(of=User).one()
        u2.profile.food_dislikes = ["PORK"]
        db2.commit()
        proceed_ai.set()
        t.join(timeout=10)

        assert job.status == "FAILED"
        assert job.error_code == "PROFILE_CHANGED"
        assert db1.query(NutritionPlan).filter(NutritionPlan.user_id == u.id).count() == 0
    finally:
        db2.rollback()
        db2.close()
        _cleanup_users(db1, [u.id])
        db1.close()


# 5. normalize_main_dish: chuẩn hóa tên món chính, bỏ định lượng, (Mẫu), tách nền
def test_normalize_main_dish_va_nhom_nen():
    from app.services.food_preferences import normalize_main_dish

    assert normalize_main_dish("Phở bò [150g bánh phở, 80g thịt bò]") == "phở bò"
    assert normalize_main_dish("phở bò (Mẫu)") == "phở bò"
    assert normalize_main_dish("Phở bò [150g...]") == normalize_main_dish("phở bò (Mẫu)")

    d1 = normalize_main_dish("Cơm trắng [150g] + Cá kho tộ [120g] + Rau luộc [150g]")
    d2 = normalize_main_dish("Cơm trắng [150g] + Thịt kho tàu [120g]")
    assert d1 == "cá kho tộ"
    assert d2 == "thịt kho tàu"
    assert d1 != d2

    # Món nền thuần túy -> "" (được phép lặp)
    assert normalize_main_dish("Cơm trắng [150g]") == ""
    assert normalize_main_dish("Cơm gạo lứt (120g)") == ""
    assert normalize_main_dish("Rau muống luộc [150g]") == ""
    assert normalize_main_dish("Canh rau cải [200ml]") == ""
    assert normalize_main_dish("Nước chấm tỏi ớt [20ml]") == ""


# 6. 7 ngày trùng món chính -> sinh lại đúng ngày trùng trong 1 lượt; hết lượt vẫn trùng -> variety_ok=False vẫn ACTIVE
def test_chong_lap_mon_chinh_7_ngay_trong_mot_luot_va_het_luot_van_luu(monkeypatch):
    # Tạo 7 ngày khác nhau ngoại trừ ngày 5 lặp lại đúng món chính Trưa của ngày 1
    base_days = _distinct_7_days(1600)
    base_days[4]["meals"][1]["name"] = "Cơm trắng [150g] + Cá diêu hồng hấp gừng (Mẫu) [130g] + Rau cải [120g]"

    # Case A: Chỉ sinh lại ngày 5 và sửa thành món không lặp -> variety_ok=True
    partial_calls: list[list[int]] = []
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: base_days)
    unique_day5 = {
        "meals": [
            {"type": "Sáng", "name": "Phở bò [150g bánh phở, 80g thịt bò nạc]", "kcal": 480},
            {"type": "Trưa", "name": "Cơm trắng [150g] + Thịt bò hầm rau củ [120g]", "kcal": 640},
            {"type": "Tối", "name": "Cơm gạo lứt [120g] + Cá lóc kho tiêu [120g] + Rau lang luộc [150g]", "kcal": 480},
        ],
        "exercise": {"name": "Tập tạ", "duration_min": 30, "calories_kcal": 120},
    }

    def repair_ok(prompt, day_indices, **kw):
        partial_calls.append(list(day_indices))
        return {idx: unique_day5 for idx in day_indices}

    monkeypatch.setattr(plan_generator, "_llm_partial_days", repair_ok)
    prof_data = {
        "gender": "FEMALE", "goal": "MAINTAIN", "conditions": [], "allergens": [],
        "food_preferences": [], "food_dislikes": [], "exercise_preferences": [], "weight_kg": 56.0,
    }
    res_ok = plan_generator.generate_content_with_repair(
        profile_data=prof_data, target=1600, exercises_catalog=[{"name": "Đi bộ", "met": 3.5}, {"name": "Tập tạ", "met": 5.0}]
    )
    assert partial_calls == [[5]]
    assert res_ok["meta"]["variety_ok"] is True
    assert res_ok["meta"]["duplicate_mains"] == []

    # Case B: Repair vẫn trả món lặp (ngày 5 vẫn trùng ngày 1) -> không thêm lượt AI, vẫn lưu được, variety_ok=False
    partial_calls.clear()
    still_dup_day5 = {
        "meals": [
            {"type": "Sáng", "name": "Phở bò [150g bánh phở, 80g thịt bò nạc]", "kcal": 480},
            {"type": "Trưa", "name": "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g]", "kcal": 640},
            {"type": "Tối", "name": "Cơm gạo lứt [120g] + Cá lóc kho tiêu [120g]", "kcal": 480},
        ],
        "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
    }
    monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda p, idxs, **kw: (partial_calls.append(list(idxs)) or {idxs[0]: still_dup_day5}))
    res_dup = plan_generator.generate_content_with_repair(
        profile_data=prof_data, target=1600, exercises_catalog=[{"name": "Đi bộ", "met": 3.5}]
    )
    assert len(partial_calls) == 1
    assert res_dup["meta"]["fallback_used"] is False
    assert res_dup["meta"]["variety_ok"] is False
    assert "cá diêu hồng hấp gừng" in res_dup["meta"]["duplicate_mains"]
    assert res_dup["meta"]["reasons"]


# 7. Tỷ lệ sở thích ~6/21 khi đủ món an toàn; giảm khi thiếu; không chọn -> bỏ qua
def test_ty_le_so_thich_va_khong_chon_bo_qua():
    # Đủ món an toàn cho CHICKEN -> khoảng 6/21 bữa
    prof = guardrails.GuardProfile(gender="FEMALE", allergens=(), daily_kcal_target=1600)
    fb_chicken = plan_generator.fallback_content(
        1600,
        profile=prof,
        food_preferences=["CHICKEN"],
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}],
    )
    assert fb_chicken["meta"]["preference_target"] == 6
    assert 5 <= fb_chicken["meta"]["preference_meal_hits"] <= 7

    # Thiếu món an toàn cho SHRIMP (chỉ có 1-2 món tôm) -> giảm tỷ lệ nhưng không raise / không FAILED
    fb_shrimp = plan_generator.fallback_content(
        1600,
        profile=prof,
        food_preferences=["SHRIMP"],
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}],
    )
    assert fb_shrimp["meta"]["preference_target"] == 6
    assert 1 <= fb_shrimp["meta"]["preference_meal_hits"] < 6
    assert len(fb_shrimp["days"]) == 7

    # Không chọn sở thích -> bỏ qua (preference_target == 0)
    fb_none = plan_generator.fallback_content(
        1600,
        profile=prof,
        food_preferences=[],
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}],
    )
    assert fb_none["meta"]["preference_target"] == 0
    assert fb_none["meta"]["preference_meal_hits"] == 0


# 8. Người có bệnh nền chọn GYM/RUNNING -> bài tập vẫn chỉ nằm trong danh sách MET < 6 của Pha 0
def test_benh_nen_chon_gym_running_van_chi_met_duoi_6():
    catalog = [
        {"name": "Đi bộ", "met": 3.5},
        {"name": "Yoga", "met": 3.0},
        {"name": "Tập tạ", "met": 5.0},
        {"name": "Gym toàn thân", "met": 6.0},
        {"name": "Chạy bộ", "met": 8.0},
        {"name": "Chạy bền", "met": 9.8},
    ]
    prof = guardrails.GuardProfile(gender="MALE", conditions=("Tăng huyết áp",), daily_kcal_target=1800)
    fb = plan_generator.fallback_content(
        1800,
        profile=prof,
        exercise_preferences=["RUNNING"],  # Tất cả bài RUNNING đều >= 6 -> không được phép chọn Chạy bộ/Chạy bền
        exercises_catalog=catalog,
        weight_kg=65.0,
    )
    met_by_name = {e["name"].lower(): e["met"] for e in catalog}
    for d in fb["days"]:
        ex_name = d["exercise"]["name"].lower()
        assert ex_name in met_by_name
        assert met_by_name[ex_name] < 6.0


# 9. Người thuộc diện Pha 1 bị chặn -> có sở thích Pha 2 vẫn không mở được lớp chặn
def test_nguoi_dien_pha_1_co_so_thich_van_bi_chan(monkeypatch):
    monkeypatch.setattr(settings, "MEDICAL_REVIEW_MODE", "on")
    db = SessionLocal()
    u, tok = _create_user(db, goal="MEDICAL", food_preferences=["CHICKEN"], food_dislikes=["PORK"])
    try:
        acc = plan_access.get_plan_access(db, u)
        assert acc["can_generate"] is False
        assert acc["can_use_current_plan"] is False
        client = TestClient(app)
        res = client.post(
            "/api/v1/plans/generate",
            headers={"Authorization": f"Bearer {tok}"},
            json={"height_cm": 160.0, "weight_kg": 56.0, "duration_months": 3},
        )
        assert res.status_code == 403
    finally:
        _cleanup_users(db, [u.id])
        db.close()


# 10. Lộ trình cũ không có meta + chứa món vừa bị thêm vào food_dislikes -> vẫn đọc được 200, chỉ INFO
def test_doc_lo_trinh_cu_khong_meta_va_chua_mon_khong_an_chi_info():
    from app.services import plan_checkin

    db = SessionLocal()
    u, tok = _create_user(db, goal="MAINTAIN", food_dislikes=[])
    try:
        today = date.today()
        legacy_content = {
            "days": [
                {
                    "meals": [
                        {"type": "Sáng", "name": "Cháo đậu xanh [200g]", "kcal": 480},
                        {"type": "Trưa", "name": "Cơm trắng [150g] + Thịt heo kho tiêu [100g]", "kcal": 640},
                        {"type": "Tối", "name": "Đậu hũ hấp [150g] + Cơm trắng [120g]", "kcal": 480},
                    ],
                    "exercise": "Đi bộ (30 phút)",
                }
                for _ in range(7)
            ]
        }
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="MAINTAIN",
            daily_kcal_target=1600,
            start_date=today,
            end_date=today + timedelta(days=13),
            content=legacy_content,
            status="ACTIVE",
        )
        db.add(plan)
        db.flush()
        plan_checkin.start_new_series(db, u, plan)
        db.commit()

        client = TestClient(app)
        headers = {"Authorization": f"Bearer {tok}"}
        # Thêm PORK vào food_dislikes sau khi lộ trình đã tạo
        assert client.put("/api/v1/auth/me", headers=headers, json={"food_dislikes": ["PORK"]}).status_code == 200

        res = client.get("/api/v1/plans/active", headers=headers)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["blocked"] is False
        assert body["content"] is not None
        assert body["meta"] is None
        info_warnings = [w for w in body["warnings"] if w["level"] == "INFO"]
        assert len(info_warnings) >= 1
        assert any("Không ăn" in w["message"] or "không ăn" in w["message"] for w in info_warnings)
    finally:
        _cleanup_users(db, [u.id])
        db.close()


# 11. Kiểm tra prompt AI theo thứ tự ưu tiên & bảo vệ quyền riêng tư Pha 1
def test_build_prompt_thu_tu_uu_tien_va_privacy_pha_1():
    prompt = plan_generator.build_prompt(
        {
            "gender": "FEMALE",
            "age": 30,
            "height_cm": 160,
            "weight_kg": 56,
            "bmi": 21.9,
            "goal": "MAINTAIN",
            "conditions": ["Tiểu đường"],
            "allergens": ["Tôm"],
            "food_preferences": ["CHICKEN"],
            "food_dislikes": ["PORK"],
            "exercise_preferences": ["WALKING"],
        },
        target=1600,
    )
    assert "Dị ứng" in prompt
    assert "Không ăn (bắt buộc tránh)" in prompt
    assert "Thịt heo" in prompt
    assert "Thịt gà" in prompt
    # Kiểm tra thứ tự ưu tiên xuất hiện rõ ràng
    assert prompt.find("Dị ứng") < prompt.find("Bệnh nền")


# 12. Schema parity: migration 43_food_preferences.sql == _ensure_auth_schema()
def test_schema_migration_43_va_ensure_auth_schema_giong_het():
    migrations_dir = Path(__file__).resolve().parents[2] / "db" / "migrations"
    sql_files = sorted(migrations_dir.glob("*.sql"))
    assert any(f.name == "43_food_preferences.sql" for f in sql_files)
    pre_files = [f for f in sql_files if not (f.name.startswith("42_") or f.name.startswith("43_"))]

    tag = uuid.uuid4().hex[:8]
    db_mig = f"tmp_p2_mig_{tag}"
    db_app = f"tmp_p2_app_{tag}"

    parsed = urlparse(settings.DATABASE_URL)
    admin_eng = create_engine(urlunparse(parsed._replace(path="/postgres")), isolation_level="AUTOCOMMIT")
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
                        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("--")]
                        if lines:
                            cur.execute(path.read_text(encoding="utf-8"))
                    raw_conn.commit()
                finally:
                    raw_conn.close()
            finally:
                eng.dispose()

        _exec_files(db_mig, sql_files)
        _exec_files(db_app, pre_files)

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
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            return "\n".join(
                line for line in proc.stdout.splitlines()
                if not line.startswith("-- Dumped")
                and not line.startswith("SET ")
                and not line.startswith("\\restrict ")
                and not line.startswith("\\unrestrict ")
            ).strip()

        assert _pg_dump(db_mig) == _pg_dump(db_app)
    finally:
        with admin_eng.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{db_mig}" WITH (FORCE)'))
            c.execute(text(f'DROP DATABASE IF EXISTS "{db_app}" WITH (FORCE)'))
        admin_eng.dispose()


# 13. Hồi quy BUG-01: Đồng bộ matcher trong weighted_schedule / generate_program_content & cửa sổ 7 ngày
def test_hotfix_bug01_program_content_dong_bo_matcher_va_cua_so_7_ngay(monkeypatch):
    from app.services.food_preferences import compute_plan_meta
    from app.services.weighted_schedule import matches

    assert matches("Bún cá rô đồng [150g bún, 80g cá]", ["NOODLE"]) is True
    assert matches("Phở bò [150g bánh phở, 80g bò]", ["PORK"]) is False

    # Chu kỳ 14 ngày nhân bản từ 7 ngày không trùng -> variety_ok phải True
    week_days = _distinct_7_days(1600)
    two_weeks = [*week_days, *week_days]
    meta_14 = compute_plan_meta(two_weeks, active_food_prefs=[])
    assert meta_14["variety_ok"] is True
    assert meta_14["duplicate_mains"] == []

    # Nhưng nếu lặp trong cùng cửa sổ 7 ngày (tuần 2 có 2 ngày giống nhau) -> variety_ok phải False
    bad_two_weeks = [*_distinct_7_days(1600), *_distinct_7_days(1600)]
    bad_two_weeks[8]["meals"][1]["name"] = bad_two_weeks[7]["meals"][1]["name"]
    meta_bad = compute_plan_meta(bad_two_weeks, active_food_prefs=[])
    assert meta_bad["variety_ok"] is False
    assert meta_bad["duplicate_mains"]

    # generate_program_content dùng mã NOODLE/CHICKEN -> allocation.meal_preference_actual khớp compute_plan_meta
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: _distinct_7_days(1600))
    monkeypatch.setattr(plan_generator, "_llm_partial_days", lambda *a, **kw: None)
    prog = plan_generator.generate_program_content(
        program_days=14,
        profile_data={
            "gender": "FEMALE", "goal": "MAINTAIN", "conditions": [], "allergens": [],
            "food_preferences": ["NOODLE", "CHICKEN"], "food_dislikes": [],
            "exercise_preferences": ["Đi bộ"], "weight_kg": 56.0,
        },
        target=1600,
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}, {"name": "Yoga", "met": 3.0}],
    )
    assert prog["allocation"]["meal_preference_actual"] > 0.0
    assert prog["allocation"]["meal_preference_actual"] == round(
        prog["meta"]["preference_meal_hits"] / (14 * 3), 4
    )
    assert prog["meta"]["variety_ok"] is True


# 14. Hồi quy BUG-02: Phân loại từ khóa PORK (không nhận nhầm Bún chả cá, nhận đúng Cơm tấm sườn)
def test_hotfix_bug02_phan_loai_tu_khoa_pork():
    from app.services.food_preferences import match_food_codes

    assert "PORK" not in match_food_codes("Bún chả cá [150g bún, 80g chả cá]", ["PORK", "FISH"])
    assert "FISH" in match_food_codes("Bún chả cá [150g bún, 80g chả cá]", ["PORK", "FISH"])
    assert "PORK" not in match_food_codes("Sườn bò hầm tiêu [120g]", ["PORK", "BEEF"])
    assert "PORK" not in match_food_codes("Sườn non chay kho nấm [120g]", ["PORK"])

    assert "PORK" in match_food_codes("Cơm tấm sườn [150g cơm, 100g sườn]", ["PORK"])
    assert "PORK" in match_food_codes("Cơm sườn cốt lết nướng [120g]", ["PORK"])
    assert "PORK" in match_food_codes("Bún chả Hà Nội [150g bún, 100g thịt]", ["PORK"])


# 15. Hồi quy BUG-03: _is_base_component không bỏ sót món phức hợp (cơm chiên, cơm rang, rau củ xào...)
def test_hotfix_bug03_is_base_component_khong_bo_sot_mon_chinh():
    from app.services.food_preferences import normalize_main_dish

    assert normalize_main_dish("Cơm chiên dương châu [200g]") == "cơm chiên dương châu"
    assert normalize_main_dish("Cơm rang thập cẩm [200g]") == "cơm rang thập cẩm"
    assert normalize_main_dish("Cơm tấm [150g]") == "cơm tấm"
    assert normalize_main_dish("Rau củ xào nấm [150g]") == "rau củ xào nấm"
    assert normalize_main_dish("Cơm trắng [150g] + Rau củ xào nấm [150g]") == "rau củ xào nấm"

    # Nhóm nền cơ bản vẫn trả rỗng (được phép lặp)
    assert normalize_main_dish("Cơm trắng [150g]") == ""
    assert normalize_main_dish("Cơm gạo lứt (120g)") == ""
    assert normalize_main_dish("Rau muống luộc [150g]") == ""
    assert normalize_main_dish("Rau cải hấp [150g]") == ""
    assert normalize_main_dish("Canh rau cải [200ml]") == ""


# 16. Hồi quy BUG-04: Không nuốt lý do thiếu bữa sở thích khi đã có lý do bỏ sở thích trùng dị ứng
def test_hotfix_bug04_khong_nuot_ly_do_thieu_bua_so_thich():
    from app.services.food_preferences import compute_plan_meta

    days = _distinct_7_days(1600)
    # Chỉ sửa cho còn đúng 2 bữa có Cá (FISH) trong tuần
    meta = compute_plan_meta(
        days,
        active_food_prefs=["FISH"],
        reasons=["Đã bỏ sở thích 'Tôm' (SHRIMP) vì trùng với dị ứng hiện tại của bạn."],
    )
    assert meta["preference_target"] == 6
    assert meta["preference_meal_hits"] < 6
    assert any("SHRIMP" in r or "Tôm" in r for r in meta["reasons"])
    assert any("mục tiêu ~6/21" in r for r in meta["reasons"])

    # Lệch nhẹ <= 10% (ví dụ 76/270 so với mục tiêu 77) không phát cảnh báo nhiễu
    day_fish = {
        "meals": [
            {"type": "Sáng", "name": "Bún cá [120g cá]", "kcal": 500},
            {"type": "Trưa", "name": "Đậu hũ hấp [120g]", "kcal": 500},
            {"type": "Tối", "name": "Trứng hấp [2 quả]", "kcal": 500},
        ],
        "exercise": {"name": "Đi bộ"},
    }
    day_plain = {
        "meals": [
            {"type": "Sáng", "name": "Xôi đậu xanh [120g]", "kcal": 500},
            {"type": "Trưa", "name": "Đậu hũ hấp [120g]", "kcal": 500},
            {"type": "Tối", "name": "Trứng hấp [2 quả]", "kcal": 500},
        ],
        "exercise": {"name": "Đi bộ"},
    }
    meta_close = compute_plan_meta([day_fish] * 76 + [day_plain] * 14, active_food_prefs=["FISH"])
    assert meta_close["preference_target"] == 77
    assert meta_close["preference_meal_hits"] == 76
    assert not any("Chỉ đạt" in r for r in meta_close["reasons"])


# 17. _requires_local_for_medical không ném UnmappedInstanceError khi nhận SimpleNamespace từ job nền
def test_llm_requires_local_for_medical_handles_simple_namespace():
    from types import SimpleNamespace
    from app.services import llm

    db = SessionLocal()
    u, _ = _create_user(db, goal="MAINTAIN")
    try:
        ns = SimpleNamespace(
            id=u.id,
            _force_medical_local=False,
            profile=SimpleNamespace(ai_local_only=False, full_name="Test NS"),
        )
        assert llm._requires_local_for_medical(ns) is False
    finally:
        _cleanup_users(db, [u.id])
        db.close()

