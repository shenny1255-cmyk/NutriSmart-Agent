"""Danh mục mã cố định cho sở thích/không ăn, lọc xung đột dị ứng và chuẩn hóa món chính (Pha 2).

Ghi chú phạm vi Pha 2 (ngoài phạm vi → hướng phát triển):
- `rest_days` (ngày nghỉ tập) chưa triển khai ở Pha 2.
- Chống lặp món chính áp dụng trong 7 ngày (bộ dự phòng quay vòng `i % 7`); 14 ngày không lặp là hướng phát triển.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


MAX_FOOD_PREFERENCES = 10
MAX_FOOD_DISLIKES = 10


@dataclass(frozen=True)
class FoodPreferenceItem:
    code: str
    label: str
    group: str  # protein | carb | style | diet
    keywords: tuple[str, ...]
    negatives: tuple[str, ...] = ()
    allergen_probe: str | None = None


FOOD_PREFERENCE_CATALOG: tuple[FoodPreferenceItem, ...] = (
    # Nhóm đạm
    FoodPreferenceItem(
        code="CHICKEN",
        label="Thịt gà",
        group="protein",
        keywords=("thịt gà", "ức gà", "đùi gà", "cánh gà", "gà ta", "gà", "cháo gà", "miến gà", "phở gà", "cơm gà"),
        negatives=("trứng gà", "trứng gà ta", "nấm đùi gà"),
        allergen_probe="thịt gà",
    ),
    FoodPreferenceItem(
        code="PORK",
        label="Thịt heo",
        group="protein",
        keywords=(
            "thịt heo", "thịt lợn", "sườn heo", "sườn lợn", "sườn nướng", "sườn cốt lết", "sườn",
            "nạc heo", "thịt băm", "chả lụa", "giò lụa", "giò sống", "ba chỉ", "thịt kho tàu",
            "bún mọc", "bún chả",
        ),
        negatives=(
            "thịt bò", "thịt gà", "gà kho", "cá kho", "bò kho", "đậu hũ kho",
            "bún chả cá", "chả cá", "sườn bò", "sườn non chay",
        ),
        allergen_probe="thịt heo",
    ),
    FoodPreferenceItem(
        code="BEEF",
        label="Thịt bò",
        group="protein",
        keywords=("thịt bò", "bò", "bò viên", "phở bò", "bún bò"),
        negatives=("sữa bò", "bơ bò", "bò bía", "bánh bò", "bò sữa"),
        allergen_probe="thịt bò",
    ),
    FoodPreferenceItem(
        code="FISH",
        label="Cá",
        group="protein",
        keywords=("cá", "cá thu", "cá hồi", "cá lóc", "cá diêu hồng", "cá ngừ", "cá basa", "cá chép", "cá trắm", "cá nục", "chả cá"),
        negatives=("cá nhân", "cá thể", "cá tính", "cà chua", "cà tím", "cà rốt"),
        allergen_probe="cá",
    ),
    FoodPreferenceItem(
        code="SHRIMP",
        label="Tôm",
        group="protein",
        keywords=("tôm", "tép", "tôm sú", "tôm thẻ", "tôm khô", "mắm tôm", "mắm ruốc"),
        negatives=("mì tôm",),
        allergen_probe="tôm",
    ),
    FoodPreferenceItem(
        code="EGG",
        label="Trứng",
        group="protein",
        keywords=("trứng", "trứng gà", "trứng vịt", "trứng cút", "ốp la", "trứng chiên", "trứng hấp", "trứng luộc"),
        allergen_probe="trứng",
    ),
    FoodPreferenceItem(
        code="TOFU",
        label="Đậu hũ",
        group="protein",
        keywords=("đậu hũ", "đậu phụ", "tàu hũ", "tào phớ"),
        allergen_probe="đậu hũ",
    ),
    # Nhóm tinh bột
    FoodPreferenceItem(
        code="RICE",
        label="Cơm",
        group="carb",
        keywords=("cơm", "cơm trắng", "cơm tấm", "cơm gạo lứt", "gạo lứt", "xôi", "cháo"),
    ),
    FoodPreferenceItem(
        code="NOODLE",
        label="Bún / Phở / Miến",
        group="carb",
        keywords=("phở", "bún", "miến", "mì", "hủ tiếu", "bánh canh", "bánh phở"),
    ),
    FoodPreferenceItem(
        code="BREAD",
        label="Bánh mì",
        group="carb",
        keywords=("bánh mì", "bánh mỳ", "sandwich"),
        allergen_probe="bánh mì",
    ),
    FoodPreferenceItem(
        code="SWEET_POTATO",
        label="Khoai lang",
        group="carb",
        keywords=("khoai lang",),
    ),
    FoodPreferenceItem(
        code="OATS",
        label="Yến mạch",
        group="carb",
        keywords=("yến mạch", "oat"),
    ),
    # Nhóm kiểu món
    FoodPreferenceItem(
        code="SOUP",
        label="Món nước / Canh / Cháo",
        group="style",
        keywords=("canh", "súp", "cháo", "phở", "bún", "miến", "hủ tiếu", "nước dùng"),
    ),
    FoodPreferenceItem(
        code="STEAMED",
        label="Món hấp / Luộc",
        group="style",
        keywords=("luộc", "hấp"),
    ),
    FoodPreferenceItem(
        code="GRILLED",
        label="Món nướng / Áp chảo",
        group="style",
        keywords=("nướng", "áp chảo"),
    ),
    FoodPreferenceItem(
        code="STIR_FRY",
        label="Món xào",
        keywords=("xào",),
        group="style",
    ),
    FoodPreferenceItem(
        code="SALAD",
        label="Gỏi / Salad / Trộn",
        group="style",
        keywords=("salad", "nộm", "gỏi", "xà lách"),
    ),
    # Chế độ ăn
    FoodPreferenceItem(
        code="VEGETARIAN_DAY",
        label="Đạm thực vật / Chay nhẹ",
        group="diet",
        keywords=("đậu hũ", "đậu phụ", "nấm", "chay", "đậu xanh", "đậu đen"),
    ),
)

FOOD_PREFERENCE_BY_CODE: dict[str, FoodPreferenceItem] = {
    item.code: item for item in FOOD_PREFERENCE_CATALOG
}
FOOD_PREFERENCE_LABELS: dict[str, str] = {
    item.code: item.label for item in FOOD_PREFERENCE_CATALOG
}


def validate_food_code_list(
    values: list[str] | None,
    *,
    field_label: str = "Danh sách món",
    max_items: int = MAX_FOOD_PREFERENCES,
) -> list[str] | None:
    """Kiểm tra danh sách mã cố định: không mã lạ, không trùng lặp, không vượt quá giới hạn."""
    if values is None:
        return None
    if len(values) > max_items:
        raise ValueError(f"{field_label} chỉ được chọn tối đa {max_items} mã.")
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        if not isinstance(raw, str) or raw not in FOOD_PREFERENCE_BY_CODE:
            raise ValueError(f"{field_label} chứa mã không hợp lệ: '{raw}'.")
        if raw in seen:
            raise ValueError(f"{field_label} không được chứa mã trùng lặp: {raw}.")
        seen.add(raw)
        cleaned.append(raw)
    return cleaned


def validate_no_pref_dislike_overlap(
    food_preferences: list[str] | None,
    food_dislikes: list[str] | None,
) -> None:
    """Chặn cùng một mã vừa nằm ở 'Món thích' vừa nằm ở 'Không ăn' (422)."""
    if not food_preferences or not food_dislikes:
        return
    overlap = [code for code in food_preferences if code in set(food_dislikes)]
    if overlap:
        labels = ", ".join(FOOD_PREFERENCE_LABELS.get(c, c) for c in overlap)
        raise ValueError(
            f"Cùng một nhóm món không thể vừa ở 'Món thích' vừa ở 'Không ăn': {labels} ({', '.join(overlap)})."
        )


# Món cụ thể người dùng tự chọn đi cùng đường với mã nhóm, dưới dạng "ITEM:<tên món>"
ITEM_PREFIX = "ITEM:"


def with_items(codes, items) -> list[str]:
    """Gộp mã nhóm đã chọn với các món cụ thể trong hồ sơ."""
    return list(codes or []) + [ITEM_PREFIX + i["name"] for i in items or [] if i.get("name")]


def _item(code: str) -> FoodPreferenceItem | None:
    if code in FOOD_PREFERENCE_BY_CODE:
        return FOOD_PREFERENCE_BY_CODE[code]
    if not code.startswith(ITEM_PREFIX):
        return None
    name = code[len(ITEM_PREFIX):].strip()
    # "Thịt bò, loại I (...)" → so khớp theo "thịt bò"
    keyword = re.split(r"[,(]", name)[0].strip().lower()
    if not keyword:
        return None
    return FoodPreferenceItem(code=code, label=name, group="item", keywords=(keyword,), allergen_probe=keyword)


def label_of(code: str) -> str:
    item = _item(code)
    return item.label if item else code


def normalize_valid_codes(values: list[str] | tuple[str, ...] | None) -> list[str]:
    """Lọc an toàn các mã hợp lệ khi đọc dữ liệu cũ từ DB (không làm 500 nếu còn chuỗi cũ)."""
    out: list[str] = []
    seen: set[str] = set()
    for val in values or ():
        code = str(val).strip()
        if _item(code) and code not in seen:
            seen.add(code)
            out.append(code)
    return out


def labels_for_codes(codes: list[str] | tuple[str, ...] | None) -> list[str]:
    return [label_of(c) if c.startswith(ITEM_PREFIX) else f"{label_of(c)} ({c})" for c in normalize_valid_codes(codes)]


def match_food_codes(dish_name: str | None, codes: list[str] | tuple[str, ...]) -> list[str]:
    """Trả về các mã trong `codes` khớp với tên món ăn `dish_name` (so khớp an toàn ranh giới từ)."""
    from app.services import guardrails

    if not dish_name or not codes:
        return []
    matched: list[str] = []
    for code in normalize_valid_codes(codes):
        item = _item(code)
        if guardrails._first_match(dish_name, item.keywords, item.negatives):
            matched.append(code)
    return matched


def filter_conflicting_preferences(
    prefs: list[str] | tuple[str, ...],
    allergens: tuple[str, ...] | list[str],
    dislikes: list[str] | tuple[str, ...] = (),
    *, conditions: list[str] | tuple[str, ...] = (),
) -> tuple[list[str], list[str]]:
    """Loại bỏ mã 'thích' xung đột với dị ứng hoặc 'không ăn'; trả (mã_còn_lại, danh_sách_lý_do)."""
    from app.services import guardrails

    clean_prefs = normalize_valid_codes(prefs)
    clean_dislikes = set(normalize_valid_codes(dislikes))
    profile = guardrails.GuardProfile(allergens=tuple(str(a) for a in (allergens or ()) if str(a).strip()))

    condition_profile = guardrails.GuardProfile(conditions=tuple(conditions or ()))
    kept: list[str] = []
    reasons: list[str] = []
    for code in clean_prefs:
        item = _item(code)
        if code in clean_dislikes:
            reasons.append(f"Đã bỏ sở thích '{item.label}' ({code}) vì đang nằm trong danh sách Không ăn.")
            continue
        if item.allergen_probe and profile.allergens:
            warnings = guardrails._allergen_warnings(item.allergen_probe, profile, "DANGER", "Sở thích")
            if warnings:
                reasons.append(
                    f"Đã bỏ sở thích '{item.label}' ({code}) vì trùng với dị ứng hiện tại của bạn."
                )
                continue
        if any(w["code"] == "ALLERGEN" for w in preference_direct_warnings(code, profile)):
            reasons.append(f"Đã bỏ sở thích {item.label} ({code}) vì trùng với dị ứng hiện tại của bạn.")
            continue
        if any(w["code"] == "CONDITION" for w in preference_direct_warnings(code, condition_profile)):
            reasons.append(f"Không ưu tiên sở thích '{item.label}' ({code}) vì có cảnh báo liên quan bệnh nền; hệ thống sẽ đề xuất món phù hợp hơn.")
            continue
        kept.append(code)
    return kept, reasons


def check_day_dislike_violations(
    day: dict,
    dislikes: list[str] | tuple[str, ...],
) -> list[tuple[int, str, list[str]]]:
    """Trả danh sách (meal_index, meal_name, matched_dislike_codes) vi phạm `food_dislikes` trong 1 ngày."""
    clean_dislikes = normalize_valid_codes(dislikes)
    if not clean_dislikes or not isinstance(day, dict):
        return []
    hits: list[tuple[int, str, list[str]]] = []
    for idx, meal in enumerate(day.get("meals") or []):
        if not isinstance(meal, dict):
            continue
        name = str(meal.get("name") or "")
        matched = match_food_codes(name, clean_dislikes)
        if matched:
            hits.append((idx, name, matched))
    return hits


def check_plan_dislike_violations(
    days: list[dict],
    dislikes: list[str] | tuple[str, ...],
) -> tuple[set[int], int]:
    """Trả (tập chỉ số ngày 1-based có lỗi food_dislikes, tổng số bữa vi phạm)."""
    bad_days: set[int] = set()
    meal_hits = 0
    for day_idx, day in enumerate(days, start=1):
        hits = check_day_dislike_violations(day, dislikes)
        if hits:
            bad_days.add(day_idx)
            meal_hits += len(hits)
    return bad_days, meal_hits


# ---------- Chuẩn hóa món chính & chống lặp 7 ngày ----------

_QTY_UNIT_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:kg|g|gr|gram|ml|l|lít|lit|quả|trái|chén|bát|đĩa|dĩa|tô|phần|suất|muỗng|thìa|củ|miếng|lát|ổ|cái|viên|ly|cốc)\b",
    flags=re.IGNORECASE | re.UNICODE,
)
_STANDALONE_NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")

_BASE_EXACT: frozenset[str] = frozenset({
    "cơm",
    "cơm trắng",
    "cơm gạo lứt",
    "cơm lứt",
    "xôi trắng",
    "rau luộc",
    "rau hấp",
    "rau sống",
    "xà lách",
    "dưa leo",
    "dưa chuột",
    "cà chua",
    "rau muống",
    "rau muống luộc",
    "cải thìa luộc",
    "rau cải luộc",
    "bông cải xanh luộc",
    "bông cải luộc",
    "súp lơ luộc",
    "rau lang luộc",
    "bí đao luộc",
    "bầu luộc",
    "su su luộc",
    "đậu bắp luộc",
    "canh rau",
    "canh rau cải",
    "canh rau ngót",
    "canh mồng tơi",
    "canh bí đao",
    "canh bí xanh",
    "canh bầu",
    "canh chua rau",
    "nước chấm",
    "nước mắm",
    "nước tương",
    "xì dầu",
    "trà xanh",
    "nước lọc",
})

_PROTEIN_HINTS = (
    "thịt", "gà", "heo", "lợn", "bò", "cá", "tôm", "tép", "cua", "mực", "ngao", "nghêu",
    "hến", "trứng", "đậu hũ", "đậu phụ", "tàu hũ", "chả", "giò", "sườn", "vịt", "tim", "gan",
    "phở", "bún", "miến", "hủ tiếu", "cháo", "xôi", "bánh mì", "yến mạch", "khoai",
)


_COMPLEX_DISH_HINTS = (
    "chiên", "rang", "xào", "nướng", "kho", "sốt", "rim", "hầm", "tấm", "cuộn", "nấm", "củ",
)


def _is_base_component(part: str) -> bool:
    if not part or part in _BASE_EXACT:
        return True
    if any(re.search(rf"(?<!\w){re.escape(h)}(?!\w)", part) for h in _PROTEIN_HINTS):
        return False
    if any(re.search(rf"(?<!\w){re.escape(h)}(?!\w)", part) for h in _COMPLEX_DISH_HINTS):
        return False
    return bool(
        part in {"cơm trắng", "cơm gạo lứt", "cơm lứt"}
        or part.startswith(("rau luộc", "rau hấp", "rau sống", "rau trộn", "xà lách", "nước chấm"))
        or part.startswith(("canh rau", "canh cải", "canh mồng tơi"))
        or re.fullmatch(r"rau\s+[a-zà-ỹ\s]+?\s+(?:luộc|hấp|sống|trộn)", part)
    )


def normalize_main_dish(name: str | None) -> str:
    """Chuẩn hóa tên món chính: NFC, thường, bỏ [...], (...), '(Mẫu)', định lượng; tách '+' lấy món chính đầu tiên khác nhóm nền."""
    if not name:
        return ""
    text = unicodedata.normalize("NFC", str(name)).casefold()
    # Bỏ mọi ghi chú trong [...] hoặc (...) kể cả '(mẫu)'
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)
    parts = [p for p in re.split(r"\s*\+\s*", text) if p.strip()]
    for raw_part in parts:
        part = _QTY_UNIT_RE.sub(" ", raw_part)
        part = _STANDALONE_NUM_RE.sub(" ", part)
        part = re.sub(r"\s+", " ", part).strip(" ,.;:-–—")
        if not part:
            continue
        if _is_base_component(part):
            continue
        return part
    return ""


def find_duplicate_main_days(days: list[dict]) -> tuple[set[int], list[str]]:
    """Tìm các ngày lặp món chính (từ lần xuất hiện thứ 2 trở đi).

    Trả về `(repeat_day_indices_1_based, unique_duplicate_main_names)`.
    """
    first_seen_day: dict[str, int] = {}
    repeat_days: set[int] = set()
    dup_mains: list[str] = []
    dup_seen: set[str] = set()

    for day_idx, day in enumerate(days, start=1):
        if not isinstance(day, dict):
            continue
        seen_today: set[str] = set()
        for meal in day.get("meals") or []:
            if not isinstance(meal, dict):
                continue
            main = normalize_main_dish(meal.get("name"))
            if not main:
                continue
            prev_day = first_seen_day.get(main)
            if prev_day is None:
                first_seen_day[main] = day_idx
                seen_today.add(main)
            elif prev_day != day_idx or main in seen_today:
                repeat_days.add(day_idx)
                if main not in dup_seen:
                    dup_seen.add(main)
                    dup_mains.append(main)

    return repeat_days, dup_mains


def match_exercise_preferences(ex_name: str | None, ex_prefs: list[str] | tuple[str, ...]) -> bool:
    """Kiểm tra tên bài tập có khớp mã hoặc từ khóa sở thích vận động hay không."""
    from app.schemas import EXERCISE_PREFERENCE_LABELS
    from app.services import guardrails

    if not ex_name or not ex_prefs:
        return False
    ex_norm = guardrails.normalize_exercise_name(ex_name)
    if not ex_norm:
        return False

    expanded: list[str] = []
    for raw in ex_prefs:
        code = str(raw).strip()
        label = EXERCISE_PREFERENCE_LABELS.get(code, code)
        for token in re.split(r"[,/()]+", label):
            cleaned = guardrails.normalize_exercise_name(token)
            if cleaned:
                expanded.append(cleaned)
        # Bổ sung từ khóa tương ứng mã phổ biến
        if code == "GYM":
            expanded.extend(["tập tạ", "gym", "tập thể hình"])
        elif code == "RUNNING":
            expanded.extend(["chạy bộ", "chạy bền"])
        elif code == "WALKING":
            expanded.extend(["đi bộ", "đi bộ nhanh"])

    for kw in expanded:
        if kw == ex_norm or (len(kw) >= 3 and re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", ex_norm)):
            return True
    return False


def compute_plan_meta(
    days: list[dict],
    *,
    active_food_prefs: list[str] | tuple[str, ...],
    exercise_prefs: list[str] | tuple[str, ...] = (),
    dislike_violations_fixed: int = 0,
    fallback_used: bool = False,
    reasons: list[str] | None = None,
) -> dict:
    """Tính metadata chuẩn Pha 2 lưu trong `content.meta`."""
    clean_prefs = normalize_valid_codes(active_food_prefs)
    clean_ex_prefs = [str(x).strip() for x in (exercise_prefs or ()) if str(x).strip()]

    # Với chương trình > 7 ngày, kiểm tra lặp món chính theo từng cửa sổ 7 ngày để không báo giả do quay vòng chu kỳ tuần.
    if len(days) <= 7:
        _, dup_mains = find_duplicate_main_days(days)
    else:
        seen_dups: set[str] = set()
        dup_mains = []
        for start in range(0, len(days), 7):
            _, win_dups = find_duplicate_main_days(days[start:start + 7])
            for m in win_dups:
                if m not in seen_dups:
                    seen_dups.add(m)
                    dup_mains.append(m)
    variety_ok = len(dup_mains) == 0

    pref_hits = 0
    ex_hits = 0
    total_meals = 0
    for day in days:
        if not isinstance(day, dict):
            continue
        for meal in day.get("meals") or []:
            if not isinstance(meal, dict):
                continue
            total_meals += 1
            if clean_prefs and match_food_codes(meal.get("name"), clean_prefs):
                pref_hits += 1
        ex = day.get("exercise")
        ex_name = ex.get("name") if isinstance(ex, dict) else str(ex or "")
        if clean_ex_prefs and match_exercise_preferences(ex_name, clean_ex_prefs):
            ex_hits += 1

    preference_target = round(total_meals * 6 / 21) if (clean_prefs and total_meals > 0) else 0
    preference_ratio_pct = round(pref_hits * 100 / total_meals) if (clean_prefs and total_meals > 0) else 0
    if not clean_prefs or preference_target <= 0:
        preference_status = "NONE"
        preference_short_note = None
    elif preference_ratio_pct < 27:
        preference_status = "BELOW"
        preference_short_note = "Thấp hơn ~30% (ưu tiên an toàn)"
    elif preference_ratio_pct > 35:
        preference_status = "ABOVE"
        preference_short_note = "Cao hơn ~30% (món thích phổ biến, vẫn an toàn)"
    else:
        preference_status = "ON_TARGET"
        preference_short_note = "Đạt mục tiêu ~30%"

    reason_list = list(dict.fromkeys(r for r in (reasons or []) if r))
    if not variety_ok and not any("lặp" in r.lower() for r in reason_list):
        reason_list.append(
            f"Có {len(dup_mains)} món chính bị lặp trong lộ trình ({', '.join(dup_mains)}) do giới hạn lựa chọn an toàn hoặc số lượt sinh lại."
        )
    if (
        preference_target > 0
        and (preference_target - pref_hits) > max(1, round(preference_target * 0.1))
        and not any("mục tiêu ~" in r.lower() or "bữa theo sở thích" in r.lower() for r in reason_list)
    ):
        reason_list.append(
            f"Chỉ đạt {pref_hits}/{total_meals} bữa theo sở thích (mục tiêu ~{preference_target}/{total_meals}) để ưu tiên an toàn dinh dưỡng."
        )

    return {
        "variety_ok": variety_ok,
        "duplicate_mains": dup_mains,
        "preference_meal_hits": pref_hits,
        "preference_target": preference_target,
        "preference_ratio_pct": preference_ratio_pct,
        "preference_status": preference_status,
        "preference_short_note": preference_short_note,
        "exercise_pref_hits": ex_hits,
        "dislike_violations_fixed": int(dislike_violations_fixed),
        "fallback_used": bool(fallback_used),
        "reasons": reason_list,
    }


# Shared preference preview. Examples represent possible risks, not a ban on a whole group.
_PREFERENCE_RISK_EXAMPLES = {
    "FISH": ("cá cơm", "cá mòi", "cá khô"),
    "PORK": ("ba chỉ", "xúc xích"),
    "CHICKEN": ("gà rán", "da gà"),
    "RICE": ("xôi",),
    "NOODLE": ("mì gói", "phở bò", "bún riêu"),
    "SOUP": ("canh tôm", "nước dùng gà"),
    "SALAD": ("gỏi cuốn", "nộm"),
    "VEGETARIAN_DAY": ("đậu hũ", "đậu đỏ", "đậu đen"),
}


def preference_direct_warnings(code, profile):
    from app.services import guardrails
    item = _item(code)
    # Do not interpret a cooking style or a broad category as a specific ingredient.
    probe = item.allergen_probe or ({"SWEET_POTATO": "khoai lang", "RICE": "cơm", "OATS": "yến mạch"}.get(code))
    return guardrails.check_food_text(probe, profile) if probe else []


def favorite_condition_conflict(name, prefs, profile):
    """A warning on an actual matching favorite dish must not be rewarded as a preference."""
    from app.services import guardrails
    return bool(match_food_codes(name, prefs) and any(
        w["code"] == "CONDITION" for w in guardrails.check_food_text(name, profile)
    ))


def day_has_favorite_condition_conflict(day, prefs, profile):
    return any(favorite_condition_conflict(str(m.get("name") or ""), prefs, profile)
               for m in (day.get("meals") or []) if isinstance(m, dict))


def public_preference_risk_rules():
    """Public rule data only. The browser checks its own unsaved profile locally."""
    from app.services import guardrails
    rules = []
    for kind, groups in (("ALLERGEN", guardrails.ALLERGEN_GROUPS), ("CONDITION", guardrails.CONDITION_RULES)):
        for group in groups.values():
            profile = guardrails.GuardProfile(**{
                "allergens" if kind == "ALLERGEN" else "conditions": (group.aliases[0],)
            })
            hits = []
            for item in FOOD_PREFERENCE_CATALOG:
                direct = any(w["code"] == kind for w in preference_direct_warnings(item.code, profile))
                examples = [name for name in _PREFERENCE_RISK_EXAMPLES.get(item.code, ())
                            if any(w["code"] == kind for w in guardrails.check_food_text(name, profile))]
                if direct or examples:
                    hits.append({"code": item.code, "direct": direct, "examples": examples})
            rules.append({"kind": kind, "aliases": list(group.aliases),
                          "keywords": list(group.keywords), "negatives": list(group.negatives), "hits": hits})
    return {"rules": rules, "non_food_allergens": sorted(guardrails.NON_FOOD_ALLERGENS)}
