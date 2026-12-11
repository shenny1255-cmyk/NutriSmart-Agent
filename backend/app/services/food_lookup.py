"""Tra dinh dưỡng món không có trong Bảng thành phần thực phẩm VN, từ USDA FoodData Central.

Số liệu, tên mục và đường dẫn lấy nguyên từ cơ sở dữ liệu chính thức; AI chỉ dịch tên món sang tiếng Anh
để tìm. Chỉ gửi tên món ra ngoài, và không gửi khi người dùng chọn "chỉ AI nội bộ".
"""
from __future__ import annotations

import logging
import re
from collections import OrderedDict

import httpx

from app.config import settings
from app.services.food_name_translation import translate_names

log = logging.getLogger("nutrismart.food_lookup")

SOURCE = "USDA FoodData Central"
_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
_CACHE_MAX = 500
_cache: OrderedDict[str, dict] = OrderedDict()
_NUMBERS = {"kcal": "208", "protein_g": "203", "fat_g": "204", "carb_g": "205"}


def reset_cache() -> None:
    _cache.clear()


def _search(query: str) -> list[dict]:
    # Dạng POST: dạng GET bị máy chủ USDA trả 400 vì dấu ngoặc trong "Survey (FNDDS)"
    response = httpx.post(_URL, timeout=8.0, params={"api_key": settings.FDC_API_KEY}, json={
        "query": query, "pageSize": 10, "dataType": ["Foundation", "SR Legacy", "Survey (FNDDS)"],
    })
    response.raise_for_status()
    return response.json().get("foods", [])


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{3,}", text.lower()))


def _pick(query: str, rows: list[dict]) -> dict | None:
    # Mọi từ trong câu tìm phải có trong tên mục, tránh gán số liệu của món khác
    wanted = _words(query)
    matches = [r for r in rows if wanted and wanted <= _words(str(r.get("description", "")))]
    if not matches:
        return None
    # "NFS" (not further specified) là mục chung nhất của USDA
    return next((r for r in matches if str(r["description"]).endswith(", NFS")), matches[0])


def lookup(user, name: str) -> dict | None:
    if getattr(getattr(user, "profile", None), "ai_local_only", False) or not settings.FDC_API_KEY:
        return None
    key = name.strip().lower()
    if key in _cache:
        return dict(_cache[key])
    try:
        row = _pick(key, _search(key))
        if row is None:
            english = translate_names(user, [name], "en")["translations"].get(name)
            row = _pick(english, _search(english)) if english else None
        if row is None:
            return None
        values = {str(n.get("nutrientNumber")): n.get("value") for n in row.get("foodNutrients", [])}
        found = {field: values.get(number) for field, number in _NUMBERS.items()}
        found.update(source=SOURCE, source_title=str(row["description"])[:200],
                     source_url=f"https://fdc.nal.usda.gov/food-details/{int(row['fdcId'])}/nutrients")
    except Exception as error:  # noqa: BLE001 - mất mạng/hết lượt thì chỉ không có nguồn
        log.warning("Không tra được USDA: %s", type(error).__name__)
        return None
    _cache[key] = found
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)
    return dict(found)
