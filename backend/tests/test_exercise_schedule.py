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


GOALS = ("LOSE_WEIGHT", "MAINTAIN", "GAIN_MUSCLE", "GAIN_WEIGHT", "MEDICAL")


def strength_days(result):
    return [d for d in train(result) if any(a["kind"] == "STRENGTH" for a in d["activities"])]


def test_moi_muc_tieu_it_nhat_5_buoi_va_150_phut_moi_tuan_ngay_tu_dau():
    for goal in GOALS:
        for level in (1, 3, 5):
            sessions = train(build(goal=goal, activity_level_id=level))
            assert len(sessions) == 5, goal
            assert sum(d["duration_min"] for d in sessions) >= 150, (goal, level)


def test_so_buoi_suc_manh_theo_muc_tieu():
    expected = {"LOSE_WEIGHT": 5, "MAINTAIN": 4, "GAIN_MUSCLE": 4, "GAIN_WEIGHT": 3, "MEDICAL": 4}
    for goal, count in expected.items():
        result = build(days=14, goal=goal)
        assert len(strength_days(result)) == count * 2, goal
        assert all(len(d["activities"]) == 2 for d in train(result)), goal


def test_tang_can_tap_it_phut_hon_cac_muc_tieu_khac():
    for level in (1, 3, 5):
        gain = sum(d["duration_min"] for d in train(build(goal="GAIN_WEIGHT", activity_level_id=level)))
        assert gain <= 200, level


def test_nguon_bo_y_te_dung_dau():
    for goal in GOALS:
        assert build(goal=goal)["meta"]["sources"][0] == "pa-moh-vn"


def test_ghi_ro_phut_hieu_khi_khong_tinh_suc_manh():
    result = build(days=42, activity_level_id=1)
    met = {e["name"]: e["met"] for e in CATALOG}

    def aerobic(week):
        return sum(a["duration_min"] for d in week if d["type"] == "TRAIN"
                   for a in d["activities"] if a["kind"] == "AEROBIC" and met[a["name"]] >= 3)

    note = next(n for n in result["meta"]["notes"] if n.startswith("Phút hiếu khí"))
    assert f"{aerobic(result['days'][:7])} ở tuần đầu" in note
    assert f"{aerobic(result['days'][-7:])} ở tuần cuối" in note


def test_so_thich_chiem_70_phan_tram_moi_buoi_va_30_phan_tram_la_bai_khac():
    for day in train(build(exercise_preferences=["Đạp xe", "Cầu lông"])):
        main, support = day["activities"]
        assert main["favorite"] and main["name"] in ("Đạp xe", "Cầu lông")
        assert not support["favorite"]
        assert abs(main["duration_min"] / day["duration_min"] - 0.7) < 0.01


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
    assert first["duration_min"] == 43
    assert last["duration_min"] == 50


def test_benh_nen_chi_dung_bai_met_duoi_6_va_bao_ly_do_bo_so_thich():
    result = build(conditions=["Tăng huyết áp"], exercise_preferences=["Bóng đá"])
    met = {e["name"]: e["met"] for e in CATALOG}
    for day in result["days"]:
        assert all(met[a["name"]] < 6 for a in day["activities"])
    assert train(result)[0]["activities"][0]["duration_min"] <= 30
    assert any("Bóng đá" in note for note in result["meta"]["notes"])


def test_tu_60_tuoi_moi_tuan_3_buoi_thang_bang_2_buoi_suc_manh():
    for goal in GOALS:
        for prefs in ([], ["Đạp xe"], ["Gym, tập tạ"]):
            result = build(days=14, age=60, goal=goal, exercise_preferences=prefs)
            for week in (result["days"][:7], result["days"][7:]):
                sessions = [d for d in week if d["type"] == "TRAIN"]
                kinds = [{a["kind"] for a in d["activities"]} for d in sessions]
                assert sum("BALANCE" in k for k in kinds) >= 3, (goal, prefs)
                assert sum("STRENGTH" in k for k in kinds) >= 2, (goal, prefs)


def test_tu_60_tuoi_khong_co_bai_va_dap_manh():
    result = build(age=62, exercise_preferences=["Nhảy dây"])
    names = [a["name"] for d in result["days"] for a in d["activities"]]
    assert not {"Nhảy dây", "HIIT"} & set(names)


def test_nguon_cdc_chi_dung_tu_65_tuoi():
    assert "pa-older" not in build(age=62)["meta"]["sources"]
    assert "pa-older" in build(age=70)["meta"]["sources"]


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
    for goal in GOALS:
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


def aerobic_minutes(week):
    met = {e["name"]: e["met"] for e in CATALOG}
    return sum(a["duration_min"] for d in week if d["type"] == "TRAIN"
               for a in d["activities"] if a["kind"] == "AEROBIC" and met[a["name"]] >= 3)


def test_giam_can_va_giu_can_du_150_phut_hieu_khi_ngay_tuan_dau():
    for goal in ("LOSE_WEIGHT", "MAINTAIN"):
        for kw in ({}, {"age": 62}, {"conditions": ["Tăng huyết áp"]}, {"exercise_preferences": ["Đạp xe"]}):
            for level in (1, 3, 5):
                result = build(goal=goal, activity_level_id=level, **kw)
                assert aerobic_minutes(result["days"]) >= 150, (goal, kw, level)


def test_buoi_kem_suc_manh_dai_43_phut_con_muc_tieu_khac_giu_nguyen():
    day = train(build(goal="MAINTAIN", activity_level_id=1))[0]
    assert [a["duration_min"] for a in day["activities"]] == [30, 13]
    for goal in ("GAIN_MUSCLE", "GAIN_WEIGHT", "MEDICAL"):
        assert {d["duration_min"] for d in train(build(goal=goal, activity_level_id=1))} == {30}, goal


def test_bai_chinh_la_suc_manh_thi_khong_keo_dai_buoi():
    result = build(goal="MAINTAIN", activity_level_id=1, exercise_preferences=["Gym, tập tạ"])
    assert {d["duration_min"] for d in train(result)} == {30}


def test_ghi_chu_noi_ro_buoi_dai_hon_va_tong_phut_moi_tuan():
    result = build(days=42, activity_level_id=1)
    notes = " ".join(result["meta"]["notes"])
    first = sum(d["duration_min"] for d in train(result)[:5])
    assert f"{first} phút ở tuần đầu" in notes
    assert "Bắt đầu 30 phút mỗi buổi" not in notes

