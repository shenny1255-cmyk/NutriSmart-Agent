from types import SimpleNamespace

import pytest

from app.services import guardrails, plan_meals


def test_macros_preserve_missing_data_and_handle_quantities():
    meal = plan_meals.describe({"name": "Cơm trắng [150g] + Món chưa có bảng [50g]", "kcal": 420})
    assert meal["kcal"] == 420
    assert meal["nutrition"]["carb_g"] > 0
    assert "carb_g" in meal["nutrition_partial"]
    assert plan_meals._components("Cơm trắng [150,5g]") == [("Cơm trắng", 150.5)]
    unknown = plan_meals.describe({"name": "Cơm trắng [1 chén]"})
    assert all(value is None for value in unknown["nutrition"].values())


def test_replaces_only_selected_meal_and_rejects_stale_or_unsafe_swap(monkeypatch):
    def breakfast(name):
        return {"type": "sáng", "name": name, "kcal": 500}

    original = breakfast("Bánh mì [130g bánh mì]")
    unsafe = breakfast("Xôi đậu xanh [150g gạo nếp]")
    replacement = breakfast("Cơm trắng [150g] + Đậu hũ [150g]")
    regular = [{"type": "trưa", "name": "Trưa", "kcal": 650},
               {"type": "tối", "name": "Tối", "kcal": 650}]
    plan = SimpleNamespace(id="plan", content={"schedule_version": 1, "days": [
        {"meals": [original, *regular]}, {"meals": [unsafe, *regular]}, {"meals": [replacement, *regular]},
    ]})
    user = SimpleNamespace(id="user", profile=None)
    profile = guardrails.GuardProfile(conditions=("Đái tháo đường típ 2",), daily_kcal_target=1800)
    monkeypatch.setattr(plan_meals, "_swap_context", lambda *args, **kwargs: (
        plan, plan.content["days"][0]["meals"], 0, profile,
    ))
    history = []
    monkeypatch.setattr(plan_meals.audit, "write_audit", lambda *args, **kwargs: history.append(kwargs))
    today = plan_meals.plan_progress.today_vn()

    preview = plan_meals.options(None, user, "plan", today, 0)
    assert preview["choices"][0]["meal"]["name"] == replacement["name"]
    assert "bệnh nền" in preview["choices"][1]["reason"]
    with pytest.raises(ValueError, match="bệnh nền"):
        plan_meals.apply(None, user, "plan", today, 0, 1, preview["current_token"], plan_meals._token(unsafe))
    assert not history

    saved = plan_meals.apply(None, user, "plan", today, 0, 2, preview["current_token"], plan_meals._token(replacement))
    assert saved["meal"]["nutrition"]["protein_g"] > 0
    assert plan.content["days"][0]["meals"] == [replacement, *regular]
    assert plan.content["days"][1]["meals"][0] == unsafe
    assert history[0]["before"]["meal"] == original
    with pytest.raises(RuntimeError, match="đã thay đổi"):
        plan_meals.apply(None, user, "plan", today, 0, 2, preview["current_token"], plan_meals._token(replacement))


def test_allergy_and_missing_ingredients_are_rejected():
    candidate = {"name": "Tôm luộc [100g tôm]", "kcal": 400}
    profile = guardrails.GuardProfile(allergens=("Tôm",), daily_kcal_target=1800)
    assert "dị ứng" in plan_meals._rejection(candidate, [], 0, profile)
    candidate["name"] = "Món tự nhập chưa có nguyên liệu"
    assert "thiếu thông tin thành phần" in plan_meals._rejection(candidate, [], 0, profile)


def test_scope_all_ap_dung_cho_cac_ngay_tuong_lai_co_cung_mon(monkeypatch):
    from datetime import timedelta

    def breakfast(name):
        return {"type": "sáng", "name": name, "kcal": 500}

    original = breakfast("Bánh mì [130g bánh mì]")
    replacement = breakfast("Cơm trắng [150g] + Đậu hũ [150g]")
    other = breakfast("Phở bò [300g]")
    regular = [{"type": "trưa", "name": "Trưa", "kcal": 650}, {"type": "tối", "name": "Tối", "kcal": 650}]
    today = plan_meals.plan_progress.today_vn()
    plan = SimpleNamespace(id="plan", start_date=today, content={"schedule_version": 1, "days": [
        {"meals": [original, *regular]}, {"meals": [original, *regular]},
        {"meals": [other, *regular]}, {"meals": [replacement, *regular]},
    ]})
    user = SimpleNamespace(id="user", profile=None)
    profile = guardrails.GuardProfile(conditions=(), daily_kcal_target=1800)
    monkeypatch.setattr(plan_meals, "_swap_context", lambda *a, **k: (plan, plan.content["days"][0]["meals"], 0, profile))
    monkeypatch.setattr(plan_meals.audit, "write_audit", lambda *a, **k: None)

    token = plan_meals._token(original)
    result = plan_meals.apply(None, user, "plan", today, 0, 3, token, plan_meals._token(replacement), scope="ALL")
    assert result["replaced_days"] == 2
    assert plan.content["days"][0]["meals"][0] == replacement
    assert plan.content["days"][1]["meals"][0] == replacement   # cùng món -> đổi theo
    assert plan.content["days"][2]["meals"][0] == other          # món khác -> giữ nguyên
