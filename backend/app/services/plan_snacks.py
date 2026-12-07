"""Bữa phụ tùy chọn trong lộ trình: danh sách đã ăn, gợi ý từ kho, và năng lượng bù khi bỏ bữa chính."""
from app.models import Food, MealLog
from app.services import food_preferences, guardrails, plan_progress

MAX_SNACK_KCAL = 300


def _suggestion_reason(food, profile):
    names = " ".join([str(food.name), *(c.get("name", "") for c in food.components or [])])
    warnings = guardrails.check_food_text(names, profile)
    if warnings:
        return warnings[0]["message"]
    if profile.allergens and not food.components:
        return "Món này thiếu thông tin thành phần để kiểm tra dị ứng."
    if food_preferences.match_food_codes(names, profile.food_dislikes):
        return "Món có trong danh sách không ăn của bạn."
    return None


def view(db, user, plan_id, day):
    today = plan_progress.today_vn()
    plan, _, _, template, _ = plan_progress._context(db, user, plan_id, day, today)
    profile = guardrails.profile_from_user(user)
    logs = (db.query(MealLog).filter(MealLog.user_id == user.id, MealLog.log_date == day,
                                     MealLog.meal_type == "SNACK").order_by(MealLog.logged_at).all())
    foods = (db.query(Food).filter(Food.calories_kcal <= MAX_SNACK_KCAL,
                                   (Food.created_by.is_(None)) | (Food.created_by == user.id))
             .order_by((Food.created_by == user.id).desc().nulls_last(), Food.name).limit(60).all())
    planned = [m for m in (template.get("meals") or [])[3:] if isinstance(m, dict) and m.get("name")]
    return {
        "logged": [{"id": row.id, "name": row.item_name_snapshot or "Bữa phụ", "kcal": float(row.calories_kcal),
                    "from_plan": row.source_type == "PLAN"} for row in logs],
        "planned": [{"name": m["name"], "kcal": float(m.get("kcal") or 0)} for m in planned],
        "suggestions": [{"food_id": str(f.id), "name": f.name, "kcal": float(f.calories_kcal),
                         "serving": f.serving_desc, "mine": f.created_by == user.id,
                         "reason": _suggestion_reason(f, profile)} for f in foods],
    }
