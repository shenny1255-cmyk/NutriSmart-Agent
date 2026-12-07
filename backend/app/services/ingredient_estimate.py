"""Ước tính dinh dưỡng và tách/bỏ thành phần của món ghi dạng "Tên [150g bún, 2 quả trứng gà]"."""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.services import food_composition, portion
from app.services.guardrails import _norm

ALIAS_PATH = Path(__file__).resolve().parents[2] / "data" / "plan_nutrition_aliases.json"
PART = re.compile(r"([^\[\]]+)\s*\[([^\[\]]+)\]")
_SPLIT = re.compile(r"(?<!\d),|,(?!\d)")
_WEIGHT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:g|gram)\b", re.IGNORECASE)
_EGG = re.compile(r"(\d+)\s*quả(?=\s+trứng)", re.IGNORECASE)
EGG_GRAMS = 50.0
# Thực phẩm động vật không có chất xơ: bảng để trống thì hiểu là 0.
_NO_FIBER = ("thịt", "thủy sản", "cá", "trứng", "sữa")


@lru_cache(maxsize=1)
def _aliases():
    rows = {_norm(r["name_vi"]): r for r in food_composition.load_csv()}
    data = json.loads(ALIAS_PATH.read_text(encoding="utf-8"))["aliases"]
    return {_norm(alias): (rows[_norm(name)], float(factor))
            for alias, (name, factor) in data.items() if _norm(name) in rows}


def reference(name):
    return portion.component_reference(name) or _aliases().get(_norm(name))


def per_100g(name):
    hit = reference(name)
    if hit is None:
        return None
    row, factor = hit
    values = {}
    for key in portion.NUTRIENTS:
        value = row.get(key)
        if value is None and key == "fiber_g" and any(w in str(row.get("food_group") or "").casefold() for w in _NO_FIBER):
            value = 0
        values[key] = None if value is None else round(float(value) * factor, 3)
    return values


def split(name):
    """→ [{group, title, label, name, grams}]. Rỗng nếu tên không theo dạng có ngoặc vuông."""
    if not name or PART.sub("", name).strip(" +"):
        return []
    items = []
    for group, (title, body) in enumerate(PART.findall(name)):
        title = title.strip(" +")
        parts = [p.strip() for p in _SPLIT.split(body) if p.strip()]
        for part in parts:
            weight, egg = _WEIGHT.search(part), _EGG.search(part)
            if weight:
                grams = float(weight[1].replace(",", "."))
                ingredient = (part[:weight.start()] + part[weight.end():]).strip(" :-")
            elif egg:
                grams = int(egg[1]) * EGG_GRAMS
                ingredient = (part[:egg.start()] + part[egg.end():]).strip(" :-")
            else:
                grams, ingredient = None, part
            if grams is not None and not 0 < grams <= portion.MAX_GRAMS:
                grams = None
            # Phần chỉ ghi số gram ("Cơm trắng [150g]") thì thành phần chính là tên món.
            if not ingredient or (len(parts) == 1 and ingredient.startswith(("1 ", "2 ", "200ml", "250ml"))):
                ingredient = title
            items.append({"group": group, "title": title, "label": part, "name": ingredient, "grams": grams})
    return items


def values(item):
    """Dinh dưỡng của một thành phần đã tách; None nếu thiếu gram hoặc không tra được."""
    per = per_100g(item["name"]) if item["grams"] else None
    if per is None:
        return {key: None for key in portion.NUTRIENTS}
    return {key: None if per[key] is None else per[key] * item["grams"] / 100 for key in portion.NUTRIENTS}
