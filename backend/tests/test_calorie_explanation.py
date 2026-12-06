"""Giá trị đối chiếu cho popup giải thích, không cần DB hay mô hình AI."""
from datetime import date
import pytest
from app.services import calorie


@pytest.mark.parametrize('gender,age,height,weight,multiplier,goal,expected', [
    ('MALE', 22, 190, 70, 1.55, 'MAINTAIN', 2762),
    ('FEMALE', 26, 170, 70, 1.55, 'MAINTAIN', 2280),
    ('OTHER', 26, 170, 70, 1.55, 'MAINTAIN', 2280),
    ('FEMALE', 32, 160, 60, 1.2, 'LOSE_WEIGHT', 1200),
    ('MALE', 45, 165, 50, 1.2, 'LOSE_WEIGHT', 1500),
    ('MALE', 30, 175, 70, 1.375, 'GAIN_MUSCLE', 2567),
    ('MALE', 30, 175, 70, 1.375, 'GAIN_WEIGHT', 2667),
])
def test_formula_matches_popup(monkeypatch, gender, age, height, weight, multiplier, goal, expected):
    monkeypatch.setattr(calorie, 'calc_age', lambda _: age)
    assert calorie.daily_calorie_target(gender, date(2000, 1, 1), height, weight, multiplier, goal) == expected


def test_expert_target_is_not_replaced_by_reference_formula():
    from types import SimpleNamespace
    assert calorie.resolve_calorie_target('MALE', date(2000, 1, 1), 190, 70, 1.55, 'MEDICAL',
               directive=SimpleNamespace(approved_kcal_target=2100)) == 2100
