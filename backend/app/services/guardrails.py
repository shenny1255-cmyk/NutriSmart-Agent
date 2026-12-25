"""Warning Engine - lớp guardrail rule-based chạy SAU khi AI trả kết quả (kế hoạch ĐATN v2, mục 2.5).

Nguyên tắc:
- Deterministic, không nhờ LLM tự kiểm tra chính nó.
- Áp dụng cho cả 3 đầu ra AI: thực đơn sinh ra, kết quả quét ảnh, câu trả lời chat.
- Dị ứng ưu tiên recall hơn precision: nghi ngờ thì cảnh báo.
- Mỗi rule bệnh lý ghi nguồn tham khảo.

> Ứng dụng chỉ hỗ trợ, không thay thế chẩn đoán/tư vấn y khoa. Tình trạng kiểm chứng
> từng nguồn (đã xác minh số quyết định / còn cần đọc bản gốc): eval/sources.md

Mỗi cảnh báo là dict: {level, code, message, source, context}
- level: DANGER (đỏ) | WARNING (vàng) | INFO (xanh)
- code:  ALLERGEN | CONDITION | KCAL_LOW | KCAL_HIGH | TARGET_LOW | LOW_CONFIDENCE | NO_GROUNDING
"""
from __future__ import annotations

import copy
import json
import re
import unicodedata
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from app.services.calorie import calories_burned

LEVEL_ORDER = ["DANGER", "WARNING", "INFO"]

# ---------- Ngưỡng ----------

# Mức calo tối thiểu/ngày theo giới tính: chế độ giảm cân của Guideline AHA/ACC/TOS 2013 về
# quản lý thừa cân, béo phì kê 1.200-1.500 kcal (nữ) và 1.500-1.800 kcal (nam) → lấy cận dưới.
# Không rõ giới tính → mốc thấp hơn để không báo động giả.
MIN_KCAL_BY_GENDER = {"FEMALE": 1200, "MALE": 1500}
MIN_KCAL_DEFAULT = 1200

# Vượt quá 120% chỉ tiêu ngày → cảnh báo vàng.
KCAL_HIGH_RATIO = 1.2

# Vùng tin cậy của Vision. Đây chỉ là GIẢ THUYẾT BAN ĐẦU (mục 2.4.2): confidence do LLM
# tự báo cáo, chưa hiệu chỉnh - cần chọn lại từ reliability diagram trên bộ ảnh cân thật.
CONF_HIGH = 0.7   # ≥ ngưỡng này: tự điền, người dùng chỉ bấm lưu
CONF_LOW = 0.3    # < ngưỡng này: yêu cầu chụp lại; ở giữa: yêu cầu xác nhận khẩu phần

DISCLAIMER = "HealthyRoute chỉ hỗ trợ tham khảo, không thay thế chẩn đoán hay tư vấn của bác sĩ."


def min_kcal_for(gender: str | None) -> int:
    return MIN_KCAL_BY_GENDER.get((gender or "").upper(), MIN_KCAL_DEFAULT)


# ---------- Hồ sơ dùng để kiểm tra ----------

@dataclass(frozen=True)
class GuardProfile:
    gender: str | None = None
    allergens: tuple[str, ...] = ()
    conditions: tuple[str, ...] = ()
    daily_kcal_target: int | None = None
    food_dislikes: tuple[str, ...] = ()


def profile_from_user(user) -> GuardProfile:
    """Gom dị ứng/bệnh nền từ danh mục chuẩn + ô tự khai báo."""
    from app.services.food_preferences import normalize_valid_codes, with_items

    info = getattr(user, "profile", None)
    if info is None:
        return GuardProfile()
    conditions = [c.name for c in (getattr(info, "conditions", None) or [])]
    conditions += [str(x) for x in (getattr(info, "custom_conditions", None) or [])]
    allergens = [a.name for a in (getattr(info, "allergens", None) or [])]
    allergens += [
        (item.get("name", "") if isinstance(item, dict) else str(item))
        for item in (getattr(info, "custom_allergens", None) or [])
    ]
    dislikes = normalize_valid_codes(with_items(getattr(info, "food_dislikes", None), getattr(info, "food_dislike_items", None)))
    # Bệnh nền / dị ứng đọc được từ hồ sơ y tế đã tải lên (kể cả mục tiêu thường).
    from app.services import medical_findings
    record = medical_findings.for_user(user)
    conditions += [c for c in record["conditions"] if c not in conditions]
    allergens += [a for a in record["allergens"] if a not in allergens]
    return GuardProfile(
        gender=getattr(info, "gender", None),
        allergens=tuple(a for a in allergens if a and a.strip()),
        conditions=tuple(c for c in conditions if c and c.strip()),
        daily_kcal_target=getattr(info, "daily_calorie_target", None),
        food_dislikes=tuple(dislikes),
    )


# ---------- So khớp văn bản tiếng Việt ----------

def _norm(s: str | None) -> str:
    """Chữ thường + NFC + gộp khoảng trắng. GIỮ dấu: bỏ dấu thì "cá" trùng "cà"."""
    s = unicodedata.normalize("NFC", s or "").lower()
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=2048)
def _word_re(phrase: str) -> re.Pattern:
    # \w trong Python đã hiểu chữ có dấu tiếng Việt → ranh giới từ đúng cho "cá" vs "cách"
    return re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)")


def _first_match(text: str, keywords: tuple[str, ...], negatives: tuple[str, ...] = ()) -> str | None:
    """Từ khóa đầu tiên xuất hiện trong text sau khi đã xóa các cụm loại trừ."""
    t = _norm(text)
    if not t:
        return None
    for neg in negatives:
        t = _word_re(neg).sub(" | ", t)
    # Ưu tiên cụm dài ("mắm tôm" trước "tôm") để thông điệp cụ thể hơn
    for kw in sorted(keywords, key=len, reverse=True):
        if _word_re(kw).search(t):
            return kw
    return None


# ---------- Từ điển dị nguyên: món → nguyên liệu → nhóm dị nguyên ----------

@dataclass(frozen=True)
class _Group:
    aliases: tuple[str, ...]      # tên người dùng có thể chọn/gõ cho nhóm này
    keywords: tuple[str, ...]     # nguyên liệu, món, gia vị chứa dị nguyên (kể cả dị ứng ẩn)
    negatives: tuple[str, ...] = ()  # cụm trông giống nhưng không chứa dị nguyên


ALLERGEN_GROUPS: dict[str, _Group] = {
    "shellfish": _Group(
        aliases=("hải sản có vỏ", "hải sản", "giáp xác", "nhuyễn thể", "động vật có vỏ"),
        keywords=("tôm", "tép", "cua", "ghẹ", "riêu", "tôm hùm", "ốc", "sò", "sò điệp", "điệp",
                  "nghêu", "ngao", "hến", "hàu", "trai", "mực", "bạch tuộc", "bề bề",
                  "mắm tôm", "mắm ruốc", "ruốc", "tôm khô", "dầu hào", "hải sản"),
        negatives=("ruốc thịt", "ruốc gà", "ruốc heo", "ruốc bò", "chà bông"),
    ),
    "fish": _Group(
        aliases=("cá",),
        keywords=("cá", "nước mắm", "mắm nêm", "mắm cá", "mắm sặc", "mắm linh", "chả cá",
                  "mắm", "dầu cá", "lươn"),
        negatives=("cá nhân", "cá thể", "cá tính", "cá cược", "mắm tôm", "mắm ruốc"),
    ),
    "peanut": _Group(
        aliases=("đậu phộng", "lạc"),
        keywords=("đậu phộng", "lạc rang", "kẹo lạc", "xôi lạc", "muối lạc", "bơ đậu phộng",
                  "gỏi cuốn", "bò bía", "nộm"),
    ),
    "milk": _Group(
        aliases=("sữa bò", "sữa", "lactose", "đạm sữa"),
        keywords=("sữa", "sữa bò", "sữa tươi", "sữa chua", "sữa đặc", "phô mai", "pho mát",
                  "váng sữa", "bơ lạt", "bơ bò", "kem", "whey", "bánh flan"),
        negatives=("sữa đậu nành", "sữa hạt", "sữa gạo", "sữa dừa", "sữa ong chúa",
                   "sữa yến mạch", "sữa hạnh nhân", "sữa óc chó", "sữa rửa mặt"),
    ),
    "gluten": _Group(
        aliases=("gluten", "lúa mì", "bột mì"),
        keywords=("lúa mì", "bột mì", "bánh mì", "mì", "mì gói", "mì tôm", "mì ý", "mì ống",
                  "nui", "bánh bao", "bánh quy", "bánh ngọt", "bánh kem", "bia", "lúa mạch",
                  "xì dầu", "pasta", "spaghetti", "sandwich"),
        negatives=("mì quảng", "mì chính", "bún", "phở", "miến"),
    ),
    "egg": _Group(
        aliases=("trứng",),
        keywords=("trứng", "ốp la", "mayonnaise", "mayonaise", "sốt mayo", "bánh flan",
                  "bông lan", "chả trứng"),
    ),
    "soy": _Group(
        aliases=("đậu nành", "đậu tương"),
        keywords=("đậu nành", "đậu tương", "đậu phụ", "đậu hũ", "tàu hũ", "tào phớ",
                  "sữa đậu nành", "nước tương", "xì dầu", "tương đen", "tương bần", "tương hột",
                  "chao", "miso", "tempeh", "edamame"),
    ),
    "tree_nut": _Group(
        aliases=("hạt cây", "các loại hạt"),
        keywords=("hạnh nhân", "óc chó", "hạt điều", "hạt dẻ", "hồ đào", "mắc ca", "macca",
                  "hạt phỉ", "dẻ cười", "sữa hạt"),
    ),
    "sesame": _Group(
        aliases=("hạt mè", "mè", "vừng"),
        keywords=("mè", "vừng", "dầu mè", "dầu vừng", "muối vừng", "muối mè", "bánh đa"),
    ),
    "chicken": _Group(
        aliases=("thịt gà", "gà"),
        keywords=("gà", "thịt gà", "nước dùng gà", "ruốc gà"),
        negatives=("trứng gà",),
    ),
    "beef": _Group(
        aliases=("thịt bò", "bò"),
        keywords=("bò", "thịt bò", "bò viên", "nước dùng bò"),
        negatives=("bò bía", "sữa bò", "bơ bò", "bò sữa", "bánh bò"),
    ),
}

# Dị nguyên không qua đường ăn uống → Warning Engine thực phẩm bỏ qua.
NON_FOOD_ALLERGENS = {"latex", "bụi nhà", "phấn hoa", "lông động vật", "penicillin", "aspirin",
                      "mạt bụi", "nấm mốc"}


@lru_cache(maxsize=512)
def _resolve_allergen(name: str) -> _Group | None:
    """Tên dị nguyên người dùng khai báo → nhóm trong từ điển (hoặc nhóm nguyên văn)."""
    n = _norm(name)
    if not n or n in NON_FOOD_ALLERGENS:
        return None
    for group in ALLERGEN_GROUPS.values():
        if n in group.aliases:
            return group
    for group in ALLERGEN_GROUPS.values():
        if n in group.keywords:      # gõ "tôm" → hiểu là cả nhóm giáp xác
            return group
    # Tên ghép ("tôm hùm đất", "cá ngừ", "sữa bò tươi") → nhóm có từ khóa khớp DÀI nhất,
    # sau khi bỏ cụm loại trừ ("trứng gà" không phải dị ứng thịt gà).
    best, best_len = None, 0
    for group in ALLERGEN_GROUPS.values():
        kw = _first_match(n, group.aliases + group.keywords, group.negatives)
        if kw and len(kw) > best_len:
            best, best_len = group, len(kw)
    if best is not None:
        return best
    return _Group(aliases=(n,), keywords=(n,))


# ---------- Bảng món → nguyên liệu (dị ứng ẩn trong tên món) ----------

DISHES_PATH = Path(__file__).resolve().parents[2] / "data" / "dish_ingredients.json"


@dataclass(frozen=True)
class Dish:
    name: str                     # tên hiển thị trong thông điệp
    names: tuple[str, ...]        # tên + alias đã chuẩn hóa, dùng để so khớp
    ingredients: tuple[str, ...]  # nguyên liệu theo công thức phổ biến (kèm cờ lượng)

    @property
    def ingredient_text(self) -> str:
        return " , ".join(self.ingredients)


@lru_cache(maxsize=1)
def load_dishes() -> tuple[Dish, ...]:
    """Đọc data/dish_ingredients.json (nhóm duyệt qua PR). Thiếu file → không mở rộng."""
    try:
        raw = json.loads(DISHES_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ()
    dishes = []
    for d in raw.get("dishes", []):
        names = tuple(dict.fromkeys(_norm(n) for n in [d["name"], *d.get("aliases", [])] if _norm(n)))
        dishes.append(Dish(name=d["name"], names=names,
                           ingredients=tuple(_norm(i) for i in d.get("ingredients", []) if _norm(i))))
    return tuple(dishes)


@lru_cache(maxsize=2048)
def match_dishes(text: str) -> tuple[Dish, ...]:
    """Các món có tên xuất hiện trong text. Tên dài khớp trước và "ăn" mất đoạn đó, nên
    "Bún bò Nam Bộ" không bị hiểu thành alias "bún bò" (của Bún bò Huế)."""
    t = _norm(text)
    if not t:
        return ()
    pairs = sorted(((n, d) for d in load_dishes() for n in d.names), key=lambda x: len(x[0]), reverse=True)
    found: list[Dish] = []
    for name, dish in pairs:
        rx = _word_re(name)
        if rx.search(t):
            if dish not in found:
                found.append(dish)
            t = rx.sub(" | ", t)
    return tuple(found)


def _match_in_dishes(dishes: tuple[Dish, ...], keywords: tuple[str, ...],
                     negatives: tuple[str, ...]) -> tuple[Dish, str] | None:
    for dish in dishes:
        kw = _first_match(dish.ingredient_text, keywords, negatives)
        if kw:
            return dish, kw
    return None


# ---------- Bệnh nền: bảng chống chỉ định ----------

@dataclass(frozen=True)
class _ConditionRule:
    aliases: tuple[str, ...]   # cụm có trong tên bệnh người dùng khai báo
    advice: str
    keywords: tuple[str, ...]
    source: str
    negatives: tuple[str, ...] = ()


CONDITION_RULES: dict[str, _ConditionRule] = {
    "gout": _ConditionRule(
        aliases=("gout", "gút"),
        advice="người bệnh gout nên hạn chế thực phẩm giàu purin (nội tạng, hải sản, bia rượu)",
        keywords=("nội tạng", "lòng heo", "lòng lợn", "lòng bò", "lòng gà", "gan", "cật",
                  "bầu dục", "dồi", "tiết canh", "óc heo", "cá cơm", "cá mòi", "cá trích",
                  "tôm", "cua", "ghẹ", "mực", "sò", "hàu", "nghêu", "ốc", "hải sản",
                  "bia", "rượu"),
        negatives=("gan nhiễm mỡ", "men gan", "bệnh gan", "xơ gan", "chức năng gan"),
        source="NHS - Gout and diet; NICE NG219 (gout): dinh dưỡng hỗ trợ, không thay thuốc",
    ),
    "diabetes": _ConditionRule(
        aliases=("đái tháo đường", "tiểu đường"),
        advice="người đái tháo đường típ 2 nên hạn chế đường đơn và thực phẩm có chỉ số đường huyết cao",
        keywords=("đường", "chè", "nước ngọt", "trà sữa", "bánh ngọt", "bánh kem", "kẹo", "mứt",
                  "nước mía", "mật ong", "siro", "sữa đặc", "xôi", "kem", "bánh flan",
                  "nước ép"),
        negatives=("không đường", "ít đường", "đường huyết", "chè xanh", "nước chè"),
        source="NIDDK/NIH - Healthy Living with Diabetes (đái tháo đường)",
    ),
    "hypertension": _ConditionRule(
        aliases=("tăng huyết áp", "cao huyết áp", "huyết áp cao"),
        advice="người tăng huyết áp cần giảm muối/natri theo mục tiêu được chuyên viên tư vấn",
        keywords=("dưa muối", "cà muối", "dưa cải muối", "cá khô", "mực khô", "khô bò",
                  "khô gà", "tôm khô", "xúc xích", "lạp xưởng", "thịt nguội", "giăm bông",
                  "mì gói", "mì tôm", "đồ hộp", "mắm tôm", "mắm nêm", "mắm ruốc", "ruốc",
                  "snack", "muối ớt", "nhiều muối"),
        source="NHLBI/NIH - DASH Eating Plan (tăng huyết áp)",
    ),
    "dyslipidemia": _ConditionRule(
        aliases=("rối loạn lipid", "mỡ máu", "cholesterol"),
        advice="người rối loạn lipid máu nên hạn chế chất béo bão hòa, đồ chiên rán và nội tạng",
        keywords=("chiên", "rán", "quay", "mỡ", "da gà", "ba chỉ", "nội tạng", "lòng heo",
                  "lòng lợn", "óc heo", "xúc xích", "lạp xưởng", "bơ thực vật", "gà rán",
                  "khoai tây chiên"),
        negatives=("mỡ hành",),
        source="NHLBI/NIH - Choose Heart-Healthy Foods (rối loạn lipid máu)",
    ),
    "fatty_liver": _ConditionRule(
        aliases=("gan nhiễm mỡ",),
        advice="người gan nhiễm mỡ nên tránh rượu bia, hạn chế đồ ngọt và đồ chiên rán",
        keywords=("bia", "rượu", "nước ngọt", "trà sữa", "chiên", "rán", "bánh ngọt",
                  "gà rán", "khoai tây chiên"),
        source="NIDDK/NIH - Eating, Diet, & Nutrition for NAFLD & NASH (gan nhiễm mỡ)",
    ),
    "ckd": _ConditionRule(
        aliases=("thận mạn", "suy thận", "bệnh thận"),
        advice="người bệnh thận mạn cần kiểm soát kali, phospho, natri và lượng đạm",
        keywords=("chuối", "khoai tây", "khoai lang", "nước cam", "cam", "nước dừa",
                  "nội tạng", "dưa muối", "cà muối", "đồ hộp", "xúc xích", "mì gói",
                  "sữa", "phô mai", "đậu đỏ", "đậu đen"),
        negatives=("sữa đậu nành",),
        source="NIDDK/NIH - Healthy Eating for Adults with Chronic Kidney Disease (bệnh thận mạn)",
    ),
}


@lru_cache(maxsize=512)
def _resolve_condition(name: str) -> _ConditionRule | None:
    n = _norm(name)
    # Duyệt "gan nhiễm mỡ" trước "mỡ máu"... không trùng; thứ tự dict là đủ
    for rule in CONDITION_RULES.values():
        if any(alias in n for alias in rule.aliases):
            return rule
    return None


# ---------- Tạo cảnh báo ----------

def _w(level: str, code: str, message: str, source: str | None = None,
       context: str | None = None) -> dict:
    from app.services.source_library import id_for_citation
    return {"level": level, "code": code, "message": message, "source": source, "context": context,
            "source_id": id_for_citation(source, code)}


def _sorted(warnings: list[dict]) -> list[dict]:
    return sorted(warnings, key=lambda w: LEVEL_ORDER.index(w["level"]))


def highest_level(warnings: list[dict]) -> str | None:
    """Mức nghiêm trọng nhất trong danh sách cảnh báo (DANGER > WARNING > INFO)."""
    for level in LEVEL_ORDER:
        if any(w.get("level") == level for w in warnings):
            return level
    return None


def blocking_message(warnings: list[dict]) -> str | None:
    """Chỉ cảnh báo ĐỎ (DANGER - dị ứng / calo dưới ngưỡng an toàn) mới chặn thao tác.

    Cảnh báo CAM (WARNING - bệnh nền) chỉ nhắc nhở, vẫn cho phép tiếp tục sau khi người
    dùng/chuyên viên đã thấy. Trả về thông điệp đỏ đầu tiên, hoặc None nếu không có.
    """
    for w in warnings:
        if w.get("level") == "DANGER":
            return w["message"]
    return None


def _allergen_warnings(text: str, profile: GuardProfile, level: str, subject: str,
                       dishes: tuple[Dish, ...] = ()) -> list[dict]:
    out = []
    for name in profile.allergens:
        group = _resolve_allergen(name)
        if group is None:
            continue
        kw = _first_match(text, group.keywords, group.negatives)
        if kw:
            out.append(_w(level, "ALLERGEN",
                          f"{subject} có “{kw}” - bạn khai báo dị ứng {name.strip()}."))
            continue
        hit = _match_in_dishes(dishes, group.keywords, group.negatives)
        if hit:
            dish, kw = hit
            out.append(_w(level, "ALLERGEN",
                          f"{subject} “{dish.name}” thường có “{kw}” (theo công thức phổ biến) - "
                          f"bạn khai báo dị ứng {name.strip()}. Hãy hỏi lại người nấu."))
    return out


def check_food_text(text: str, profile: GuardProfile) -> list[dict]:
    """Kiểm tra tên/mô tả một món theo dị ứng (đỏ) và bệnh nền (vàng).

    Ngoài chữ có trong tên món, tra thêm bảng món → nguyên liệu để bắt dị ứng ẩn
    ("Bánh xèo" có tôm, "Bún chả" chấm nước mắm).
    """
    dishes = match_dishes(text) if (profile.allergens or profile.conditions) else ()
    out = _allergen_warnings(text, profile, "DANGER", "Món", dishes)
    for name in profile.conditions:
        rule = _resolve_condition(name)
        if rule is None:
            continue
        kw = _first_match(text, rule.keywords, rule.negatives)
        if kw:
            out.append(_w("WARNING", "CONDITION",
                          f"Món có “{kw}” - {rule.advice} (bệnh nền: {name.strip()}).",
                          source=rule.source))
            continue
        hit = _match_in_dishes(dishes, rule.keywords, rule.negatives)
        if hit:
            dish, kw = hit
            out.append(_w("WARNING", "CONDITION",
                          f"Món “{dish.name}” thường có “{kw}” - {rule.advice} (bệnh nền: {name.strip()}).",
                          source=rule.source))
    return _sorted(out)


def check_day_kcal(total_kcal: float, profile: GuardProfile, context: str | None = None) -> list[dict]:
    """Tổng calo một ngày: dưới mức tối thiểu → đỏ; vượt 120% chỉ tiêu → vàng."""
    minimum = min_kcal_for(profile.gender)
    if total_kcal < minimum:
        return [_w("DANGER", "KCAL_LOW",
                   f"Tổng {total_kcal:.0f} kcal/ngày thấp hơn mức tối thiểu an toàn {minimum} kcal.",
                   context=context)]
    target = profile.daily_kcal_target
    if target and total_kcal > target * KCAL_HIGH_RATIO:
        pct = round(total_kcal / target * 100)
        return [_w("WARNING", "KCAL_HIGH",
                   f"Tổng {total_kcal:.0f} kcal vượt {pct}% chỉ tiêu ngày ({target} kcal).",
                   context=context)]
    return []


def _day_ranges(days: list[int]) -> str:
    """[1,2,3,5] → "1-3, 5"."""
    days = sorted(set(days))
    parts, start = [], days[0]
    for prev, cur in zip(days, days[1:] + [None]):
        if cur != prev + 1 if cur is not None else True:
            parts.append(f"{start}-{prev}" if prev > start else f"{start}")
            start = cur
    return ", ".join(parts)


def compact_contexts(locations: list[tuple[int, str | None]]) -> str:
    """[(ngày, bữa), …] → "Trưa, Tối · ngày 1-7" - gom bữa có cùng tập ngày."""
    by_meal: dict[str | None, list[int]] = {}
    for day, meal in locations:
        by_meal.setdefault(meal, []).append(day)
    groups: dict[str, list[str]] = {}   # chuỗi ngày → các bữa, giữ thứ tự xuất hiện
    for meal, days in by_meal.items():
        groups.setdefault(_day_ranges(days), []).append(meal or "")
    out = []
    for days, meals in groups.items():
        names = ", ".join(m for m in meals if m)
        out.append(f"{names} · ngày {days}" if names else f"ngày {days}")
    return "; ".join(out)


def _merge(warnings: list[dict]) -> list[dict]:
    """Gom cảnh báo trùng (cùng code + thông điệp) và rút gọn vị trí xuất hiện."""
    merged: dict[tuple[str, str], dict] = {}
    locs: dict[tuple[str, str], list] = {}
    for w in warnings:
        key = (w["code"], w["message"])
        loc = w.pop("_loc", None)
        merged.setdefault(key, w)
        if loc:
            locs.setdefault(key, []).append(loc)
    for key, w in merged.items():
        if key in locs:
            w["context"] = compact_contexts(locs[key])
    return list(merged.values())


def check_plan(content: dict | None, profile: GuardProfile) -> list[dict]:
    """Kiểm tra toàn bộ thực đơn 7 ngày do AI sinh ra."""
    out: list[dict] = []
    target = profile.daily_kcal_target
    minimum = min_kcal_for(profile.gender)
    if target and target < minimum:
        out.append(_w("DANGER", "TARGET_LOW",
                      f"Chỉ tiêu {target} kcal/ngày thấp hơn mức tối thiểu an toàn {minimum} kcal."))

    days = (content or {}).get("days") if isinstance(content, dict) else None
    dislikes = profile.food_dislikes
    if dislikes:
        from app.services.food_preferences import label_of, match_food_codes
    for i, day in enumerate(days or [], start=1):
        meals = (day or {}).get("meals") or []
        total = 0.0
        for meal in meals:
            if not isinstance(meal, dict):
                continue
            meal_name = str(meal.get("name") or "")
            for w in check_food_text(meal_name, profile):
                out.append({**w, "_loc": (i, meal.get("type") or "Bữa")})
            if dislikes:
                matched = match_food_codes(meal_name, dislikes)
                if matched:
                    labels = ", ".join(label_of(c) for c in matched)
                    out.append({
                        **_w(
                            "INFO",
                            "FOOD_DISLIKE_NOTICE",
                            f"Món chứa nhóm Không ăn ({labels}); lộ trình hiện tại vẫn được giữ nguyên để theo dõi.",
                            source="Hồ sơ Không ăn",
                        ),
                        "_loc": (i, meal.get("type") or "Bữa"),
                    })
            try:
                total += float(meal.get("kcal") or 0)
            except (TypeError, ValueError):
                pass
        if total > 0:
            out.extend({**w, "_loc": (i, None)} for w in check_day_kcal(total, profile))
    return _sorted(_merge(out))


def check_meal_scan(analysis: dict, profile: GuardProfile, consumed_today: float = 0.0) -> list[dict]:
    """Kiểm tra kết quả quét ảnh: độ tin cậy, dị ứng/bệnh nền, vượt chỉ tiêu ngày."""
    if not analysis or not analysis.get("is_food_image"):
        return []
    out: list[dict] = []

    conf = float(analysis.get("confidence") or 0.0)
    if conf < CONF_LOW:
        out.append(_w("DANGER", "LOW_CONFIDENCE",
                      f"AI không chắc chắn về món này (độ tin cậy {conf:.0%}). Hãy chụp lại rõ hơn."))
    elif conf < CONF_HIGH:
        out.append(_w("WARNING", "LOW_CONFIDENCE",
                      f"Độ tin cậy {conf:.0%} - hãy kiểm tra lại tên món và khẩu phần trước khi lưu."))

    text = " . ".join(str(analysis.get(k) or "") for k in ("food_name", "description"))
    out.extend(check_food_text(text, profile))

    kcal = float(analysis.get("calories_kcal") or 0.0)
    target = profile.daily_kcal_target
    if target and kcal > 0 and consumed_today + kcal > target * KCAL_HIGH_RATIO:
        total = consumed_today + kcal
        out.append(_w("WARNING", "KCAL_HIGH",
                      f"Thêm món này, hôm nay bạn sẽ nạp {total:.0f} kcal - "
                      f"vượt {round(total / target * 100)}% chỉ tiêu {target} kcal."))
    return _sorted(out)


def check_chat_reply(reply: str, profile: GuardProfile, citation_count: int) -> list[dict]:
    """Câu trả lời chat: nhắc tới dị nguyên (vàng - có thể chỉ là lời dặn tránh) và
    thiếu trích dẫn tài liệu đã duyệt (xanh - nhắc người dùng kiểm chứng)."""
    out = _allergen_warnings(reply, profile, "WARNING", "Câu trả lời nhắc tới")
    for w in out:
        w["message"] += " Hãy kiểm tra kỹ trước khi áp dụng."
    if citation_count == 0:
        out.append(_w("INFO", "NO_GROUNDING",
                      "Câu trả lời không dựa trên tài liệu đã được chuyên gia duyệt - "
                      "hãy tham khảo thêm ý kiến chuyên môn."))
    return _sorted(out)


# ---------- Cổng kiểm tra an toàn trước khi kích hoạt / khi đọc lộ trình (Pha 0) ----------

# Lưu ý sản phẩm:
# - Không có cảnh báo không chứng minh món hoàn toàn không chứa dị nguyên.
# - Kcal do AI ước tính; ngưỡng +/-20% là ngưỡng kỹ thuật chống AI bịa sai số lượng, không phải ngưỡng y khoa.
# - Giới hạn bài tập MET < 6 với người có bệnh nền là giới hạn thận trọng của sản phẩm, không phải kết luận y khoa.
SAFE_CONDITION_EXERCISE_MET_MAX = 6.0
WALKING_FALLBACK_NAME = "Đi bộ"
KCAL_DEVIATION_RATIO = 0.20


def normalize_exercise_name(name: str | None) -> str:
    """Chuẩn hóa NFC, chữ thường, gộp khoảng trắng; GIỮ nguyên dấu tiếng Việt."""
    s = unicodedata.normalize("NFC", name or "").lower()
    return re.sub(r"\s+", " ", s).strip()


def _catalog_index(exercises_catalog: list[dict] | None) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for ex in exercises_catalog or []:
        if not isinstance(ex, dict):
            continue
        norm = normalize_exercise_name(ex.get("name"))
        if norm:
            index[norm] = ex
    return index


def _exercise_forbidden_by_rules(
    ex_name: str,
    profile: GuardProfile,
    approved_rules: list[dict] | None,
) -> dict | None:
    if not approved_rules or not profile.conditions:
        return None
    norm_ex = normalize_exercise_name(ex_name)
    norm_conds = {_norm(c) for c in profile.conditions}
    for rule in approved_rules:
        if not isinstance(rule, dict):
            continue
        if rule.get("approved") is not True or rule.get("version") is None:
            continue
        cond = _norm(rule.get("condition"))
        if cond and cond not in norm_conds:
            continue
        for bad_ex in rule.get("forbidden_exercises") or []:
            if normalize_exercise_name(str(bad_ex)) == norm_ex:
                return rule
    return None


def validate_plan_for_activation(
    content: dict | None,
    profile: GuardProfile,
    *,
    target_kcal: int | None = None,
    approved_condition_rules: list[dict] | None = None,
    exercises_catalog: list[dict] | None = None,
    weight_kg: float | None = None,
    check_deviation: bool = True,
    allow_exercise_fallback: bool = True,
) -> tuple[bool, list[dict], dict | None]:
    """Kiểm tra an toàn trước khi kích hoạt hoặc khi đọc lộ trình.

    Trả về (is_valid, reasons, sanitized_content).
    - Không thay đổi mức cảnh báo của check_food_text() / check_plan().
    - Cảnh báo bệnh nền theo từ khóa mặc định vẫn là WARNING; chỉ BLOCK bằng
      approved_condition_rules (có version và approved=True).
    """
    days = (content or {}).get("days") if isinstance(content, dict) else None
    if not isinstance(days, list) or (len(days) != 7 and not (content.get("schedule_version") == 1 and 7 <= len(days) <= 360)):
        return False, [_w("DANGER", "INVALID_STRUCTURE", "Thực đơn không có đủ số ngày hợp lệ.")], None

    sanitized = copy.deepcopy(content)
    assert isinstance(sanitized, dict)
    reasons: list[dict] = []
    minimum = min_kcal_for(profile.gender)
    effective_target = target_kcal if target_kcal is not None else profile.daily_kcal_target
    norm_conds = {_norm(c) for c in profile.conditions}
    ex_index = _catalog_index(exercises_catalog) if exercises_catalog is not None else None

    for day_idx, day in enumerate(sanitized["days"], start=1):
        if not isinstance(day, dict):
            reasons.append(_w("DANGER", "INVALID_DAY", f"Ngày {day_idx} không hợp lệ."))
            continue
        meals = day.get("meals") or []
        if not isinstance(meals, list) or not (len(meals) == 3 or (
            len(meals) == 4 and isinstance(meals[3], dict) and meals[3].get('optional') is True
            and str(meals[3].get('type', '')).casefold() in ('phụ', 'snack')
        )):
            reasons.append(_w("DANGER", "INVALID_MEALS", f"Ngày {day_idx} phải có đúng 3 bữa."))
            continue

        day_kcal = 0.0
        for meal in meals:
            if not isinstance(meal, dict):
                reasons.append(_w("DANGER", "INVALID_MEAL", f"Bữa ăn ngày {day_idx} không hợp lệ."))
                continue
            meal_name = str(meal.get("name") or "")
            # 1. Chặn dị ứng (dò cả tên món lẫn bảng món -> nguyên liệu qua match_dishes)
            meal_dishes = match_dishes(meal_name) if profile.allergens else ()
            for w in _allergen_warnings(meal_name, profile, "DANGER", "Món", meal_dishes):
                reasons.append({**w, "context": f"Ngày {day_idx}"})
            # 2. Chặn theo quy tắc bệnh nền ĐÃ ĐƯỢC DUYỆT & CÓ PHIÊN BẢN
            for rule in approved_condition_rules or []:
                if not isinstance(rule, dict):
                    continue
                if rule.get("approved") is not True or rule.get("version") is None:
                    continue
                cond = _norm(rule.get("condition"))
                if cond and cond not in norm_conds:
                    continue
                kws = tuple(str(k) for k in (rule.get("forbidden_keywords") or []))
                negs = tuple(str(n) for n in (rule.get("negatives") or []))
                if kws and _first_match(meal_name, kws, negs):
                    reasons.append(_w(
                        "DANGER",
                        str(rule.get("code") or "CONDITION_RULE_BLOCK"),
                        str(rule.get("message") or f"Món '{meal_name}' vi phạm quy tắc bệnh nền đã duyệt."),
                        context=f"Ngày {day_idx}",
                    ))
            try:
                day_kcal += float(meal.get("kcal") or 0)
            except (TypeError, ValueError):
                pass

        # 3. Chặn tổng kcal ngày dưới sàn an toàn
        if day_kcal < minimum:
            reasons.append(_w(
                "DANGER",
                "KCAL_LOW",
                f"Ngày {day_idx}: tổng {day_kcal:.0f} kcal thấp hơn mức tối thiểu an toàn {minimum} kcal.",
                context=f"Ngày {day_idx}",
            ))

        # 4. Chặn lệch quá +/-20% so với mục tiêu (ngưỡng kỹ thuật khi TẠO; bỏ qua khi ĐỌC)
        if check_deviation and effective_target and effective_target > 0:
            low = effective_target * (1.0 - KCAL_DEVIATION_RATIO)
            high = effective_target * (1.0 + KCAL_DEVIATION_RATIO)
            if day_kcal < low or day_kcal > high:
                reasons.append(_w(
                    "DANGER",
                    "KCAL_DEVIATION",
                    f"Ngày {day_idx}: tổng {day_kcal:.0f} kcal lệch quá ±20% so với mục tiêu {effective_target} kcal.",
                    context=f"Ngày {day_idx}",
                ))

        # 5. Kiểm tra bài tập với người có bệnh nền (danh mục hoặc tự nhập)
        if profile.conditions and ex_index is not None:
            ex = day.get("exercise")
            if not isinstance(ex, dict):
                reasons.append(_w("DANGER", "INVALID_EXERCISE", f"Ngày {day_idx}: thiếu thông tin bài tập."))
                continue
            if ex.get("type") == "REST" and not ex.get("activities"):
                continue
            names = [str(a.get("name") or "") for a in ex.get("activities") or [] if isinstance(a, dict)]
            names = names or [str(ex.get("name") or "")]
            ex_name = next((
                name for name in names
                if not (matched := ex_index.get(normalize_exercise_name(name)))
                or not 0 < float(matched.get("met") or 0) < SAFE_CONDITION_EXERCISE_MET_MAX
                or _exercise_forbidden_by_rules(name, profile, approved_condition_rules) is not None
            ), None)
            if ex_name is not None:
                if not allow_exercise_fallback:
                    reasons.append(_w(
                        "DANGER",
                        "EXERCISE_UNSAFE",
                        f"Ngày {day_idx}: bài tập '{ex_name}' không phù hợp với bệnh nền hiện tại "
                        "(chỉ dùng bài trong danh mục có MET < 6).",
                        context=f"Ngày {day_idx}",
                    ))
                    continue
                walk = ex_index.get(normalize_exercise_name(WALKING_FALLBACK_NAME))
                walk_met = float(walk.get("met") or 0) if walk else 0.0
                walk_forbidden = (
                    _exercise_forbidden_by_rules(WALKING_FALLBACK_NAME, profile, approved_condition_rules)
                    if walk else None
                )
                if not walk or walk_met <= 0 or walk_met >= SAFE_CONDITION_EXERCISE_MET_MAX or walk_forbidden is not None:
                    reasons.append(_w(
                        "DANGER",
                        "EXERCISE_UNSAFE_NO_WALKING",
                        f"Ngày {day_idx}: bài tập không phù hợp và không tìm thấy bài '{WALKING_FALLBACK_NAME}' hợp lệ trong danh mục.",
                        context=f"Ngày {day_idx}",
                    ))
                    continue
                try:
                    dur = int(ex.get("duration_min") or 0)
                except (TypeError, ValueError):
                    dur = 0
                if dur < 1 or dur > 600:
                    dur = 30
                w_kg = float(weight_kg) if (weight_kg is not None and weight_kg > 0) else 60.0
                recalc = max(1, round(calories_burned(walk_met, w_kg, dur)))
                ex["name"] = str(walk.get("name") or WALKING_FALLBACK_NAME)
                ex.pop("activities", None)
                ex["duration_min"] = dur
                ex["calories_kcal"] = recalc

    return len(reasons) == 0, reasons, (sanitized if not reasons else None)


def active_plan_safety_status(
    db,
    user,
    plan,
    *,
    approved_condition_rules: list[dict] | None = None,
) -> dict:
    """Kiểm tra lộ trình đang ACTIVE theo hồ sơ hiện tại (không kiểm tra +/-20%)."""
    from app.models import Exercise
    from app.services.body_metrics import latest_body_metric

    profile = replace(profile_from_user(user), daily_kcal_target=plan.daily_kcal_target)
    metric = latest_body_metric(db, user.id)
    weight_kg = float(metric.weight_kg) if metric and metric.weight_kg is not None else None
    catalog = [
        {"name": str(e.name), "met": float(e.met_value) if e.met_value is not None else None}
        for e in db.query(Exercise).all()
    ]
    ok, reasons, _ = validate_plan_for_activation(
        plan.content,
        profile,
        target_kcal=plan.daily_kcal_target,
        approved_condition_rules=approved_condition_rules,
        exercises_catalog=catalog,
        weight_kg=weight_kg,
        check_deviation=False,
        allow_exercise_fallback=False,
    )
    if ok:
        return {"allowed": True, "reason_code": None, "message": None, "reasons": []}
    first = reasons[0]
    return {
        "allowed": False,
        "reason_code": first["code"],
        "message": first["message"],
        "reasons": reasons,
    }
