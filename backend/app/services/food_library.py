"""Kho món ăn: bổ sung dinh dưỡng chi tiết cho món cũ và lưu món người dùng tự thêm."""
from sqlalchemy import func

from app.models import Food
from app.services import ingredient_estimate, portion

USER_SOURCE = "Người dùng nhập"
MACROS = ("protein_g", "carb_g", "fat_g")

# Công thức khẩu phần tham khảo (gram) cho các món có sẵn trong kho, tra theo Bảng thành phần 2007.
RECIPES = {
    "bánh cuốn": [("bánh phở", 200), ("thịt heo nạc", 60), ("giá", 50), ("dầu ăn", 5)],
    "bánh mì đen": [("bánh mì đen", 40)],
    "bánh mì thịt": [("bánh mì", 100), ("thịt heo", 60), ("dưa leo", 40), ("cà rốt", 20)],
    "bánh mì trứng": [("bánh mì", 90), ("trứng", 50), ("dưa leo", 30), ("dầu ăn", 5)],
    "bún bò huế": [("bún", 200), ("thịt bò", 80), ("chả lụa", 40), ("giá", 50)],
    "bún chả": [("bún", 200), ("thịt ba chỉ", 100), ("rau sống", 80), ("nước mắm", 20)],
    "cá kho tộ": [("cá", 120), ("dầu ăn", 8), ("đường", 5), ("nước mắm", 10)],
    "canh chua cá": [("cá", 80), ("cà chua", 60), ("giá", 40), ("bầu luộc", 80)],
    "cà phê sữa đá": [("sữa đặc", 40)],
    "cháo gà": [("cháo gạo", 250), ("thịt gà", 70), ("hành lá", 5)],
    "chuối": [("chuối", 120)],
    "cơm gà xối mỡ": [("cơm trắng", 220), ("thịt gà", 150), ("dầu ăn", 12), ("dưa leo", 40)],
    "cơm rang dưa bò": [("cơm trắng", 250), ("thịt bò", 80), ("dầu ăn", 15), ("rau cải luộc", 60)],
    "cơm tấm sườn": [("cơm tấm", 220), ("sườn nướng", 120), ("dưa leo", 40), ("dầu ăn", 5)],
    "cơm trắng": [("cơm trắng", 150)],
    "đậu hũ sốt cà": [("đậu hũ", 150), ("cà chua", 60), ("dầu ăn", 8)],
    "hủ tiếu": [("bánh phở", 200), ("thịt heo nạc", 70), ("tôm", 30), ("giá", 50)],
    "mì quảng": [("bánh phở", 200), ("thịt heo", 70), ("tôm", 40), ("đậu phộng", 10), ("rau sống", 60)],
    "phở bò": [("bánh phở", 200), ("thịt bò", 80), ("giá", 50), ("hành lá", 10)],
    "phở bò đặc biệt": [("bánh phở", 220), ("thịt bò", 120), ("giá", 50), ("hành lá", 10)],
    "rau muống luộc": [("rau muống", 200)],
    "salad ức gà": [("ức gà", 100), ("xà lách", 80), ("cà chua", 60), ("dầu ăn", 8)],
    "sữa chua": [("sữa chua", 100)],
    "sữa chua 100%": [("sữa chua", 100)],
    "sữa chua không đường": [("sữa chua", 100)],
    "sữa tươi không đường": [("sữa tươi", 240)],
    "táo": [("táo", 180)],
    "thịt kho trứng": [("thịt ba chỉ", 80), ("trứng", 50), ("đường", 5), ("nước mắm", 10)],
    "trà sữa trân châu": [("sữa đặc", 60), ("trân châu", 80), ("đường", 15)],
    "trứng luộc": [("trứng luộc", 55)],
    "ức gà luộc": [("ức gà luộc", 100)],
    "xôi gà": [("gạo nếp", 100), ("ức gà", 80), ("hành phi", 5)],
    "yến mạch": [],
}


def _unknown_macros(food):
    return all(not float(getattr(food, key) or 0) for key in MACROS)


def fill(food) -> bool:
    """Chỉ bổ sung chỗ còn thiếu, tỉ lệ theo kcal đã lưu; không ghi đè số đã có. → có thay đổi."""
    if food.fiber_g is not None and not _unknown_macros(food) and food.components:
        return False
    recipe = RECIPES.get(str(food.name).strip().casefold()) or []
    components = []
    for name, grams in recipe:
        per = ingredient_estimate.per_100g(name)
        if per is not None:
            components.append({"name": name, "grams": float(grams), "per_100g": per, "source": "FCT"})
    if not recipe or len(components) < len(recipe):
        return False
    totals = portion.totals(components)
    if not totals["energy_kcal"]:
        return False
    factor = float(food.calories_kcal) / totals["energy_kcal"]
    changed = False
    scaled = {key: None if totals[key] is None else round(totals[key] * factor, 2) for key in (*MACROS, "fiber_g")}
    if _unknown_macros(food) and all(scaled[key] is not None for key in MACROS):
        for key in MACROS:
            setattr(food, key, scaled[key])
        changed = True
    if food.fiber_g is None and scaled["fiber_g"] is not None:
        food.fiber_g = scaled["fiber_g"]
        changed = True
    if not food.components:
        food.components = [{**c, "grams": round(c["grams"] * factor, 1)} for c in components]
        food.serving_gram = food.serving_gram or round(sum(c["grams"] for c in food.components), 1)
        changed = True
    return changed


def backfill(db) -> int:
    return sum(fill(food) for food in db.query(Food).all())


def save_user_meal(db, user, name, components) -> Food:
    """Đưa món người dùng tự nhập vào kho. Đã có món trùng tên thì chỉ bổ sung chỗ còn thiếu."""
    name = name.strip()[:200]
    totals = portion.totals(components)
    food = db.query(Food).filter(func.lower(Food.name) == name.lower()).first()
    if food is None:
        food = Food(name=name, source=USER_SOURCE, created_by=user.id,
                    calories_kcal=totals["energy_kcal"], protein_g=totals["protein_g"], carb_g=totals["carb_g"],
                    fat_g=totals["fat_g"], fiber_g=totals["fiber_g"], components=components,
                    serving_gram=round(sum(c["grams"] for c in components), 1))
        db.add(food)
    elif food.created_by == user.id:
        food.calories_kcal, food.components = totals["energy_kcal"], components
        for key in (*MACROS, "fiber_g"):
            setattr(food, key, totals[key])
    db.flush()
    return food
