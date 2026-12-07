from types import SimpleNamespace

import pytest

from app.services import custom_plan_meal, food_library, guardrails, ingredient_estimate, plan_meals, plan_progress


def test_old_plan_meal_with_unitless_parts_now_has_nutrition():
    meal = plan_meals.describe({"name": "Miến gà [60g miến dong, 80g ức gà xé, 250ml nước dùng, hành ngò]", "kcal": 400})
    assert meal["nutrition"]["protein_g"] > 0
    assert "protein_g" in meal["nutrition_partial"]
    eggs = plan_meals.describe({"name": "Trứng hấp [2 quả trứng gà]", "kcal": 160})
    assert eggs["nutrition"]["protein_g"] > 10


def test_remove_one_ingredient_keeps_the_dish():
    meal = {"type": "sáng", "name": "Bánh mì [100g bánh mì, 30g đậu phộng, 50g dưa leo]", "kcal": 450}
    items = plan_meals.ingredients(meal)
    assert [i["name"] for i in items] == ["bánh mì", "đậu phộng", "dưa leo"]
    result = plan_meals.without_ingredients(meal, [1])
    assert result["name"] == "Bánh mì [100g bánh mì, 50g dưa leo]"
    assert 0 < result["kcal"] < 450
    assert result["removed"] == ["đậu phộng"]
    with pytest.raises(ValueError, match="bỏ hết"):
        plan_meals.without_ingredients(meal, [0, 1, 2])
    # Bỏ đúng chất gây dị ứng thì món hết bị chặn, kể cả khi năng lượng ngày thấp đi.
    profile = guardrails.GuardProfile(allergens=("Đậu phộng",), daily_kcal_target=2000)
    others = [meal, {"kcal": 600}, {"kcal": 600}]
    assert plan_meals._rejection(meal, others, 0, profile)
    assert plan_meals._rejection(result, others, 0, profile, reduced=True) is None


def test_zero_gram_means_removed_component():
    items = [{"name": "a", "grams": 100}, {"name": "b", "grams": 20}]
    assert custom_plan_meal._final_components(items, [150, 0]) == [{"name": "a", "grams": 150}]
    with pytest.raises(ValueError):
        custom_plan_meal._final_components(items, [0, 0])
    with pytest.raises(ValueError):
        custom_plan_meal._final_components(items, [0.5, 10])


def _food(name, kcal, protein=0, carb=0, fat=0, fiber=None):
    return SimpleNamespace(name=name, calories_kcal=kcal, protein_g=protein, carb_g=carb, fat_g=fat,
                           fiber_g=fiber, components=None, serving_gram=None)


def test_food_library_fills_only_missing_values():
    unknown = _food("Bánh mì trứng", 350)
    assert food_library.fill(unknown)
    assert unknown.protein_g > 0 and unknown.carb_g > 0 and unknown.fiber_g is not None and unknown.components
    known = _food("Phở bò", 430, 25, 55, 12)
    assert food_library.fill(known)
    assert (known.protein_g, known.carb_g, known.fat_g) == (25, 55, 12)
    assert not food_library.fill(_food("Món lạ chưa có công thức", 300))


def test_every_recipe_ingredient_has_reference_data():
    missing = [n for recipe in food_library.RECIPES.values() for n, _ in recipe if ingredient_estimate.per_100g(n) is None]
    assert not missing


def test_skipped_meal_can_be_covered_by_snacks():
    day = {"meals": [{}, {}, {}], "exercise": {"name": "Đi bộ"}}
    assert plan_progress.day_goal_met(day, ["meal:0", "meal:1", "meal:2", "exercise"], 0, 2000)
    assert plan_progress.day_goal_met(day, ["meal:0", "meal:1", "exercise"], 1800, 2000)
    assert not plan_progress.day_goal_met(day, ["meal:0", "meal:1", "exercise"], 1700, 2000)
    assert not plan_progress.day_goal_met(day, ["meal:0", "meal:1"], 2500, 2000)
