import hashlib
import json
import math
import re
from dataclasses import replace
from datetime import timedelta
from functools import lru_cache

from app.models import MealLog, NutritionPlan, PlanDailyProgress
from app.services import audit, food_preferences, guardrails, plan_access, plan_progress, portion, weighted_schedule

NUTRIENTS = ("protein_g", "carb_g", "fat_g", "fiber_g")
_PART = re.compile(r"([^\[\]]+)\s*\[([^\[\]]+)\]")
_WEIGHT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:g|gram)\b", re.IGNORECASE)


def _components(name):
    # Chỉ dùng khẩu phần đã ghi bằng gram, không tự quy đổi chén, thìa hoặc suất.
    if not name or _PART.sub("", name).strip(" +"):
        return []
    output = []
    for title, group in _PART.findall(name):
        parts = re.split(r"(?<!\d),|,(?!\d)", group)
        for part in parts:
            weight = _WEIGHT.search(part)
            if weight is None or len(_WEIGHT.findall(part)) != 1:
                return []
            grams = float(weight[1].replace(",", "."))
            ingredient = (part[:weight.start()] + part[weight.end():]).strip(" :-")
            if not 0 < grams <= portion.MAX_GRAMS or (not ingredient and len(parts) != 1):
                return []
            output.append((ingredient or title.strip(" +"), grams))
    return output


@lru_cache(maxsize=4096)
def _estimated_macros(name):
    components = _components(name)
    refs = [(portion.component_reference(item), grams) for item, grams in components]
    values = []
    for key in NUTRIENTS:
        known = [float(ref[0][key]) * ref[1] * grams / 100
                 for ref, grams in refs if ref is not None and ref[0].get(key) is not None]
        values.append((key, round(sum(known), 1) if known else None, len(known) < len(refs)))
    return tuple(values)


def describe(meal):
    estimates = _estimated_macros(str(meal.get("name") or ""))
    nutrition = dict(meal.get('nutrition') or {})
    partial = set(meal.get('nutrition_partial') or [])
    components = meal.get('components') or []
    for key, value, incomplete in estimates:
        if nutrition.get(key) is not None:
            continue
        if components:
            known = [c for c in components if (c.get('per_100g') or {}).get(key) is not None]
            value = round(sum(c['per_100g'][key] * c['grams'] / 100 for c in known), 1) if known else None
            incomplete = len(known) < len(components)
        nutrition[key] = value
        if value is not None and incomplete:
            partial.add(key)
    return {**meal, 'nutrition':nutrition, 'nutrition_partial':sorted(partial)}


def with_nutrition(content):
    if not isinstance(content, dict) or not isinstance(content.get("days"), list):
        return content
    return {**content, "days": [
        {**day, "meals": [describe(m) if isinstance(m, dict) else m for m in day["meals"]]}
        if isinstance(day, dict) and isinstance(day.get("meals"), list) else day
        for day in content["days"]
    ]}


def _token(meal):
    return hashlib.sha256(json.dumps(meal, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _kcal(meal):
    try:
        value = float(meal.get("kcal"))
        return value if math.isfinite(value) and value > 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def _rejection(candidate, meals, slot, profile):
    name = str(candidate.get("name") or "").strip()
    if not name or not _kcal(candidate):
        return "Món này thiếu tên hoặc năng lượng. Vui lòng chọn món khác."
    warnings = guardrails.check_food_text(name, profile)
    if warnings:
        return warnings[0]["message"]
    if profile.allergens and not candidate.get("components") and not _components(name):
        return "Món này thiếu thông tin thành phần để kiểm tra dị ứng. Vui lòng chọn món khác."
    if food_preferences.match_food_codes(name, profile.food_dislikes):
        return "Món có trong danh sách không ăn của bạn. Vui lòng chọn món khác."
    total = sum(_kcal(m) for index, m in enumerate(meals) if index != slot) + _kcal(candidate)
    warnings = guardrails.check_day_kcal(total, profile)
    if warnings:
        return warnings[0]["message"]
    target = profile.daily_kcal_target
    if target and total < target * (1 - guardrails.KCAL_DEVIATION_RATIO):
        return "Món này làm tổng năng lượng ngày thấp hơn phạm vi của lộ trình. Vui lòng chọn món khác."
    return None


def _future_context(db, user, plan_id, date, lock):
    """Ngày tương lai chưa có Đợt/tiến độ riêng: chỉ cần lộ trình ACTIVE của chính người dùng."""
    query = db.query(NutritionPlan).filter(NutritionPlan.id == plan_id, NutritionPlan.user_id == user.id)  # type: ignore
    if lock:
        query = query.populate_existing().with_for_update()
    plan = query.first()
    if plan is None:
        raise LookupError("Không tìm thấy lộ trình")
    access = plan_access.get_plan_access(db, user, plan=plan)
    if not access["can_use_current_plan"]:
        raise PermissionError(access["message"] or "Lộ trình hiện tại đang bị khóa theo quy trình duyệt y tế.")
    content = plan.content or {}
    if plan.status != "ACTIVE" or content.get("schedule_version") != 1:
        raise RuntimeError("Chỉ có thể đổi món trong lộ trình theo ngày đang hoạt động.")
    if plan_access.active_directive(db, user.id):
        raise PermissionError("Lộ trình này cần chuyên viên duyệt thay đổi món ăn.")
    index = (date - plan.start_date).days
    if not 0 <= index < len(content["days"]):
        raise ValueError("Ngày này chưa có thực đơn.")
    return plan, content["days"][index], index


def _swap_context(db, user, plan_id, date, slot, *, lock=False):
    today = plan_progress.today_vn()
    if date < today:
        raise ValueError("Chỉ đổi món chưa hoàn thành từ hôm nay trở đi.")
    if date > today:
        plan, day, index = _future_context(db, user, plan_id, date, lock)
        meals = day.get("meals") or []
        if slot not in range(min(3, len(meals))) or not isinstance(meals[slot], dict):
            raise LookupError("Không tìm thấy bữa ăn.")
        profile = replace(guardrails.profile_from_user(user), daily_kcal_target=plan.daily_kcal_target)
        return plan, meals, index, profile
    plan, checkin, _, day, index = plan_progress._context(db, user, plan_id, date, today, lock_plan=lock)
    content = plan.content or {}
    if plan.status != "ACTIVE" or content.get("schedule_version") != 1:
        raise RuntimeError("Chỉ có thể đổi món trong lộ trình theo ngày đang hoạt động.")
    # Người dùng tự sửa món là thay đổi nhỏ, không cần duyệt lại; chỉ lộ trình theo chỉ định y tế mới bị khóa.
    if plan_access.active_directive(db, user.id):
        raise PermissionError("Lộ trình này cần chuyên viên duyệt thay đổi món ăn.")
    if not 0 <= (date - plan.start_date).days < len(content["days"]):
        raise ValueError("Ngày này chưa có thực đơn.")
    meals = day.get("meals") or []
    if slot not in range(min(3, len(meals))) or not isinstance(meals[slot], dict):
        raise LookupError("Không tìm thấy bữa ăn.")
    progress = db.query(PlanDailyProgress).filter_by(checkin_id=checkin.id, progress_date=date).first()
    if progress and (progress.status == "COMPLETED" or f"meal:{slot}" in progress.checked_items):
        raise RuntimeError("Bữa ăn đã hoàn thành hoặc đã có trong Nhật ký.")
    if db.query(MealLog.id).filter_by(
        user_id=user.id, log_date=date, meal_type=plan_progress._meal_type(meals[slot].get("type", ""))
    ).first():
        raise RuntimeError("Bữa ăn đã có trong Nhật ký.")
    profile = replace(guardrails.profile_from_user(user), daily_kcal_target=plan.daily_kcal_target)
    return plan, meals, index, profile


def _options(days, meals, index, slot, profile):
    options = []
    seen = set()
    original = meals[slot]
    for source_index, day in enumerate(days):
        candidates = day.get("meals") or []
        if source_index == index or slot >= len(candidates):
            continue
        candidate = candidates[slot]
        if not isinstance(candidate, dict) or plan_progress._meal_type(candidate.get("type", "")) != plan_progress._meal_type(original.get("type", "")):
            continue
        key = (str(candidate.get("name") or "").strip().casefold(), _kcal(candidate))
        if key in seen or not key[0] or key[0] == str(original.get("name") or "").strip().casefold():
            continue
        seen.add(key)
        options.append({"source_index": source_index, "token": _token(candidate),
                        "meal": describe(candidate), "reason": _rejection(candidate, meals, slot, profile)})
    return sorted(options, key=lambda option: (bool(option["reason"]), abs(_kcal(option["meal"]) - _kcal(original))))


def options(db, user, plan_id, date, slot):
    plan, meals, index, profile = _swap_context(db, user, plan_id, date, slot)
    choices = _options(plan.content["days"], meals, index, slot, profile)
    return {"current": describe(meals[slot]), "current_token": _token(meals[slot]),
            "day_kcal": sum(map(_kcal, meals)), "choices": choices}


def apply(db, user, plan_id, date, slot, source_index, current_token, candidate_token, *, custom=None, scope="DAY"):
    plan, meals, index, profile = _swap_context(db, user, plan_id, date, slot, lock=True)
    original = meals[slot]
    days = list(plan.content["days"])
    if _token(original) != current_token:
        raise RuntimeError("Bữa ăn đã thay đổi. Vui lòng mở lại danh sách món.")
    choice = next((item for item in _options(days, meals, index, slot, profile)
                   if item["source_index"] == source_index and item["token"] == candidate_token), None)
    if custom is not None:
        choice = {"reason": _rejection(custom, meals, slot, profile)}
    if not choice:
        raise RuntimeError("Món thay thế đã thay đổi. Vui lòng mở lại danh sách món.")
    if choice["reason"]:
        raise ValueError(choice["reason"])
    replacement = custom if custom is not None else days[source_index]["meals"][slot]
    new_meals = list(meals)
    new_meals[slot] = replacement
    days[index] = {**days[index], "meals": new_meals}
    replaced_days = [index]
    if scope == "ALL":
        # Áp dụng cho mọi ngày từ hôm nay trở đi đang có đúng món này ở cùng bữa; ngày không hợp lệ thì giữ nguyên.
        original_name = str(original.get("name") or "").strip().casefold()
        today = plan_progress.today_vn()
        for other in range(len(days)):
            if other == index or plan.start_date + timedelta(days=other) < today:
                continue
            other_meals = list(days[other].get("meals") or [])
            if slot >= len(other_meals) or not isinstance(other_meals[slot], dict):
                continue
            if str(other_meals[slot].get("name") or "").strip().casefold() != original_name:
                continue
            if _rejection(replacement, other_meals, slot, profile):
                continue
            other_meals[slot] = replacement
            days[other] = {**days[other], "meals": other_meals}
            replaced_days.append(other)
    content = {**plan.content, "days": days}
    previous_meta = content.get("meta") or {}
    prefs, reasons = food_preferences.filter_conflicting_preferences(
        food_preferences.normalize_valid_codes(getattr(user.profile, "food_preferences", None)),
        profile.allergens, profile.food_dislikes, conditions=profile.conditions,
    )
    exercise_prefs = [*(getattr(user.profile, "exercise_preferences", None) or []),
                      *(getattr(user.profile, "custom_exercise_preferences", None) or [])]
    content["meta"] = food_preferences.compute_plan_meta(
        days, active_food_prefs=prefs, exercise_prefs=exercise_prefs, reasons=reasons,
        fallback_used=previous_meta.get("fallback_used", False),
        dislike_violations_fixed=previous_meta.get("dislike_violations_fixed", 0),
    )
    if isinstance(content.get("allocation"), dict):
        names = [meal["name"] for day in days for meal in day["meals"]]
        keys = {weighted_schedule.meal_key(name) for name in names}
        content["allocation"] = {
            **content["allocation"],
            "meal_preference_actual": round(sum(weighted_schedule.matches(name, prefs) for name in names) / len(names), 4),
            "repeated_meals": len(names) - len(keys),
        }
    plan.content = content
    audit.write_audit(db, user.id, "UPDATE", "nutrition_plans", str(plan.id),
                      before={"day": date.isoformat(), "slot": slot, "meal": original},
                      after={"day": date.isoformat(), "slot": slot, "meal": replacement})
    return {"day_index": index, "meal": describe(replacement), "scope": scope, "replaced_days": len(replaced_days)}
