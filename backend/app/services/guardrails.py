"""Warning Engine & Plan Safety Guardrails - lớp kiểm duyệt rule-based (Python thuần).

Nguyên tắc:
- Deterministic, không nhờ LLM tự kiểm tra chính nó.
- Áp dụng cho cả 3 đầu ra AI: thực đơn sinh ra, kết quả quét ảnh, câu trả lời chat.
- Dị ứng ưu tiên recall hơn precision: nghi ngờ thì cảnh báo/chặn.
- Mỗi rule bệnh lý ghi nguồn tham khảo.
- Trong check_plan(), tách rõ 2 mức:
  + severity = "BLOCK" (level = "DANGER"): chặn cứng không cho lưu/kích hoạt lộ trình.
  + severity = "WARNING" (level = "WARNING" | "INFO"): cảnh báo nhẹ, vẫn cho lưu nhưng gắn cờ.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.services.calorie import (  # noqa: F401 - re-export để giữ tương thích caller cũ
    MIN_KCAL_BY_GENDER,
    MIN_KCAL_DEFAULT,
    min_kcal_for,
)

LEVEL_ORDER = ["DANGER", "WARNING", "INFO"]

# ---------- Ngưỡng ----------

# Vượt quá 120% chỉ tiêu ngày → cảnh báo vàng.
KCAL_HIGH_RATIO = 1.2

# Ngưỡng kỹ thuật kiểm tra độ lệch tổng kcal/ngày trong check_plan():
# lệch > ±25% so với target → BLOCK; lệch nhẹ 15%-25% → WARNING.
KCAL_BLOCK_DEVIATION_RATIO = 0.25
KCAL_WARN_DEVIATION_RATIO = 0.15

# Ngưỡng tỷ lệ kcal từng bữa trong ngày 3 bữa (lệch nhẹ → WARNING).
MEAL_MIN_SHARE_RATIO = 0.10
MEAL_MAX_SHARE_RATIO = 0.60

# Vùng tin cậy của Vision.
CONF_HIGH = 0.7   # ≥ ngưỡng này: tự điền, người dùng chỉ bấm lưu
CONF_LOW = 0.3    # < ngưỡng này: yêu cầu chụp lại; ở giữa: yêu cầu xác nhận khẩu phần

DISCLAIMER = "NutriSmart chỉ hỗ trợ tham khảo, không thay thế chẩn đoán hay tư vấn của bác sĩ."


# ---------- Hồ sơ dùng để kiểm tra ----------

@dataclass(frozen=True)
class GuardProfile:
    gender: str | None = None
    allergens: tuple[str, ...] = ()
    conditions: tuple[str, ...] = ()
    daily_kcal_target: int | None = None


def profile_from_user(user) -> GuardProfile:
    """Gom dị ứng/bệnh nền từ danh mục chuẩn + ô tự khai báo."""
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
    return GuardProfile(
        gender=getattr(info, "gender", None),
        allergens=tuple(a for a in allergens if a and a.strip()),
        conditions=tuple(c for c in conditions if c and c.strip()),
        daily_kcal_target=getattr(info, "daily_calorie_target", None),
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

# "Thủy sản" bao trùm cả giáp xác/nhuyễn thể lẫn cá (tách riêng để không làm phình nhóm cá/hải sản có vỏ).
_AQUATIC_ALLERGEN_GROUP = _Group(
    aliases=("thủy sản", "thủy hải sản"),
    keywords=tuple(dict.fromkeys(ALLERGEN_GROUPS["shellfish"].keywords + ALLERGEN_GROUPS["fish"].keywords)),
    negatives=("ruốc thịt", "ruốc gà", "ruốc heo", "ruốc bò", "chà bông",
               "cá nhân", "cá thể", "cá tính", "cá cược"),
)

# Dị nguyên không qua đường ăn uống → Warning Engine thực phẩm bỏ qua.
NON_FOOD_ALLERGENS = {"latex", "bụi nhà", "phấn hoa", "lông động vật", "penicillin", "aspirin",
                      "mạt bụi", "nấm mốc"}


@lru_cache(maxsize=512)
def _resolve_allergen(name: str) -> _Group | None:
    """Tên dị nguyên người dùng khai báo → nhóm trong từ điển (hoặc nhóm nguyên văn)."""
    n = _norm(name)
    if n.startswith("dị ứng "):
        n = n[len("dị ứng "):].strip()
    if not n or n in NON_FOOD_ALLERGENS:
        return None
    if n in _AQUATIC_ALLERGEN_GROUP.aliases:
        return _AQUATIC_ALLERGEN_GROUP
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


# ---------- Bệnh nền: bảng chống chỉ định món ăn ----------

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
        source="Bộ Y tế - QĐ 361/QĐ-BYT (25/01/2014), Hướng dẫn chẩn đoán và điều trị các bệnh cơ xương khớp",
    ),
    "diabetes": _ConditionRule(
        aliases=("đái tháo đường", "tiểu đường"),
        advice="người đái tháo đường típ 2 nên hạn chế đường đơn và thực phẩm có chỉ số đường huyết cao",
        keywords=("đường", "chè", "nước ngọt", "trà sữa", "bánh ngọt", "bánh kem", "kẹo", "mứt",
                  "nước mía", "mật ong", "siro", "sữa đặc", "xôi", "kem", "bánh flan",
                  "nước ép"),
        negatives=("không đường", "ít đường", "đường huyết", "chè xanh", "nước chè"),
        source="Bộ Y tế - QĐ 5481/QĐ-BYT (30/12/2020), Hướng dẫn chẩn đoán và điều trị đái tháo đường típ 2",
    ),
    "hypertension": _ConditionRule(
        aliases=("tăng huyết áp", "cao huyết áp", "huyết áp cao"),
        advice="người tăng huyết áp nên giảm muối/natri (dưới 5 g muối mỗi ngày)",
        keywords=("dưa muối", "cà muối", "dưa cải muối", "cá khô", "mực khô", "khô bò",
                  "khô gà", "tôm khô", "xúc xích", "lạp xưởng", "thịt nguội", "giăm bông",
                  "mì gói", "mì tôm", "đồ hộp", "mắm tôm", "mắm nêm", "mắm ruốc", "ruốc",
                  "snack", "muối ớt", "nhiều muối"),
        source="Bộ Y tế - QĐ 3192/QĐ-BYT (31/08/2010), Hướng dẫn chẩn đoán và điều trị tăng huyết áp; WHO Fact sheet Salt reduction: < 5 g muối/ngày",
    ),
    "dyslipidemia": _ConditionRule(
        aliases=("rối loạn lipid", "mỡ máu", "cholesterol"),
        advice="người rối loạn lipid máu nên hạn chế chất béo bão hòa, đồ chiên rán và nội tạng",
        keywords=("chiên", "rán", "quay", "mỡ", "da gà", "ba chỉ", "nội tạng", "lòng heo",
                  "lòng lợn", "óc heo", "xúc xích", "lạp xưởng", "bơ thực vật", "gà rán",
                  "khoai tây chiên"),
        negatives=("mỡ hành",),
        source="Hội Tim mạch học Quốc gia Việt Nam - Khuyến cáo về chẩn đoán và điều trị rối loạn lipid máu (2015)",
    ),
    "fatty_liver": _ConditionRule(
        aliases=("gan nhiễm mỡ",),
        advice="người gan nhiễm mỡ nên tránh rượu bia, hạn chế đồ ngọt và đồ chiên rán",
        keywords=("bia", "rượu", "nước ngọt", "trà sữa", "chiên", "rán", "bánh ngọt",
                  "gà rán", "khoai tây chiên"),
        source="Viện Dinh dưỡng Quốc gia - Khuyến nghị chế độ ăn cho người gan nhiễm mỡ",
    ),
    "ckd": _ConditionRule(
        aliases=("thận mạn", "suy thận", "bệnh thận"),
        advice="người bệnh thận mạn cần kiểm soát kali, phospho, natri và lượng đạm",
        keywords=("chuối", "khoai tây", "khoai lang", "nước cam", "cam", "nước dừa",
                  "nội tạng", "dưa muối", "cà muối", "đồ hộp", "xúc xích", "mì gói",
                  "sữa", "phô mai", "đậu đỏ", "đậu đen"),
        negatives=("sữa đậu nành",),
        source="Bộ Y tế - QĐ 2388/QĐ-BYT (12/08/2024), Hướng dẫn chẩn đoán và điều trị bệnh thận mạn và một số bệnh lý thận",
    ),
}

# Bổ sung rule kiểm duyệt lộ trình cho bệnh tim mạch và dạ dày (không làm đổi eval check_food_text).
_PLAN_EXTRA_CONDITION_RULES: dict[str, _ConditionRule] = {
    "cardiovascular": _ConditionRule(
        aliases=("mạch vành", "tim mạch", "bệnh tim", "suy tim", "rối loạn nhịp tim"),
        advice="người bệnh tim mạch cần tránh thực phẩm nhiều muối, chất béo bão hòa, đồ chiên rán và rượu bia",
        keywords=("dưa muối", "cà muối", "xúc xích", "lạp xưởng", "thịt nguội", "mì gói", "mì tôm",
                  "đồ hộp", "nội tạng", "lòng heo", "lòng bò", "óc heo", "ba chỉ", "chiên", "rán",
                  "gà rán", "khoai tây chiên", "nhiều muối", "bia", "rượu"),
        negatives=("mỡ hành",),
        source="Hội Tim mạch học Quốc gia Việt Nam - Khuyến cáo dinh dưỡng cho bệnh lý tim mạch",
    ),
    "gastric": _ConditionRule(
        aliases=("trào ngược dạ dày", "đau dạ dày", "viêm loét dạ dày", "dạ dày"),
        advice="người bệnh dạ dày/trào ngược nên tránh rượu bia, cà phê, đồ quá cay và chiên ngập dầu",
        keywords=("bia", "rượu", "cà phê", "sa tế", "ớt cay", "chiên ngập dầu", "chiên nhiều dầu",
                  "nước ngọt", "dưa muối", "cà muối"),
        source="Bộ Y tế - Hướng dẫn dinh dưỡng cho người bệnh tiêu hóa",
    ),
}


@lru_cache(maxsize=512)
def _resolve_condition(name: str, *, include_plan_extras: bool = False) -> _ConditionRule | None:
    n = _norm(name)
    for rule in CONDITION_RULES.values():
        if any(alias in n for alias in rule.aliases):
            return rule
    if include_plan_extras:
        for rule in _PLAN_EXTRA_CONDITION_RULES.values():
            if any(alias in n for alias in rule.aliases):
                return rule
    return None


# ---------- Bệnh nền: bảng chống chỉ định bài tập ----------

@dataclass(frozen=True)
class _ExerciseConditionRule:
    aliases: tuple[str, ...]
    max_safe_met: float
    forbidden_keywords: tuple[str, ...]
    advice: str
    source: str
    negatives: tuple[str, ...] = ("không cường độ cao", "nhẹ nhàng", "vừa phải", "cường độ thấp")


_EXERCISE_CONDITION_RULES: tuple[_ExerciseConditionRule, ...] = (
    _ExerciseConditionRule(
        aliases=("tăng huyết áp", "cao huyết áp", "huyết áp cao", "tim mạch", "bệnh tim", "mạch vành", "suy tim", "rối loạn nhịp tim"),
        max_safe_met=6.0,
        forbidden_keywords=(
            "hiit", "cường độ cao", "high intensity", "tabata", "crossfit",
            "chạy nước rút", "nước rút", "sprint", "nâng tạ nặng", "tạ nặng",
            "cử tạ", "powerlifting", "deadlift", "squat nặng", "burpee",
            "plyometric", "nhảy dây", "leo cầu thang", "chạy bền", "chạy nhanh",
            "boxing", "đấm bốc", "kickboxing", "gắng sức tối đa",
        ),
        advice="người có bệnh tim mạch / tăng huyết áp không nên tập cường độ cao, chạy nước rút hoặc nâng tạ nặng",
        source="Hội Tim mạch học Việt Nam / ESC Guidelines on Sports Cardiology & Exercise in Patients with Cardiovascular Disease",
    ),
    _ExerciseConditionRule(
        aliases=("khớp", "thoái hóa khớp", "viêm khớp", "gout", "gút", "đau khớp", "thoát vị đĩa đệm", "loãng xương", "cột sống"),
        max_safe_met=7.0,
        forbidden_keywords=(
            "hiit", "cường độ cao", "high intensity", "tabata", "crossfit",
            "chạy nước rút", "nước rút", "sprint", "nhảy dây", "burpee",
            "plyometric", "nhảy cao", "nhảy xa", "bật nhảy", "leo cầu thang",
            "nâng tạ nặng", "tạ nặng", "cử tạ", "powerlifting", "deadlift",
            "chạy bộ nhanh", "bóng đá", "bóng rổ", "bóng chuyền",
        ),
        advice="người có bệnh lý khớp / gout nên tránh bài tập va chạm mạnh, bật nhảy hoặc tải nặng lên khớp",
        source="Bộ Y tế - QĐ 361/QĐ-BYT (25/01/2014), Hướng dẫn chẩn đoán và điều trị các bệnh cơ xương khớp",
    ),
    _ExerciseConditionRule(
        aliases=("thận mạn", "suy thận", "bệnh thận", "hen phế quản", "hen suyễn", "phổi tắc nghẽn", "copd"),
        max_safe_met=6.0,
        forbidden_keywords=(
            "hiit", "cường độ cao", "high intensity", "tabata", "crossfit",
            "chạy nước rút", "nước rút", "sprint", "nâng tạ nặng", "tạ nặng",
            "burpee", "nhảy dây", "chạy bền", "leo cầu thang", "gắng sức tối đa",
        ),
        advice="người có bệnh lý thận / hô hấp không nên tập các bài gắng sức cường độ cao",
        source="Bộ Y tế - Hướng dẫn phục hồi chức năng và vận động an toàn cho bệnh mạn tính",
    ),
)

_DEFAULT_CONDITION_EXERCISE_RULE = _ExerciseConditionRule(
    aliases=(),
    max_safe_met=8.0,
    forbidden_keywords=(
        "hiit", "cường độ cao", "high intensity", "tabata", "crossfit",
        "chạy nước rút", "nước rút", "sprint", "nâng tạ nặng", "tạ nặng",
        "cử tạ", "powerlifting", "burpee", "gắng sức tối đa",
    ),
    advice="người có bệnh nền cần tránh bài tập cường độ cực cao khi chưa có đánh giá chuyên môn",
    source="NutriSmart - Nguyên tắc thận trọng vận động với người có bệnh nền",
)


def _resolve_exercise_rule(condition_name: str) -> _ExerciseConditionRule:
    n = _norm(condition_name)
    for rule in _EXERCISE_CONDITION_RULES:
        if any(alias in n for alias in rule.aliases):
            return rule
    return _DEFAULT_CONDITION_EXERCISE_RULE


def _extract_exercise_text(exercise: dict | str | None) -> tuple[str, str]:
    """Trả (tên bài tập, văn bản đầy đủ gồm tên + cường độ nếu có)."""
    if isinstance(exercise, dict):
        name = str(exercise.get("name") or "").strip()
        intensity = str(exercise.get("intensity") or "").strip()
        full = " ".join(p for p in (name, intensity) if p)
        return name, full
    if isinstance(exercise, str):
        text = exercise.strip()
        return text, text
    return "", ""


def _lookup_exercise_met(ex_name: str, exercises_catalog: list[dict] | None) -> float | None:
    if not exercises_catalog or not ex_name:
        return None
    norm_name = _norm(ex_name)
    exact: dict[str, float] = {}
    candidates: list[tuple[str, float]] = []
    for item in exercises_catalog:
        if not isinstance(item, dict):
            continue
        cat_name = _norm(str(item.get("name") or ""))
        met = item.get("met") if item.get("met") is not None else item.get("met_value")
        if not cat_name or met is None:
            continue
        try:
            met_val = float(met)
        except (TypeError, ValueError):
            continue
        exact[cat_name] = met_val
        candidates.append((cat_name, met_val))

    if norm_name in exact:
        return exact[norm_name]
    for cat_name, met_val in sorted(candidates, key=lambda x: len(x[0]), reverse=True):
        if _word_re(cat_name).search(norm_name):
            return met_val
    return None


# ---------- Tạo & phân loại cảnh báo ----------

def _w(
    level: str,
    code: str,
    message: str,
    source: str | None = None,
    context: str | None = None,
    *,
    severity: str | None = None,
) -> dict:
    item = {
        "level": level,
        "code": code,
        "message": message,
        "source": source,
        "context": context,
    }
    if severity is not None:
        item["severity"] = severity
    return item


def is_blocking_violation(item: dict) -> bool:
    """True nếu cảnh báo thuộc mức BLOCK (chặn lưu/kích hoạt lộ trình)."""
    if not isinstance(item, dict):
        return False
    sev = item.get("severity")
    if sev is not None:
        return sev == "BLOCK"
    return item.get("level") == "DANGER"


def blocking_violations(warnings: list[dict]) -> list[dict]:
    """Lọc danh sách lỗi mức BLOCK."""
    return [w for w in (warnings or []) if is_blocking_violation(w)]


def warning_violations(warnings: list[dict]) -> list[dict]:
    """Lọc danh sách cảnh báo nhẹ mức WARNING (vẫn cho lưu)."""
    return [w for w in (warnings or []) if not is_blocking_violation(w)]


def blocked_day_indices(warnings: list[dict]) -> list[int]:
    """Danh sách chỉ số ngày (1..7) duy nhất, tăng dần có ít nhất một lỗi BLOCK."""
    days: set[int] = set()
    for w in blocking_violations(warnings):
        for d in w.get("days") or ():
            if isinstance(d, int) and d >= 1:
                days.add(d)
    return sorted(days)


def _sorted(warnings: list[dict]) -> list[dict]:
    return sorted(warnings, key=lambda w: LEVEL_ORDER.index(w["level"]))


def _allergen_warnings(
    text: str,
    profile: GuardProfile,
    level: str,
    subject: str,
    dishes: tuple[Dish, ...] = (),
    *,
    severity: str | None = None,
) -> list[dict]:
    out = []
    for name in profile.allergens:
        group = _resolve_allergen(name)
        if group is None:
            continue
        kw = _first_match(text, group.keywords, group.negatives)
        if kw:
            out.append(_w(
                level,
                "ALLERGEN",
                f"{subject} có “{kw}” - bạn khai báo dị ứng {name.strip()}.",
                severity=severity,
            ))
            continue
        hit = _match_in_dishes(dishes, group.keywords, group.negatives)
        if hit:
            dish, kw = hit
            out.append(_w(
                level,
                "ALLERGEN",
                f"{subject} “{dish.name}” thường có “{kw}” (theo công thức phổ biến) - "
                f"bạn khai báo dị ứng {name.strip()}. Hãy hỏi lại người nấu.",
                severity=severity,
            ))
    return out


def _condition_warnings(
    text: str,
    profile: GuardProfile,
    level: str,
    dishes: tuple[Dish, ...] = (),
    *,
    include_plan_extras: bool = False,
    severity: str | None = None,
) -> list[dict]:
    out = []
    for name in profile.conditions:
        rule = _resolve_condition(name, include_plan_extras=include_plan_extras)
        if rule is None:
            continue
        kw = _first_match(text, rule.keywords, rule.negatives)
        if kw:
            out.append(_w(
                level,
                "CONDITION",
                f"Món có “{kw}” - {rule.advice} (bệnh nền: {name.strip()}).",
                source=rule.source,
                severity=severity,
            ))
            continue
        hit = _match_in_dishes(dishes, rule.keywords, rule.negatives)
        if hit:
            dish, kw = hit
            out.append(_w(
                level,
                "CONDITION",
                f"Món “{dish.name}” thường có “{kw}” - {rule.advice} (bệnh nền: {name.strip()}).",
                source=rule.source,
                severity=severity,
            ))
    return out


def check_food_text(text: str, profile: GuardProfile) -> list[dict]:
    """Kiểm tra tên/mô tả một món theo dị ứng (đỏ) và bệnh nền (vàng).

    Ngoài chữ có trong tên món, tra thêm bảng món → nguyên liệu để bắt dị ứng ẩn
    ("Bánh xèo" có tôm, "Bún chả" chấm nước mắm).
    """
    dishes = match_dishes(text) if (profile.allergens or profile.conditions) else ()
    out = _allergen_warnings(text, profile, "DANGER", "Món", dishes)
    out.extend(_condition_warnings(text, profile, "WARNING", dishes, include_plan_extras=False))
    return _sorted(out)


def check_plan_meal(text: str, profile: GuardProfile) -> list[dict]:
    """Kiểm tra một món ăn trong thực đơn lộ trình: cả dị ứng và bệnh nền đều là BLOCK."""
    dishes = match_dishes(text) if (profile.allergens or profile.conditions) else ()
    out = _allergen_warnings(text, profile, "DANGER", "Món", dishes, severity="BLOCK")
    out.extend(
        _condition_warnings(
            text,
            profile,
            "DANGER",
            dishes,
            include_plan_extras=True,
            severity="BLOCK",
        )
    )
    return _sorted(out)


def check_exercise(
    exercise: dict | str | None,
    profile: GuardProfile,
    *,
    exercises_catalog: list[dict] | None = None,
) -> list[dict]:
    """Kiểm tra bài tập theo bệnh nền: trả lỗi BLOCK nếu cường độ/loại hình chống chỉ định."""
    if not profile.conditions:
        return []
    ex_name, ex_text = _extract_exercise_text(exercise)
    if not ex_text:
        return []

    met = _lookup_exercise_met(ex_name, exercises_catalog)
    out: list[dict] = []
    for cond in profile.conditions:
        rule = _resolve_exercise_rule(cond)
        kw = _first_match(ex_text, rule.forbidden_keywords, rule.negatives)
        met_unsafe = met is not None and met >= rule.max_safe_met
        if kw or met_unsafe:
            detail = f"cường độ cao (MET {met:.1f} ≥ {rule.max_safe_met:.0f})" if met_unsafe and not kw else f"“{kw}”"
            out.append(_w(
                "DANGER",
                "EXERCISE_CONTRAINDICATION",
                f"Bài tập “{ex_name}” ({detail}) không an toàn cho người có bệnh nền {cond.strip()} - {rule.advice}.",
                source=rule.source,
                severity="BLOCK",
            ))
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
    """Gom cảnh báo trùng (cùng code + thông điệp) và rút gọn vị trí + danh sách ngày."""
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
            w["days"] = sorted({day for day, _ in locs[key]})
        else:
            w.setdefault("days", [])
    return list(merged.values())


def check_plan(
    content: dict | None,
    profile: GuardProfile,
    *,
    exercises_catalog: list[dict] | None = None,
    check_target_deviation: bool = True,
) -> list[dict]:
    """Cổng kiểm duyệt toàn bộ thực đơn: phân tách rõ mức BLOCK (DANGER) và WARNING."""
    out: list[dict] = []
    target = profile.daily_kcal_target
    minimum = min_kcal_for(profile.gender)
    if target is not None and target < minimum:
        out.append(_w(
            "DANGER",
            "TARGET_LOW",
            f"Chỉ tiêu {target} kcal/ngày thấp hơn mức tối thiểu an toàn {minimum} kcal.",
            severity="BLOCK",
        ))

    days = (content or {}).get("days") if isinstance(content, dict) else None
    all_meal_names: list[str] = []

    for i, day in enumerate(days or [], start=1):
        if not isinstance(day, dict):
            continue
        meals = day.get("meals") or []
        if not isinstance(meals, list):
            meals = []

        total = 0.0
        meal_kcals: list[tuple[str, float]] = []
        for meal in meals:
            if not isinstance(meal, dict):
                continue
            meal_type = str(meal.get("type") or "Bữa")
            meal_name = str(meal.get("name") or "")
            if meal_name.strip():
                all_meal_names.append(_norm(re.sub(r"\[[^\]]*\]", "", meal_name)))

            for w in check_plan_meal(meal_name, profile):
                out.append({**w, "_loc": (i, meal_type)})
            try:
                mk = float(meal.get("kcal") or 0)
            except (TypeError, ValueError):
                mk = 0.0
            total += mk
            meal_kcals.append((meal_type, mk))

        if total > 0:
            if total < minimum:
                out.append({
                    **_w(
                        "DANGER",
                        "KCAL_LOW",
                        f"Tổng {total:.0f} kcal/ngày thấp hơn mức tối thiểu an toàn {minimum} kcal.",
                        severity="BLOCK",
                    ),
                    "_loc": (i, None),
                })
            elif target and target > 0:
                diff_ratio = abs(total - target) / target
                if check_target_deviation and diff_ratio > KCAL_BLOCK_DEVIATION_RATIO:
                    out.append({
                        **_w(
                            "DANGER",
                            "KCAL_DEVIATION",
                            f"Tổng {total:.0f} kcal/ngày lệch quá ±25% so với mục tiêu {target} kcal.",
                            severity="BLOCK",
                        ),
                        "_loc": (i, None),
                    })
                elif total > target * KCAL_HIGH_RATIO:
                    pct = round(total / target * 100)
                    out.append({
                        **_w(
                            "WARNING",
                            "KCAL_HIGH",
                            f"Tổng {total:.0f} kcal vượt {pct}% chỉ tiêu ngày ({target} kcal).",
                            severity="WARNING",
                        ),
                        "_loc": (i, None),
                    })
                elif check_target_deviation and diff_ratio > KCAL_WARN_DEVIATION_RATIO:
                    out.append({
                        **_w(
                            "WARNING",
                            "KCAL_DRIFT",
                            f"Tổng {total:.0f} kcal/ngày hơi lệch so với mục tiêu {target} kcal.",
                            severity="WARNING",
                        ),
                        "_loc": (i, None),
                    })

            if len(meal_kcals) == 3:
                for meal_type, mk in meal_kcals:
                    if mk <= 0:
                        continue
                    share = mk / total
                    if share < MEAL_MIN_SHARE_RATIO or share > MEAL_MAX_SHARE_RATIO:
                        out.append({
                            **_w(
                                "WARNING",
                                "MEAL_KCAL_IMBALANCE",
                                f"Phân bổ năng lượng bữa {meal_type} ({mk:.0f} kcal, {round(share * 100)}%) chưa cân đối.",
                                severity="WARNING",
                            ),
                            "_loc": (i, meal_type),
                        })

        if "exercise" in day and day.get("exercise") is not None:
            for ew in check_exercise(day.get("exercise"), profile, exercises_catalog=exercises_catalog):
                out.append({**ew, "_loc": (i, "Vận động")})

    if isinstance(days, list) and len(days) >= 3 and len(all_meal_names) >= len(days) * 3:
        unique_count = len(set(all_meal_names))
        if unique_count < min(6, len(days) * 2):
            out.append(_w(
                "WARNING",
                "LOW_VARIETY",
                f"Thực đơn thiếu đa dạng món ăn (chỉ có {unique_count} món khác nhau trong {len(days)} ngày).",
                severity="WARNING",
            ))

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
