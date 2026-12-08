"""Lịch vận động: theo mục tiêu, sở thích (tỷ lệ 7:3), thể trạng, ngày nghỉ và nguồn."""
from app.services import exercise_schedule, guardrails, plan_progress, source_library

CATALOG = [{"name": n, "met": m} for n, m in [
    ("Yoga", 3.0), ("Đi bộ", 3.5), ("Đi bộ nhanh", 4.3), ("Tập tạ", 5.0), ("Cầu lông", 5.5),
    ("Gym toàn thân", 6.0), ("Bóng đá", 7.0), ("Đạp xe", 7.5), ("Chạy bộ", 8.0), ("Bơi lội", 8.3),
    ("Nhảy dây", 11.0), ("HIIT", 9.0), ("Giãn cơ", 2.3), ("Thái cực quyền", 3.0),
    ("Bài tập thăng bằng", 2.5), ("Tập tại nhà", 3.8), ("Pickleball", 4.1),
]]


def profile(**kw):
    base = {"goal": "LOSE_WEIGHT", "age": 25, "bmi": 24, "weight_kg": 70, "conditions": [],
            "allergens": [], "activity_level_id": 3, "exercise_preferences": [],
            "custom_exercise_preferences": []}
    return {**base, **kw}


def build(days=7, **kw):
    return exercise_schedule.build(profile(**kw), CATALOG, days)


def train(result):
    return [d for d in result["days"] if d["type"] == "TRAIN"]


def test_muc_tieu_giam_can_co_5_buoi_it_nhat_250_phut_va_co_ngay_nghi():
    result = build()
    assert len(train(result)) == 5
    assert sum(d["duration_min"] for d in train(result)) >= 250
    types = [d["type"] for d in result["days"]]
    assert types.count("REST") == 1 and types.count("LIGHT") == 1


def test_moi_muc_tieu_co_so_buoi_khac_nhau():
    assert len(train(build(goal="MAINTAIN"))) == 4
    assert len(train(build(goal="GAIN_MUSCLE"))) == 4
    assert len(train(build(goal="GAIN_WEIGHT"))) == 3


def test_so_thich_chiem_70_phan_tram_moi_buoi_va_30_phan_tram_la_bai_khac():
    for day in train(build(exercise_preferences=["Đạp xe", "Cầu lông"])):
        main, support = day["activities"]
        assert main["favorite"] and main["name"] in ("Đạp xe", "Cầu lông")
        assert not support["favorite"]
        assert main["duration_min"] * 3 == support["duration_min"] * 7


def test_so_thich_ma_code_va_nhan_deu_nhan_dien_duoc():
    for pref in ("CYCLING", "Đạp xe"):
        assert train(build(exercise_preferences=[pref]))[0]["activities"][0]["name"] == "Đạp xe"


def test_it_nhat_2_buoi_suc_manh_moi_tuan():
    for prefs in ([], ["Bóng đá"], ["Gym, tập tạ"]):
        result = build(exercise_preferences=prefs)
        strength_days = [d for d in train(result)
                         if any(a["name"] in exercise_schedule.STRENGTH for a in d["activities"])]
        assert len(strength_days) >= 2, prefs


def test_nguoi_it_van_dong_bat_dau_thap_roi_tang_dan():
    result = build(days=42, activity_level_id=1)
    first, last = train(result)[0], train(result)[-1]
    assert first["duration_min"] == 30
    assert last["duration_min"] == 50


def test_benh_nen_chi_dung_bai_met_duoi_6_va_bao_ly_do_bo_so_thich():
    result = build(conditions=["Tăng huyết áp"], exercise_preferences=["Bóng đá"])
    met = {e["name"]: e["met"] for e in CATALOG}
    for day in result["days"]:
        assert all(met[a["name"]] < 6 for a in day["activities"])
    assert train(result)[0]["duration_min"] <= 30
    assert any("Bóng đá" in note for note in result["meta"]["notes"])


def test_tu_65_tuoi_co_bai_thang_bang_va_khong_co_bai_va_dap_manh():
    result = build(age=70, exercise_preferences=["Nhảy dây"])
    names = [a["name"] for d in result["days"] for a in d["activities"]]
    assert {"Thái cực quyền", "Bài tập thăng bằng"} & set(names)
    assert not {"Nhảy dây", "HIIT"} & set(names)
    assert "pa-older" in result["meta"]["sources"]


def test_kcal_tinh_tu_met_va_can_nang_tong_khop_cac_hoat_dong():
    day = train(build(exercise_preferences=["Đạp xe"]))[0]
    main = day["activities"][0]
    assert main["calories_kcal"] == round(7.5 * 3.5 * 70 / 200 * main["duration_min"])
    assert day["calories_kcal"] == sum(a["calories_kcal"] for a in day["activities"])
    assert day["duration_min"] == sum(a["duration_min"] for a in day["activities"])


def test_ngay_nghi_va_ngay_nhe_la_tuy_chon():
    for day in build()["days"]:
        assert day["optional"] == (day["type"] != "TRAIN")
        if day["type"] == "REST":
            assert (day["duration_min"], day["calories_kcal"], day["activities"]) == (0, 0, [])
        if day["type"] == "LIGHT":
            assert day["duration_min"] == 20 and len(day["activities"]) == 1


def test_moi_nguon_deu_co_trong_kho_va_co_trich_dan():
    for goal in ("LOSE_WEIGHT", "MAINTAIN", "GAIN_MUSCLE", "GAIN_WEIGHT"):
        result = build(goal=goal, age=70)
        for sid in result["meta"]["sources"]:
            source = source_library.get_source(sid)
            assert source and source["title"] and source["publisher"], sid


def test_ngay_nghi_hoac_tuy_chon_khong_can_tick_van_dong():
    day = {"meals": [{}, {}, {}], "exercise": {"name": "Ngày nghỉ", "type": "REST", "optional": True}}
    assert plan_progress.day_goal_met(day, ["meal:0", "meal:1", "meal:2"], 0, 2000)


def test_kiem_tra_an_toan_xet_tung_hoat_dong():
    meals = [{"type": t, "name": f"Món {t}", "kcal": 600} for t in ("Sáng", "Trưa", "Tối")]
    schedule = build(conditions=["Tăng huyết áp"])["days"]
    content = {"days": [{"meals": meals, "exercise": ex} for ex in schedule]}
    gp = guardrails.GuardProfile(conditions=("Tăng huyết áp",), allergens=())
    ok, reasons, _ = guardrails.validate_plan_for_activation(
        content, gp, target_kcal=1800, exercises_catalog=CATALOG, allow_exercise_fallback=False)
    assert ok, reasons
    content["days"][0]["exercise"]["activities"][0]["name"] = "Chạy bộ"
    ok, reasons, _ = guardrails.validate_plan_for_activation(
        content, gp, target_kcal=1800, exercises_catalog=CATALOG, allow_exercise_fallback=False)
    assert not ok and reasons[0]["code"] == "EXERCISE_UNSAFE"
