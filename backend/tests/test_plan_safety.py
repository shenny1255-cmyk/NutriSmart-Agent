"""Kiểm thử Pha 0 — Nền tảng an toàn (Plan Safety Guardrails & Unified Calorie Target)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.main import app
from app.models import (
    Allergen,
    BodyMetricHistory,
    MedicalCondition,
    NutritionPlan,
    PlanCheckin,
    PlanCheckinSeries,
    User,
    UserProfile,
)
from app.security import create_access_token, create_pin_verified_token, hash_password
from app.services import guardrails, plan_checkin, plan_generator
from app.services.calorie import (
    CalorieSafetyError,
    MedicalCalorieDirective,
    min_kcal_for,
    resolve_calorie_target,
)


def _db_up() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")


def _cleanup_user(db, uid) -> None:
    db.rollback()
    db.execute(text("DELETE FROM audit_logs WHERE actor_id = :u"), {"u": str(uid)})
    db.execute(text("DELETE FROM users WHERE id = :u"), {"u": str(uid)})
    db.commit()


def _create_user(
    db,
    *,
    gender: str = "FEMALE",
    birth_date: date | None = None,
    height_cm: float = 160.0,
    weight_kg: float = 60.0,
    activity_level: int = 3,
    goal: str = "MAINTAIN",
    daily_calorie_target: int | None = 1600,
    custom_conditions: list[str] | None = None,
    custom_allergens: list[dict] | None = None,
):
    if birth_date is None:
        today = date.today()
        birth_date = date(today.year - 30, today.month, min(today.day, 28))

    tag = uuid.uuid4().hex[:8]
    u = User(
        email=f"safety_{tag}@nutrismart.vn",
        password_hash=hash_password("Nutri#Smart2026"),
        role="USER",
        full_name="Kiểm Thử An Toàn",
    )
    db.add(u)
    db.flush()

    prof = db.query(UserProfile).filter(UserProfile.user_id == u.id).one()
    prof.gender = gender
    prof.birth_date = birth_date
    prof.activity_level = activity_level
    prof.goal = goal
    prof.daily_calorie_target = daily_calorie_target
    prof.custom_conditions = custom_conditions or []
    prof.custom_allergens = custom_allergens or []
    db.add(BodyMetricHistory(
        user_id=u.id,
        recorded_at=date.today(),
        height_cm=height_cm,
        weight_kg=weight_kg,
    ))
    db.commit()
    return u, create_access_token(str(u.id), u.token_version)


def _safe_day(
    kcal: int = 1600,
    *,
    day_offset: int = 0,
    exercise_name: str = "Đi bộ",
    breakfast: str | None = None,
    lunch: str | None = None,
    dinner: str | None = None,
) -> dict:
    b_kcal = round(kcal * 0.3)
    l_kcal = round(kcal * 0.4)
    d_kcal = max(1, kcal - b_kcal - l_kcal)
    breakfasts = [
        "Cháo thịt heo nạc băm [200g cháo gạo, 70g thịt heo nạc]",
        "Cháo đậu xanh bí đỏ [200g cháo gạo, 40g đậu xanh, 80g bí đỏ]",
        "Yến mạch nấu táo [60g yến mạch, 250ml nước, 80g táo]",
        "Miến dong nấu thịt heo nạc [60g miến dong, 70g thịt heo nạc]",
        "Bún mọc thịt heo [150g bún tươi, 70g giò sống thịt heo nạc]",
        "Cháo cá lóc rau ngót [200g cháo gạo, 80g cá lóc nạc]",
        "Trứng gà hấp [2 quả trứng gà] + Cơm trắng [120g]",
    ]
    lunches = [
        "Cơm trắng [150g] + Thịt heo nạc luộc [100g] + Rau muống luộc [150g]",
        "Cơm gạo lứt [150g] + Đậu hũ non hấp nấm [150g] + Cải thìa luộc [150g]",
        "Cơm trắng [150g] + Thịt heo nạc hấp gừng [100g] + Bí đao luộc [150g]",
        "Cơm trắng [150g] + Ức gà áp chảo ít dầu [120g] + Bông cải xanh luộc [150g]",
        "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g] + Rau cải luộc [150g]",
        "Cơm trắng [150g] + Đậu hũ sốt cà [150g] + Cải thìa luộc [150g]",
        "Bún thịt heo nạc luộc [150g bún tươi, 100g thịt heo nạc]",
    ]
    dinners = [
        "Cơm trắng [120g] + Canh bí xanh nấu thịt heo băm [200ml canh, 60g thịt]",
        "Bún gạo lứt [150g] + Đậu hũ hấp sả [150g] + Rau lang luộc [150g]",
        "Cơm trắng [120g] + Canh rau ngót thịt heo nạc [200ml canh, 60g thịt]",
        "Miến dong nấu ức gà [60g miến dong, 80g ức gà xé]",
        "Cơm trắng [120g] + Đậu hũ nhồi thịt heo hấp [120g] + Canh mồng tơi [200ml]",
        "Cơm trắng [120g] + Trứng gà hấp [2 quả] + Canh cải xanh [200ml]",
        "Cơm gạo lứt [120g] + Cá lóc hấp bầu [100g cá, 150g bầu]",
    ]
    return {
        "meals": [
            {"type": "Sáng", "name": breakfast or breakfasts[day_offset % len(breakfasts)], "kcal": b_kcal},
            {"type": "Trưa", "name": lunch or lunches[day_offset % len(lunches)], "kcal": l_kcal},
            {"type": "Tối", "name": dinner or dinners[day_offset % len(dinners)], "kcal": d_kcal},
        ],
        "exercise": {
            "name": exercise_name,
            "duration_min": 30,
            "calories_kcal": 120,
        },
    }


def _safe_7_days(kcal: int = 1600, **kw) -> dict:
    return {"days": [_safe_day(kcal, day_offset=i, **kw) for i in range(7)]}


# ---------- 1. fallback_content() lọc & thay thế dị nguyên/bệnh nền ----------

def test_fallback_chan_va_thay_the_pho_bo_khi_di_ung_thit_bo():
    no_allergy_fb = plan_generator.fallback_content(1800)
    first_names = " ".join(m["name"] for d in no_allergy_fb["days"] for m in d["meals"])
    assert "Phở bò" in first_names

    prof = guardrails.GuardProfile(gender="FEMALE", allergens=("Thịt bò",), daily_kcal_target=1800)
    fb = plan_generator.fallback_content(1800, profile=prof)
    for d in fb["days"]:
        for m in d["meals"]:
            assert "phở bò" not in m["name"].lower()
            assert "thịt bò" not in m["name"].lower()
    assert guardrails.blocking_violations(guardrails.check_plan(fb, prof)) == []


@pytest.mark.parametrize("allergen", ["Thịt bò", "Thịt gà", "Trứng", "Tôm", "Thủy sản", "Đậu nành"])
def test_fallback_tranh_nhieu_nhom_di_ung_va_qua_check_plan(allergen):
    prof = guardrails.GuardProfile(gender="FEMALE", allergens=(allergen,), daily_kcal_target=1600)
    fb = plan_generator.fallback_content(1600, profile=prof)
    assert len(fb["days"]) == 7
    assert guardrails.blocking_violations(guardrails.check_plan(fb, prof)) == []


def test_fallback_nem_loi_khi_khong_chon_duoc_mon_an_toan():
    # Kết hợp dị ứng cực đoan loại bỏ toàn bộ nguồn tinh bột trong bộ món mẫu
    prof = guardrails.GuardProfile(
        gender="FEMALE",
        allergens=("Cơm", "Cháo", "Bún", "Miến", "Yến mạch"),
        daily_kcal_target=1600,
    )
    with pytest.raises(plan_generator.PlanSafetyError):
        plan_generator.fallback_content(1600, profile=prof)


# ---------- 2. Dị ứng ẩn trong món Việt, tự nhập & tách BLOCK vs WARNING ----------

@pytest.mark.parametrize(
    ("allergen", "dish_name"),
    [
        ("Tôm", "Gỏi cuốn [150g]"),
        ("Đậu phộng", "Gỏi gà [180g]"),
        ("Đậu phộng", "Gỏi gà bắp cải [180g]"),
        ("Hải sản có vỏ", "Bánh xèo [200g]"),
        ("Thịt bò", "Phở tái lăn [350g]"),
        ("Kiwi", "Sinh tố kiwi [250ml]"),
        ("Hạt mè", "Cơm nắm muối vừng [180g]"),
    ],
)
def test_check_plan_chan_block_di_ung_an_va_di_ung_tu_nhap(allergen, dish_name):
    prof = guardrails.GuardProfile(gender="FEMALE", allergens=(allergen,), daily_kcal_target=1600)
    plan = _safe_7_days(1600)
    plan["days"][0]["meals"][1]["name"] = dish_name

    ws = guardrails.check_plan(plan, prof)
    blocks = guardrails.blocking_violations(ws)
    assert any(w["code"] == "ALLERGEN" and w["severity"] == "BLOCK" and 1 in w["days"] for w in blocks), ws


@pytest.mark.parametrize(
    ("condition", "dish_name"),
    [
        ("Đái tháo đường típ 2", "Chè đậu đen [250g]"),
        ("Tăng huyết áp", "Cơm trắng [150g] + Dưa muối [100g] + Cá khô [60g]"),
        ("Bệnh gout", "Cháo lòng heo [300g]"),
        ("Bệnh tim mạch", "Xúc xích rán [100g] + Khoai tây chiên [150g]"),
    ],
)
def test_check_plan_chan_block_mon_chong_chi_dinh_benh_nen(condition, dish_name):
    prof = guardrails.GuardProfile(gender="FEMALE", conditions=(condition,), daily_kcal_target=1600)
    plan = _safe_7_days(1600)
    plan["days"][2]["meals"][1]["name"] = dish_name

    ws = guardrails.check_plan(plan, prof)
    blocks = guardrails.blocking_violations(ws)
    assert any(w["code"] == "CONDITION" and w["severity"] == "BLOCK" and 3 in w["days"] for w in blocks), ws


def test_check_plan_tach_warning_cho_lech_bua_va_thieu_da_dang():
    prof = guardrails.GuardProfile(gender="FEMALE", daily_kcal_target=1600)
    # Cùng 1 bộ 3 món lặp cả 7 ngày + bữa sáng quá ít (<10%) -> WARNING nhưng không BLOCK
    day = {
        "meals": [
            {"type": "Sáng", "name": "Cháo thịt heo nạc băm [100g]", "kcal": 100},
            {"type": "Trưa", "name": "Cơm trắng [200g] + Thịt heo nạc luộc [150g]", "kcal": 900},
            {"type": "Tối", "name": "Canh bí xanh thịt băm [250ml]", "kcal": 600},
        ],
        "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
    }
    plan = {"days": [day for _ in range(7)]}
    ws = guardrails.check_plan(plan, prof)
    assert guardrails.blocking_violations(ws) == []
    warns = guardrails.warning_violations(ws)
    codes = {w["code"] for w in warns}
    assert "LOW_VARIETY" in codes
    assert "MEAL_KCAL_IMBALANCE" in codes
    assert all(w["level"] == "WARNING" and w["severity"] == "WARNING" for w in warns)


# ---------- 3. Bài tập cường độ cao bị BLOCK theo bệnh nền ----------

@pytest.mark.parametrize(
    ("condition", "unsafe_exercise"),
    [
        ("Tăng huyết áp", "HIIT"),
        ("Tăng huyết áp", "Chạy nước rút"),
        ("Bệnh tim mạch", "Nâng tạ nặng"),
        ("Bệnh mạch vành", "Tập cường độ cao"),
        ("Thoái hóa khớp", "Nhảy dây"),
    ],
)
def test_check_plan_chan_block_bai_tap_cuong_do_cao_theo_benh_nen(condition, unsafe_exercise):
    prof = guardrails.GuardProfile(gender="MALE", conditions=(condition,), daily_kcal_target=1800)
    plan = _safe_7_days(1800)
    plan["days"][3]["exercise"]["name"] = unsafe_exercise

    ws = guardrails.check_plan(plan, prof)
    blocks = guardrails.blocking_violations(ws)
    assert any(
        w["code"] == "EXERCISE_CONTRAINDICATION" and w["severity"] == "BLOCK" and 4 in w["days"]
        for w in blocks
    ), ws


def test_check_plan_chan_bai_tap_met_cao_tu_catalog_va_cho_phep_di_bo():
    prof = guardrails.GuardProfile(gender="MALE", conditions=("Tăng huyết áp",), daily_kcal_target=1800)
    catalog = [{"name": "Đi bộ", "met": 3.5}, {"name": "Chạy bộ", "met": 8.0}]

    plan_safe = _safe_7_days(1800, exercise_name="Đi bộ")
    assert guardrails.blocking_violations(guardrails.check_plan(plan_safe, prof, exercises_catalog=catalog)) == []

    plan_high_met = _safe_7_days(1800, exercise_name="Đi bộ")
    plan_high_met["days"][1]["exercise"]["name"] = "Chạy bộ"
    blocks = guardrails.blocking_violations(guardrails.check_plan(plan_high_met, prof, exercises_catalog=catalog))
    assert any(w["code"] == "EXERCISE_CONTRAINDICATION" and 2 in w["days"] for w in blocks)


# ---------- 4. resolve_calorie_target() dưới sàn an toàn & hook chỉ định y tế ----------

def test_resolve_calorie_target_duoi_san_nem_loi_khong_tu_nang():
    today = date.today()
    birth_30 = date(today.year - 30, today.month, min(today.day, 28))
    # Nữ 30t, 155cm, 55kg, hệ số 1.2, LOSE_WEIGHT -> ~949 kcal (< 1200)
    with pytest.raises(CalorieSafetyError) as fem_exc:
        resolve_calorie_target(
            gender="FEMALE",
            birth_date=birth_30,
            height_cm=155.0,
            weight_kg=55.0,
            activity_multiplier=1.2,
            goal="LOSE_WEIGHT",
        )
    assert fem_exc.value.calculated_kcal < 1200
    assert fem_exc.value.minimum_kcal == min_kcal_for("FEMALE") == 1200
    assert "bác sĩ" in str(fem_exc.value).lower()

    # Nam 50t, 160cm, 52kg, hệ số 1.2, LOSE_WEIGHT -> ~1026 kcal (< 1500)
    birth_50 = date(today.year - 50, today.month, min(today.day, 28))
    with pytest.raises(CalorieSafetyError) as male_exc:
        resolve_calorie_target(
            gender="MALE",
            birth_date=birth_50,
            height_cm=160.0,
            weight_kg=52.0,
            activity_multiplier=1.2,
            goal="LOSE_WEIGHT",
        )
    assert male_exc.value.calculated_kcal < 1500
    assert male_exc.value.minimum_kcal == min_kcal_for("MALE") == 1500
    assert "bác sĩ" in str(male_exc.value).lower()


def test_resolve_calorie_target_hook_chi_dinh_y_te_con_han_va_het_han():
    today = date.today()
    birth_30 = date(today.year - 30, today.month, min(today.day, 28))
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    valid_directive = MedicalCalorieDirective(
        approved_kcal_target=1650,
        expires_at=now + timedelta(days=7),
        approved=True,
        status="ACTIVE",
    )
    assert resolve_calorie_target(
        gender="FEMALE",
        birth_date=birth_30,
        height_cm=160.0,
        weight_kg=60.0,
        activity_multiplier=1.55,
        goal="MAINTAIN",
        approved_directive=valid_directive,
        now=now,
    ) == 1650

    expired_directive = MedicalCalorieDirective(
        approved_kcal_target=1650,
        expires_at=now - timedelta(hours=1),
        approved=True,
        status="ACTIVE",
    )
    computed = resolve_calorie_target(
        gender="FEMALE",
        birth_date=birth_30,
        height_cm=160.0,
        weight_kg=60.0,
        activity_multiplier=1.55,
        goal="MAINTAIN",
        approved_directive=expired_directive,
        now=now,
    )
    assert computed != 1650 and computed >= 1200


@needs_db
def test_api_tao_lo_trinh_tra_422_khi_calo_duoi_san_va_khong_nang_khong():
    db = SessionLocal()
    today = date.today()
    birth_30 = date(today.year - 30, today.month, min(today.day, 28))
    u, tok = _create_user(
        db,
        gender="FEMALE",
        birth_date=birth_30,
        height_cm=155.0,
        weight_kg=55.0,
        activity_level=1,
        goal="LOSE_WEIGHT",
        daily_calorie_target=None,
    )
    try:
        client = TestClient(app)
        r = client.post(
            "/api/v1/plans/generate",
            headers={"Authorization": f"Bearer {tok}"},
            json={"height_cm": 155.0, "weight_kg": 55.0, "duration_months": 3},
        )
        assert r.status_code == 422, r.text
        detail = r.json()["detail"].lower()
        assert "1200" in detail
        assert "bác sĩ" in detail or "chuyên gia" in detail
        assert db.query(NutritionPlan).filter(NutritionPlan.user_id == u.id).count() == 0

        # Kiểm tra không tự nâng daily_calorie_target lên 1200 khi cập nhật hồ sơ qua PUT /auth/me
        r_upd = client.put(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tok}"},
            json={"weight_kg": 54.0},
        )
        assert r_upd.status_code == 200, r_upd.text
        assert r_upd.json()["profile"]["daily_calorie_target"] is None
    finally:
        _cleanup_user(db, u.id)
        db.close()


@needs_db
def test_checkin_adjustment_duoi_san_tra_422_khong_nang_khong(monkeypatch):
    db = SessionLocal()
    u, tok = _create_user(
        db,
        gender="FEMALE",
        height_cm=155.0,
        weight_kg=55.0,
        activity_level=1,
        goal="LOSE_WEIGHT",
        daily_calorie_target=1200,
    )
    try:
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="LOSE_WEIGHT",
            daily_kcal_target=1200,
            start_date=date.today() - timedelta(days=14),
            end_date=date.today() - timedelta(days=1),
            status="ACTIVE",
            content=_safe_7_days(1200),
        )
        db.add(plan)
        db.flush()
        chk = plan_checkin.start_new_series(
            db, u, plan, today=date.today() - timedelta(days=14), baseline_weight_kg=55.0
        )
        chk.status = "COMPLETED"
        chk.recommendation = "ADJUST_PLAN"
        chk.recommendation_reason = "Cần điều chỉnh."
        chk.proposed_kcal_target = 1200
        chk.completed_at = datetime.now(timezone.utc)
        db.commit()

        client = TestClient(app)
        r = client.post(
            f"/api/v1/plans/checkins/{chk.id}/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"action": "APPLY_ADJUSTMENT"},
        )
        assert r.status_code == 422, r.text
        assert "bác sĩ" in r.json()["detail"].lower()
        assert db.query(NutritionPlan).filter(NutritionPlan.user_id == u.id).count() == 1
    finally:
        _cleanup_user(db, u.id)
        db.close()


@needs_db
def test_demo_seed_dung_resolve_calorie_target_va_thuc_don_an_toan():
    client = TestClient(app)
    r = client.post("/api/v1/demo/seed")
    assert r.status_code == 200, r.text
    tok = r.json()["access_token"]
    r_act = client.get("/api/v1/plans/active", headers={"Authorization": f"Bearer {tok}"})
    assert r_act.status_code == 200, r_act.text
    body = r_act.json()
    assert len(body["content"]["days"]) == 7
    assert [w for w in body["warnings"] if guardrails.is_blocking_violation(w)] == []


# ---------- 5. Retry đúng ngày lỗi & giữ nguyên lộ trình cũ khi vẫn BLOCK ----------

def test_retry_chi_sinh_lai_dung_ngay_loi_va_giu_nguyen_ngay_dat(monkeypatch):
    good_days = _safe_7_days(1600)["days"]
    bad_day2 = _safe_day(1600, day_offset=1, breakfast="Gỏi cuốn [150g]")
    bad_day5 = _safe_day(1600, day_offset=4, exercise_name="HIIT")
    initial_days = [
        good_days[0],
        bad_day2,
        good_days[2],
        good_days[3],
        bad_day5,
        good_days[5],
        good_days[6],
    ]

    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: list(initial_days))

    repair_calls: list[list[int]] = []
    fixed_day2 = _safe_day(1600, day_offset=1, breakfast="Cháo bí đỏ [200g cháo, 80g bí đỏ]")
    fixed_day5 = _safe_day(1600, day_offset=4, exercise_name="Đi bộ")

    def fake_partial(prompt, day_indices, **kwargs):
        repair_calls.append(list(day_indices))
        return {2: fixed_day2, 5: fixed_day5}

    monkeypatch.setattr(plan_generator, "_llm_partial_days", fake_partial)

    res = plan_generator.generate_content_with_repair(
        profile_data={
            "gender": "FEMALE",
            "conditions": ["Tăng huyết áp"],
            "allergens": ["Tôm"],
            "goal": "MAINTAIN",
        },
        target=1600,
        exercises_catalog=[{"name": "Đi bộ", "met": 3.5}, {"name": "HIIT", "met": 9.0}],
    )
    assert repair_calls == [[2, 5]]
    assert res["days"][0] == good_days[0]
    assert res["days"][1] == fixed_day2
    assert res["days"][2] == good_days[2]
    assert res["days"][3] == good_days[3]
    assert res["days"][4] == fixed_day5
    assert res["days"][5] == good_days[5]
    assert res["days"][6] == good_days[6]


def test_retry_toi_da_2_lan_roi_fallback_va_khong_luu_neu_fallback_van_loi(monkeypatch):
    bad_7 = _safe_7_days(1600, breakfast="Gỏi cuốn [150g]")["days"]
    monkeypatch.setattr(plan_generator, "_llm_days", lambda *a, **kw: list(bad_7))

    partial_count = {"n": 0}

    def still_bad_partial(prompt, day_indices, **kwargs):
        partial_count["n"] += 1
        return {idx: bad_7[idx - 1] for idx in day_indices}

    monkeypatch.setattr(plan_generator, "_llm_partial_days", still_bad_partial)
    # Trường hợp 1: retry 2 lần vẫn lỗi -> rơi về fallback_content an toàn
    res = plan_generator.generate_content_with_repair(
        profile_data={"gender": "FEMALE", "conditions": [], "allergens": ["Tôm"], "goal": "MAINTAIN"},
        target=1600,
    )
    assert partial_count["n"] == plan_generator.MAX_DAY_RETRIES == 2
    assert len(res["days"]) == 7
    assert "Gỏi cuốn" not in str(res)


@needs_db
def test_fallback_van_loi_thi_tra_422_va_giu_nguyen_lo_trinh_cu(monkeypatch):
    db = SessionLocal()
    u, tok = _create_user(
        db,
        gender="FEMALE",
        height_cm=160.0,
        weight_kg=60.0,
        activity_level=3,
        goal="MAINTAIN",
        daily_calorie_target=1600,
        custom_allergens=[{"name": "Tôm"}],
    )
    try:
        old_content = _safe_7_days(1600)
        old_plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="MAINTAIN",
            daily_kcal_target=1600,
            start_date=date.today() - timedelta(days=5),
            end_date=date.today() + timedelta(days=8),
            status="ACTIVE",
            content=old_content,
        )
        db.add(old_plan)
        db.flush()
        old_id = old_plan.id
        db.commit()

        # AI + retry + fallback đều còn món chứa tôm
        monkeypatch.setattr(
            plan_generator,
            "_llm_days",
            lambda *a, **kw: _safe_7_days(1600, breakfast="Gỏi cuốn [150g]")["days"],
        )
        monkeypatch.setattr(
            plan_generator,
            "_llm_partial_days",
            lambda prompt, day_indices, **kw: {
                idx: _safe_day(1600, day_offset=idx - 1, breakfast="Gỏi cuốn [150g]")
                for idx in day_indices
            },
        )
        monkeypatch.setattr(
            plan_generator,
            "fallback_content",
            lambda *a, **kw: _safe_7_days(1600, breakfast="Bánh xèo [200g]"),
        )

        client = TestClient(app)
        r = client.post(
            "/api/v1/plans/generate",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "height_cm": 160.0,
                "weight_kg": 60.0,
                "duration_months": 3,
                "confirm_recreate": True,
                "expected_active_plan_id": str(old_id),
            },
        )
        assert r.status_code == 422, r.text
        assert "ALLERGEN" in r.text or "tôm" in r.json()["detail"].lower()

        db.expire_all()
        plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == u.id).all()
        assert len(plans) == 1
        assert plans[0].id == old_id
        assert plans[0].version == 1
        assert plans[0].status == "ACTIVE"
        assert plans[0].content == old_content
    finally:
        _cleanup_user(db, u.id)
        db.close()


# ---------- 6. Cập nhật thêm dị ứng/bệnh nền làm lộ trình cũ mất an toàn ----------

@needs_db
def test_them_di_ung_moi_vo_hieu_hoa_va_ngung_goi_y_lo_trinh_cu():
    db = SessionLocal()
    u, tok = _create_user(
        db,
        gender="FEMALE",
        height_cm=160.0,
        weight_kg=60.0,
        activity_level=3,
        goal="MAINTAIN",
        daily_calorie_target=1600,
        custom_allergens=[],
    )
    try:
        content = _safe_7_days(1600)
        content["days"][0]["meals"][0]["name"] = "Phở bò [150g bánh phở, 80g thịt bò]"
        plan = NutritionPlan(
            user_id=u.id,
            version=1,
            goal="MAINTAIN",
            daily_kcal_target=1600,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=13),
            status="ACTIVE",
            content=content,
        )
        db.add(plan)
        db.flush()
        chk = plan_checkin.start_new_series(db, u, plan, today=date.today(), baseline_weight_kg=60.0)
        db.commit()

        client = TestClient(app)
        h = {"Authorization": f"Bearer {tok}"}

        # Trước khi thêm dị ứng: lộ trình đang chạy bình thường
        r_before = client.get("/api/v1/plans/active", headers=h)
        assert r_before.status_code == 200, r_before.text

        # Cập nhật thêm dị ứng thịt bò qua PUT /auth/me
        r_upd = client.put("/api/v1/auth/me", headers=h, json={"custom_allergens": [{"name": "Thịt bò"}]})
        assert r_upd.status_code == 200, r_upd.text

        # Lộ trình cũ bị vô hiệu hóa (CANCELLED), không còn gợi ý nữa
        db.expire_all()
        db_plan = db.query(NutritionPlan).filter(NutritionPlan.id == plan.id).one()
        db_chk = db.query(PlanCheckin).filter(PlanCheckin.id == chk.id).one()
        db_series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == chk.series_id).one()
        assert db_plan.status == "CANCELLED"
        assert db_chk.status == "CANCELLED"
        assert db_series.status == "CLOSED"

        r_after = client.get("/api/v1/plans/active", headers=h)
        assert r_after.status_code == 404

        r_prog = client.put(
            f"/api/v1/plans/{plan.id}/days/{date.today()}/progress",
            headers=h,
            json={"checked_items": ["meal:0"]},
        )
        assert r_prog.status_code == 409
    finally:
        _cleanup_user(db, u.id)
        db.close()
