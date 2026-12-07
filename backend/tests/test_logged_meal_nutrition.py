from types import SimpleNamespace
from app.routers.tracking import meal_log_nutrition


def test_plan_log_uses_saved_nutrients_and_does_not_double_quantity():
    name = "Món đã cá nhân hóa"
    log = SimpleNamespace(item_name_snapshot=name, quantity=2, source_type="PLAN")
    planned = [{"name": name, "nutrition": {"protein_g": 30, "carb_g": 50, "fat_g": 12, "fiber_g": 4}}]
    assert meal_log_nutrition(log, (None, None, None), planned) == {
        "protein_g": 30, "carb_g": 50, "fat_g": 12, "fiber_g": 4, "nutrition_partial": [], "components": [],
    }


def test_catalog_totals_take_priority_and_wrong_plan_meal_is_not_used():
    log = SimpleNamespace(item_name_snapshot="Tên chưa có dữ liệu", quantity=2, source_type="MANUAL")
    planned = [{"name": "Món khác", "nutrition": {"fiber_g": 20}}]
    result = meal_log_nutrition(log, (10, 20, 5), planned)
    assert (result["protein_g"], result["carb_g"], result["fat_g"]) == (20, 40, 10)
    assert result["fiber_g"] is None


def test_legacy_plan_log_estimates_only_known_components():
    log = SimpleNamespace(
        item_name_snapshot="Cơm trắng [150g] + Món chưa tra được [50g]", quantity=1, source_type="PLAN",
    )
    result = meal_log_nutrition(log, (None, None, None), [])
    assert result["carb_g"] > 0
    assert "carb_g" in result["nutrition_partial"]
