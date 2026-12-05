"""Chất xơ đi xuyên suốt phép tính, giữ thiếu dữ liệu khác với 0."""
from app.services import portion, gemini_vision
from app.schemas import MealLogIn, FoodOut


def test_fiber_scales_with_grams_and_missing_is_not_zero():
    component = {'grams':150, 'per_100g':dict(energy_kcal=100,protein_g=2,carb_g=20,fat_g=1,fiber_g=3)}
    assert portion.totals([component])['fiber_g'] == 4.5
    component['per_100g']['fiber_g'] = None
    assert portion.totals([component])['fiber_g'] is None
    component['per_100g']['fiber_g'] = 0
    assert portion.totals([component])['fiber_g'] == 0


def test_ai_fiber_optional_validated_and_serialized():
    raw = dict(is_food_image=True,food_probability=.9,food_name='Salad rau',calories_kcal=100,protein_g=2,carb_g=20,fat_g=1,fiber_g=4)
    assert gemini_vision.normalize_food_analysis(raw)['fiber_g'] == 4
    assert MealLogIn(food_name='Salad rau',calories_kcal=100,fiber_g=4).fiber_g == 4
    assert 'fiber_g' in FoodOut.model_fields


def test_unknown_ai_component_fiber_is_not_invented():
    raw=dict(kcal_per_100g=100,protein_per_100g=2,carb_per_100g=20,fat_per_100g=1)
    assert portion._ai_per_100g(raw)['fiber_g'] is None
    assert portion._ai_per_100g({**raw,'fiber_per_100g':3})['fiber_g'] == 3
