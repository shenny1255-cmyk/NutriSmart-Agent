import json
from datetime import date

import pytest

from app.database import SessionLocal
from tests.test_plan_progress import _create_program, _progress_schema_up


@pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL")
def test_remove_ingredient_custom_snack_library_and_day_goal(monkeypatch):
    from app.models import Food
    from app.services import custom_plan_meal, llm, plan_meals, plan_progress, plan_snacks

    db = SessionLocal()
    try:
        user, plan, _ = _create_program(db)
        today = date.today()
        days = [dict(d) for d in plan.content["days"]]
        days[0]["meals"][0] = {"type": "Sáng", "name": "Bánh mì [100g bánh mì, 30g đậu phộng, 50g dưa leo]", "kcal": 450}
        days[0]["meals"][1] = {"type": "Trưa", "name": "Cơm gà", "kcal": 900}
        plan.content = {**plan.content, "schedule_version": 1, "days": days}
        db.commit()

        view = plan_meals.ingredient_view(db, user, plan.id, today, 0)
        assert len(view["items"]) == 3
        changed = plan_meals.remove_ingredients(db, user, plan.id, today, 0, view["current_token"], [1])
        db.commit()
        assert changed["meal"]["removed"] == ["đậu phộng"]
        db.refresh(plan)
        assert "đậu phộng" not in plan.content["days"][0]["meals"][0]["name"]

        name = f"Bánh chuối thử {user.id}"
        monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"components": [
            {"name": "chuối", "grams": 100, "kcal_per_100g": 90, "protein_per_100g": 1,
             "carb_per_100g": 20, "fat_per_100g": 0, "fiber_per_100g": 2}]}))
        analysis = custom_plan_meal.analyze_snack(db, user, plan.id, today, name)
        saved = custom_plan_meal.save_snack(db, user, plan.id, today, analysis["analysis_token"], [750])
        db.commit()
        snacks = plan_snacks.view(db, user, plan.id, today)
        assert [row["id"] for row in snacks["logged"]] == [saved["id"]]
        food = db.query(Food).filter(Food.name == name).one()
        assert food.created_by == user.id and food.components
        # Món tự thêm có mặt trong danh sách đổi món của chính người đó.
        choices = plan_meals.options(db, user, plan.id, today, 1)["choices"]
        assert any(c.get("library") and c["meal"]["name"].startswith(name) for c in choices)

        # Bỏ bữa tối: hai bữa chính + bữa phụ đủ năng lượng thì vẫn đạt ngày.
        done = plan_progress.complete_progress(db, user, plan.id, today, ["meal:0", "meal:1", "exercise"])
        db.commit()
        assert done["goal_met"] is True
    finally:
        db.close()
