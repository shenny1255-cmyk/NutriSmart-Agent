"""Xếp lịch vận động theo mục tiêu, sở thích và thể trạng.

Bám cẩm nang hoạt động thể lực của Bộ Y tế (pa-moh-vn): ít nhất 5 buổi và 150 phút mỗi tuần,
tăng cơ từ 2 buổi, từ 60 tuổi thêm thăng bằng 3 buổi. Chi tiết số phút là quy tắc của ứng dụng,
không phải phác đồ y khoa. Mỗi buổi tập: 70% thời lượng cho môn yêu thích (hoặc bài chính
theo mục tiêu), 30% cho bài bổ trợ khác loại. An toàn luôn đứng trước sở thích.
"""
from __future__ import annotations

from app.schemas import EXERCISE_PREFERENCE_LABELS
from app.services import guardrails
from app.services.calorie import calories_burned

STRENGTH = ("Tập tạ", "Tập tại nhà", "Gym toàn thân", "Chống đẩy")
BALANCE = ("Thái cực quyền", "Bài tập thăng bằng")
AEROBIC = ("Đi bộ nhanh", "Đạp xe", "Bơi lội", "Đi bộ")
LIGHT = ("Đi bộ", "Yoga", "Giãn cơ", "Thái cực quyền", "Pilates")
HIGH_IMPACT = ("Nhảy dây", "HIIT", "Chạy bền", "Chạy bộ", "Leo cầu thang", "Chống đẩy")
LIGHT_MINUTES = 20
MAIN_SHARE = 0.7
# Giảm cân/giữ cân: bài chính hiếu khí đủ 30 phút thì 5 buổi đạt 150 phút hiếu khí mỗi tuần.
AEROBIC_FLOOR_GOALS = ("LOSE_WEIGHT", "MAINTAIN")
MIN_AEROBIC_MAIN = 30

PREFERENCE_EXERCISES = {
    "WALKING": ("Đi bộ nhanh", "Đi bộ"),
    "RUNNING": ("Chạy bộ", "Chạy bền"),
    "CYCLING": ("Đạp xe",),
    "SWIMMING": ("Bơi lội",),
    "YOGA": ("Yoga", "Giãn cơ"),
    "GYM": ("Tập tạ", "Gym toàn thân"),
    "HOME_WORKOUT": ("Tập tại nhà", "Chống đẩy"),
    "TEAM_SPORTS": ("Bóng đá", "Cầu lông", "Bóng rổ", "Bóng chuyền"),
    "FOOTBALL": ("Bóng đá",),
    "BADMINTON": ("Cầu lông",),
    "PICKLEBALL": ("Pickleball",),
    "TENNIS": ("Quần vợt",),
    "TABLE_TENNIS": ("Bóng bàn",),
    "BASKETBALL": ("Bóng rổ",),
    "VOLLEYBALL": ("Bóng chuyền",),
    "AEROBICS": ("Aerobic",),
    "PILATES": ("Pilates",),
    "HIIT": ("HIIT",),
    "MARTIAL_ARTS": ("Võ thuật",),
    "HIKING": ("Leo núi",),
    "JUMP_ROPE": ("Nhảy dây",),
    "STAIRS": ("Leo cầu thang",),
    "TAI_CHI": ("Thái cực quyền",),
}

# Mẫu tuần: T = buổi tập, L = tập nhẹ tùy chọn, R = nghỉ.
PATTERN = "TTTLTTR"
# Các buổi (0..4) trong tuần có bài sức mạnh; từ 60 tuổi các buổi còn lại là thăng bằng.
STRENGTH_SESSIONS = {
    "LOSE_WEIGHT": (0, 1, 2, 3, 4),
    "MAINTAIN": (0, 1, 3, 4),
    "GAIN_MUSCLE": (0, 1, 3, 4),
    "GAIN_WEIGHT": (0, 2, 4),
    "MEDICAL": (0, 1, 3, 4),
}
OLDER_STRENGTH_SESSIONS = (1, 3)
OLDER_AGE = 60
# (phút khởi đầu, phút tối đa) theo mức vận động 1..5 trong hồ sơ.
MINUTES = {
    "LOSE_WEIGHT": ((30, 50), (40, 60), (50, 60), (60, 60), (60, 60)),
    "MAINTAIN": ((30, 40), (40, 40), (40, 50), (50, 50), (50, 50)),
    "GAIN_MUSCLE": ((30, 40), (40, 50), (50, 50), (50, 50), (50, 50)),
    "GAIN_WEIGHT": ((30, 30), (30, 40), (30, 40), (40, 40), (40, 40)),
    "MEDICAL": ((30, 40),) * 5,
}
GOAL_NOTES = {
    "LOSE_WEIGHT": "Giảm cân: 5 buổi tập mỗi tuần, hướng tới 250–300 phút.",
    "MAINTAIN": "Giữ cân: 5 buổi tập mỗi tuần, từ 150 phút.",
    "GAIN_MUSCLE": "Tăng cơ: 5 buổi tập mỗi tuần, ưu tiên bài sức mạnh để phát triển cơ.",
    "GAIN_WEIGHT": "Tăng cân: 5 buổi ngắn mỗi tuần, tránh tiêu hao quá nhiều năng lượng.",
    "MEDICAL": "Theo dõi y tế: 5 buổi mỗi tuần, cường độ nhẹ đến vừa, tăng chậm.",
}


def _favorite_names(prefs) -> list[str]:
    """Đổi mã/nhãn sở thích (hoặc chữ tự nhập) thành tên bài trong danh mục."""
    code_by_label = {guardrails.normalize_exercise_name(v): k for k, v in EXERCISE_PREFERENCE_LABELS.items()}
    names: list[str] = []
    for raw in prefs or ():
        text = str(raw).strip()
        if not text:
            continue
        code = text if text in PREFERENCE_EXERCISES else code_by_label.get(guardrails.normalize_exercise_name(text))
        names.extend(PREFERENCE_EXERCISES.get(code, (text,)))
    return list(dict.fromkeys(names))


def _kind(name: str) -> str:
    if name in STRENGTH:
        return "STRENGTH"
    return "BALANCE" if name in BALANCE else "AEROBIC"


def build(profile: dict, catalog: list[dict], days: int) -> dict:
    """Trả {"days": [mục exercise của từng ngày], "meta": {...}}."""
    goal = profile.get("goal") if profile.get("goal") in MINUTES else "MAINTAIN"
    age = int(profile.get("age") or 30)
    older = age >= OLDER_AGE
    conditions = tuple(profile.get("conditions") or ())
    level = min(5, max(1, int(profile.get("activity_level_id") or 1)))
    weight = float(profile.get("weight_kg") or 0) or 60.0
    gp = guardrails.GuardProfile(conditions=conditions)

    met_by_name: dict[str, float] = {}
    by_norm: dict[str, str] = {}
    blocked: set[str] = set()
    for item in catalog:
        name, met = str(item.get("name") or ""), float(item.get("met") or 0)
        if not name or met <= 0:
            continue
        by_norm[guardrails.normalize_exercise_name(name)] = name
        unsafe = bool(conditions) and (
            met >= guardrails.SAFE_CONDITION_EXERCISE_MET_MAX
            or guardrails._exercise_forbidden_by_rules(name, gp, None) is not None)
        if unsafe or (older and name in HIGH_IMPACT):
            blocked.add(name)
        else:
            met_by_name[name] = met

    notes = [GOAL_NOTES[goal]]
    favorites: list[str] = []
    skipped: list[str] = []
    unknown: list[str] = []
    for wanted in _favorite_names(list(profile.get("exercise_preferences") or ())
                                  + list(profile.get("custom_exercise_preferences") or ())):
        name = by_norm.get(guardrails.normalize_exercise_name(wanted))
        if name is None:
            unknown.append(wanted)
        elif name in blocked:
            skipped.append(name)
        else:
            favorites.append(name)
    if skipped:
        notes.append(f"Không xếp {', '.join(skipped)} để ưu tiên an toàn (bệnh nền hoặc độ tuổi).")
    if unknown:
        notes.append(f"Chưa có trong danh mục bài tập: {', '.join(unknown)}.")

    def available(pool):
        return [n for n in pool if n in met_by_name]

    fallback = available(("Đi bộ",)) or sorted(met_by_name, key=met_by_name.get)[:1]
    strength = available(STRENGTH) if goal.startswith("GAIN") else available(("Tập tại nhà", "Tập tạ", "Gym toàn thân"))
    aerobic = available(AEROBIC) or fallback
    balance = available(BALANCE)
    mains = favorites or (strength if goal.startswith("GAIN") else aerobic) or fallback
    light_pool = [n for n in favorites if n in LIGHT] + [n for n in available(LIGHT) if n not in favorites]

    start, top = MINUTES[goal][level - 1]
    if conditions or older:
        start = min(start, 30)
        top = min(top, 50)
    elif float(profile.get("bmi") or 0) >= 30:
        start = min(start, 40)

    def activity(name: str, minutes: int) -> dict:
        return {"name": name, "duration_min": minutes, "favorite": name in favorites, "kind": _kind(name),
                "calories_kcal": round(calories_burned(met_by_name.get(name, 3.5), weight, minutes))}

    def entry(kind: str, activities: list[dict], name: str | None = None) -> dict:
        return {"type": kind, "optional": kind != "TRAIN",
                "name": name or " + ".join(a["name"] for a in activities),
                "duration_min": sum(a["duration_min"] for a in activities),
                "calories_kcal": sum(a["calories_kcal"] for a in activities),
                "activities": activities}

    output: list[dict] = []
    trained = light_count = 0
    for index in range(days):
        slot = PATTERN[index % 7]
        if slot == "T":
            total = min(top, start + (index // 14) * 10)
            main = mains[trained % len(mains)] if mains else "Đi bộ"
            wants_strength = trained % 5 in (OLDER_STRENGTH_SESSIONS if older else STRENGTH_SESSIONS[goal])
            # Tăng cơ/tăng cân chưa chọn sở thích: buổi không có sức mạnh dùng bài hiếu khí.
            if not favorites and not wants_strength and main in STRENGTH:
                main = aerobic[trained % len(aerobic)]
            if older and balance and not wants_strength:
                pool = balance
            else:
                pool = strength if wants_strength and main not in STRENGTH else aerobic
            others = [n for n in pool if n not in favorites and n != main] or [n for n in pool if n != main]
            # Bài bổ trợ không tính hiếu khí (sức mạnh/thăng bằng) thì kéo dài buổi, vẫn giữ 7:3.
            if (goal in AEROBIC_FLOOR_GOALS and others and _kind(main) == "AEROBIC"
                    and _kind(others[0]) != "AEROBIC"):
                total = max(total, round(MIN_AEROBIC_MAIN / MAIN_SHARE))
            main_minutes = round(total * MAIN_SHARE)
            if others:
                parts = [activity(main, main_minutes), activity(others[trained % len(others)], total - main_minutes)]
            else:
                parts = [activity(main, total)]
            output.append(entry("TRAIN", parts))
            trained += 1
        elif slot == "L" and light_pool:
            output.append(entry("LIGHT", [activity(light_pool[light_count % len(light_pool)], LIGHT_MINUTES)]))
            light_count += 1
        else:
            output.append(entry("REST", [], "Ngày nghỉ"))

    sources = ["pa-moh-vn", "pa-who"]
    if goal == "LOSE_WEIGHT":
        sources += ["pa-weight-loss", "pa-weight-health"]
    elif goal == "MAINTAIN":
        sources += ["pa-weight-health"]
    if any(a["kind"] == "STRENGTH" for day in output for a in day["activities"]):
        sources.append("pa-strength")
    if age >= 65:
        sources.append("pa-older")

    if conditions:
        notes.append("Có bệnh nền: chỉ dùng bài cường độ nhẹ đến vừa (MET dưới 6). Hãy hỏi bác sĩ trước khi tăng mức tập.")
    if goal in AEROBIC_FLOOR_GOALS:
        first_week, last_week = (sum(d["duration_min"] for d in w if d["type"] == "TRAIN")
                                 for w in (output[:7], output[-7:]))
        notes.append("Buổi có bài chính hiếu khí kèm sức mạnh hoặc thăng bằng dài ít nhất "
                     f"{round(MIN_AEROBIC_MAIN / MAIN_SHARE)} phút, để phần hiếu khí đủ {MIN_AEROBIC_MAIN} phút.")
        notes.append(f"Tổng thời gian buổi tập: {first_week} phút ở tuần đầu, {last_week} phút ở tuần cuối.")
    elif days > 14 and top > start:
        notes.append(f"Bắt đầu {start} phút mỗi buổi, tăng 10 phút sau mỗi 2 tuần, tối đa {top} phút.")
    def aerobic_minutes(week_days):
        return sum(a["duration_min"] for d in week_days if d["type"] == "TRAIN" for a in d["activities"]
                   if a["kind"] == "AEROBIC" and met_by_name.get(a["name"], 3.5) >= 3)

    notes.append(f"Phút hiếu khí mỗi tuần (không tính sức mạnh, thăng bằng): "
                 f"{aerobic_minutes(output[:7])} ở tuần đầu, {aerobic_minutes(output[-7:])} ở tuần cuối. "
                 f"Bộ Y tế khuyến nghị 150–300 phút.")
    notes.append("Số ngày và số phút là quy tắc của ứng dụng dựa trên các nguồn bên dưới, không phải chỉ định y khoa.")

    week = [d for d in output[-7:] if d["type"] == "TRAIN"]
    parts = [a for d in output for a in d["activities"] if d["type"] == "TRAIN"]
    total_minutes = sum(a["duration_min"] for a in parts)
    favorite_pct = round(sum(a["duration_min"] for a in parts if a["favorite"]) * 100 / total_minutes) if total_minutes else 0
    return {"days": output, "meta": {
        "sources": sources, "notes": notes, "favorites": favorites,
        "train_days_per_week": PATTERN.count("T"),
        "weekly_minutes": sum(d["duration_min"] for d in week),
        "favorite_minutes_pct": favorite_pct,
    }}


def apply(content: dict, profile: dict, catalog: list[dict] | None) -> dict:
    """Thay phần vận động của mọi ngày trong lộ trình bằng lịch theo quy tắc."""
    if not catalog or not content.get("days"):
        return content
    schedule = build(profile, catalog, len(content["days"]))
    for day, exercise in zip(content["days"], schedule["days"]):
        day["exercise"] = exercise
    content["exercise_meta"] = schedule["meta"]
    if isinstance(content.get("meta"), dict):
        content["meta"]["exercise_pref_hits"] = sum(
            any(a["favorite"] for a in d["activities"]) for d in schedule["days"] if d["type"] == "TRAIN")
    if isinstance(content.get("allocation"), dict):
        content["allocation"]["exercise_preference_actual"] = schedule["meta"]["favorite_minutes_pct"] / 100
    return content
