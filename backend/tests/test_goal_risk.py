import pytest
from app.services import goal_risk as gr


def test_giam_can_dai_hon_khuyen_nghi_la_xanh():
    r = gr.assess_goal("LOSE_WEIGHT", 70, 65, 12, 170)   # 0,42 kg/tuần
    assert r["level"] == "GREEN" and not r["blocked"] and not r["requires_acceptance"]


def test_giam_can_nhanh_vua_la_vang():
    r = gr.assess_goal("LOSE_WEIGHT", 80, 72, 10, 175)   # 0,8 kg/tuần
    assert r["level"] == "YELLOW" and r["requires_acceptance"] and not r["blocked"]
    assert r["recommended_weeks"] == 16


def test_giam_can_qua_nhanh_la_do_va_chan():
    r = gr.assess_goal("LOSE_WEIGHT", 80, 70, 4, 175)    # 2,5 kg/tuần
    assert r["level"] == "RED" and r["blocked"]


def test_bmi_muc_tieu_thieu_can_la_do():
    r = gr.assess_goal("LOSE_WEIGHT", 55, 48, 52, 170)   # BMI 16,6, tốc độ chậm
    assert r["level"] == "RED" and "bmi-classification" in r["sources"]


def test_tang_can_nguong():
    assert gr.assess_goal("GAIN_WEIGHT", 55, 59, 10)["level"] == "GREEN"      # 0,4
    assert gr.assess_goal("GAIN_WEIGHT", 55, 58, 6)["level"] == "YELLOW"      # 0,5
    assert gr.assess_goal("GAIN_WEIGHT", 55, 62, 4)["level"] == "RED"         # 1,75


def test_sai_huong_bi_tu_choi():
    with pytest.raises(gr.GoalRiskError):
        gr.assess_goal("LOSE_WEIGHT", 70, 75, 10)
    with pytest.raises(gr.GoalRiskError):
        gr.assess_goal("GAIN_WEIGHT", 70, 65, 10)
    with pytest.raises(gr.GoalRiskError):
        gr.assess_goal("LOSE_WEIGHT", 70, 65, 0)


def test_duy_tri_khong_can_muc_tieu():
    assert gr.assess_goal("MAINTAIN", 70, None, 4)["level"] == "GREEN"


def test_recommended_weeks_va_goal_achieved():
    assert gr.recommended_weeks("LOSE_WEIGHT", 70, 65) == 10
    assert gr.goal_achieved("LOSE_WEIGHT", 70, 64.9, 65)
    assert not gr.goal_achieved("GAIN_WEIGHT", 55, 57, 60)


def test_canh_bao_benh_nen_co_nguon_noi_bo():
    from app.services import guardrails, source_library
    warning = guardrails._w("WARNING", "CONDITION", "x", source="Bộ Y tế - QĐ 5481/QĐ-BYT, đái tháo đường típ 2")
    assert warning["source_id"] == "cond-diabetes"
    assert source_library.get_source("cond-diabetes")["highlight"] in source_library.get_source("cond-diabetes")["content"]
    assert guardrails._w("DANGER", "KCAL_LOW", "x")["source_id"] == "min-energy-intake"
    for source in source_library.SOURCES.values():
        assert source["highlight"] in source["content"], source["id"]
