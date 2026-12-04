from types import SimpleNamespace
import pytest
from app.services import custom_plan_meal, plan_meals


def test_ai_components_are_signed_and_only_grams_can_change(monkeypatch):
    user = SimpleNamespace(id="user")
    meals = [{"name": "Món cũ", "kcal": 500, "type": "trưa"}]
    monkeypatch.setattr(plan_meals, "_swap_context", lambda *a, **k: (None, meals, 0, None))
    monkeypatch.setattr(custom_plan_meal.llm, "chat", lambda *a, **k:
        '{"components":[{"name":"cơm trắng","grams":150,"kcal_per_100g":130,"protein_per_100g":3,"carb_per_100g":28,"fat_per_100g":1}]}')
    result = custom_plan_meal.analyze(None, user, "plan", __import__("datetime").date(2026, 12, 4), 0, "Cơm")
    captured = {}
    def apply(*a, **kwargs):
        captured.update(kwargs["custom"])
        return captured
    monkeypatch.setattr(plan_meals, "apply", apply)
    date = __import__("datetime").date(2026, 12, 4)
    saved = custom_plan_meal.save(None, user, "plan", date, 0, result["analysis_token"], [300])
    assert saved["nutrition"]["carb_g"] > 0
    assert saved["components"][0]["grams"] == 300
    with pytest.raises(PermissionError):
        custom_plan_meal.save(None, SimpleNamespace(id="other"), "plan", date, 0, result["analysis_token"], [300])
    with pytest.raises(ValueError):
        custom_plan_meal.save(None, user, "plan", date, 0, result["analysis_token"], [float("nan")])
