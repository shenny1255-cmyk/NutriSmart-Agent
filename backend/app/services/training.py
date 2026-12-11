"""Lịch luyện tập nâng cao: danh mục bài tập do nhóm soạn và quy tắc xếp lịch (không dùng AI).

Gợi ý chung, không thay thế tư vấn y tế. Hồ sơ có bệnh nền thì bỏ bài rủi ro, không tập đến
failure và tối đa 5 buổi mỗi tuần.
"""
from __future__ import annotations

from app.services.calorie import calories_burned

LEVELS = ("beginner", "intermediate", "advanced")
GROUPS = ("chest", "back", "shoulders", "arms", "legs", "glutes", "core")
# Dụng cụ đang có → các mức bài tập làm được
_EQUIPMENT = {"none": {"none"}, "home": {"none", "home"}, "gym": {"none", "home", "gym"}}


def _ex(name, group, form, equipment, pose, cue, met, avoid=(), level="beginner"):
    return {"name": name, "group": group, "form": form, "equipment": equipment, "pose": pose,
            "cue": cue, "met": met, "avoid": set(avoid), "level": level}


CATALOG: dict[str, dict] = {
    "barbell-squat": _ex("Squat với thanh tạ", "legs", "weight", "gym", "squat", "Giữ lưng thẳng, đầu gối theo hướng mũi chân, hạ đến khi đùi song song sàn.", 5.0, ("heart", "joint"), "intermediate"),
    "goblet-squat": _ex("Squat ôm tạ", "legs", "weight", "home", "squat", "Ôm tạ sát ngực, hạ hông ra sau, gót chân luôn chạm sàn.", 5.0),
    "leg-press": _ex("Đạp đùi trên máy", "legs", "weight", "gym", "squat", "Không khóa khớp gối khi duỗi, lưng áp sát đệm.", 5.0),
    "deadlift": _ex("Deadlift", "glutes", "weight", "gym", "hinge", "Giữ thanh tạ sát chân, lưng phẳng, đẩy hông ra trước khi đứng lên.", 6.0, ("heart", "joint"), "intermediate"),
    "romanian-deadlift": _ex("Romanian deadlift với tạ đơn", "glutes", "weight", "home", "hinge", "Gối hơi chùng, đẩy hông ra sau đến khi căng đùi sau.", 5.0),
    "bodyweight-squat": _ex("Squat không tạ", "legs", "calisthenics", "none", "squat", "Hạ hông như ngồi ghế, ngực mở, gối không đổ vào trong.", 4.0),
    "lunge": _ex("Chùng chân (lunge)", "legs", "calisthenics", "none", "lunge", "Bước dài, hạ gối sau gần sàn, thân người thẳng.", 4.0, ("joint",)),
    "glute-bridge": _ex("Nâng hông (glute bridge)", "glutes", "calisthenics", "none", "bridge", "Siết mông khi nâng, không ưỡn lưng.", 3.5),
    "calf-raise": _ex("Nhón bắp chân", "legs", "calisthenics", "none", "stand", "Nhón hết biên độ, hạ chậm.", 3.0),
    "bench-press": _ex("Đẩy ngực với thanh tạ", "chest", "weight", "gym", "press", "Vai ép xuống ghế, hạ thanh đến giữa ngực, không nảy tạ.", 5.0, ("heart",), "intermediate"),
    "db-press": _ex("Đẩy ngực với tạ đơn", "chest", "weight", "home", "press", "Hạ tạ ngang ngực, khuỷu tay chếch 45 độ.", 4.5),
    "chest-machine": _ex("Đẩy ngực trên máy", "chest", "weight", "gym", "press", "Chỉnh ghế để tay cầm ngang ngực, thở ra khi đẩy.", 4.0),
    "push-up": _ex("Hít đất", "chest", "calisthenics", "none", "pushup", "Thân thẳng từ đầu đến gót, hạ ngực gần sàn.", 4.0),
    "db-row": _ex("Kéo tạ đơn một tay", "back", "weight", "home", "row", "Kéo khuỷu về hông, không xoay người.", 4.5),
    "lat-pulldown": _ex("Kéo xô trên máy", "back", "weight", "gym", "pull", "Kéo thanh về ngực trên, hạ vai trước khi kéo.", 4.5),
    "pull-up": _ex("Hít xà", "back", "calisthenics", "gym", "pull", "Bắt đầu từ tay thẳng, kéo cằm qua xà.", 6.0, ("heart",), "intermediate"),
    "superman": _ex("Nâng lưng nằm sấp (superman)", "back", "calisthenics", "none", "superman", "Nâng nhẹ tay chân, giữ 2 giây, mắt nhìn xuống.", 3.0),
    "overhead-press": _ex("Đẩy vai qua đầu", "shoulders", "weight", "home", "overhead", "Siết bụng, không ưỡn lưng khi đẩy.", 4.5, ("heart",)),
    "lateral-raise": _ex("Dang tay ngang với tạ", "shoulders", "weight", "home", "raise", "Nâng đến ngang vai, khuỷu hơi cong.", 3.5),
    "pike-push-up": _ex("Hít đất chổng mông (pike)", "shoulders", "calisthenics", "none", "pushup", "Hông cao, hạ đỉnh đầu xuống giữa hai tay.", 4.0, ("heart",), "intermediate"),
    "arm-circle": _ex("Xoay vai không tạ", "shoulders", "calisthenics", "none", "raise", "Xoay chậm, vòng nhỏ rồi lớn dần.", 2.8),
    "db-curl": _ex("Cuốn tay trước với tạ", "arms", "weight", "home", "curl", "Khuỷu giữ sát thân, hạ chậm.", 3.5),
    "triceps-pushdown": _ex("Đẩy tay sau trên cáp", "arms", "weight", "gym", "curl", "Chỉ cẳng tay di chuyển, duỗi hết tay.", 3.5),
    "chair-dip": _ex("Chống đẩy tay sau trên ghế", "arms", "calisthenics", "none", "dip", "Ghế phải vững, hạ đến khi khuỷu gập 90 độ.", 3.8, ("joint",)),
    "plank": _ex("Plank", "core", "calisthenics", "none", "plank", "Giữ thân thẳng, thở đều, không nín thở.", 3.0),
    "crunch": _ex("Gập bụng", "core", "calisthenics", "none", "crunch", "Cuộn vai lên khỏi sàn, không kéo cổ.", 3.0),
    "dead-bug": _ex("Dead bug", "core", "calisthenics", "none", "deadbug", "Lưng dưới áp sàn, duỗi tay chân đối diện.", 3.0),
    "walking": _ex("Đi bộ nhanh", "cardio", "cardio", "none", "run", "Nhịp thở nhanh hơn nhưng vẫn nói chuyện được.", 4.3),
    "cycling": _ex("Đạp xe", "cardio", "cardio", "gym", "bike", "Chỉnh yên ngang hông, đạp đều.", 6.0),
    "running": _ex("Chạy bộ", "cardio", "cardio", "none", "run", "Tiếp đất nhẹ, bước ngắn.", 8.0, ("heart", "joint")),
    "jumping-jack": _ex("Bật nhảy dang tay chân", "cardio", "cardio", "none", "jack", "Tiếp đất bằng nửa bàn chân trước.", 7.0, ("heart", "joint")),
    "burpee": _ex("Burpee", "cardio", "cardio", "none", "pushup", "Giữ bụng căng khi bật chân ra sau.", 8.0, ("heart", "joint"), "intermediate"),
}

_RISK_WORDS = {
    "heart": ("huyết áp", "tim mạch", "bệnh tim", "suy tim", "mạch vành", "đột quỵ", "thận", "hen", "copd", "thai"),
    "joint": ("khớp", "loãng xương", "gout", "gút", "thoát vị", "đĩa đệm", "chấn thương", "thai"),
}

_FULL = ("full", "Toàn thân", ("legs", "chest", "back", "glutes", "shoulders", "core", "arms"))
_UPPER = ("upper", "Thân trên", ("chest", "back", "shoulders", "arms", "core"))
_LOWER = ("lower", "Thân dưới", ("legs", "glutes", "core"))
_PUSH = ("push", "Đẩy: ngực, vai, tay sau", ("chest", "shoulders", "arms", "core"))
_PULL = ("pull", "Kéo: lưng, tay trước", ("back", "arms", "core"))
_LEGS = ("legs", "Chân, mông", ("legs", "glutes", "core"))
_LIGHT = ("light", "Hồi phục nhẹ", ("core",))
_SPLITS = {
    3: (_FULL, _FULL, _FULL),
    4: (_UPPER, _LOWER, _UPPER, _LOWER),
    5: (_PUSH, _PULL, _LEGS, _UPPER, _LOWER),
    6: (_PUSH, _PULL, _LEGS, _PUSH, _PULL, _LEGS),
    7: (_PUSH, _PULL, _LEGS, _PUSH, _PULL, _LEGS, _LIGHT),
}
# 0 = Thứ Hai
_WEEKDAYS = {3: (0, 2, 4), 4: (0, 1, 3, 4), 5: (0, 1, 2, 4, 5), 6: (0, 1, 2, 3, 4, 5), 7: (0, 1, 2, 3, 4, 5, 6)}
_REPS = {"LOSE_WEIGHT": ("12–15", 60), "GAIN_MUSCLE": ("8–12", 90)}


def risks_from(conditions) -> set[str]:
    text = " ".join(str(c) for c in conditions or []).lower()
    return {risk for risk, words in _RISK_WORDS.items() if any(w in text for w in words)}


def max_days(has_condition: bool) -> int:
    return 5 if has_condition else 7


def _usable(settings: dict, risks: set[str]) -> list[str]:
    forms = set(settings["forms"]) or {"weight"}
    gear = _EQUIPMENT[settings["equipment"]]
    level = LEVELS.index(settings["level"])
    safe = [i for i, e in CATALOG.items()
            if e["equipment"] in gear and not (e["avoid"] & risks) and LEVELS.index(e["level"]) <= level]
    wanted = [i for i in safe if CATALOG[i]["form"] in forms]
    # Hình thức đã chọn không đủ cho một nhóm cơ (hoặc không có dụng cụ) thì bù bằng bài tự trọng
    covered = {CATALOG[i]["group"] for i in wanted}
    wanted += [i for i in safe if CATALOG[i]["form"] == "calisthenics" and CATALOG[i]["group"] not in covered]
    return wanted


def _sets(exercise: dict, settings: dict, goal: str, has_condition: bool) -> list[dict]:
    if exercise["form"] == "cardio":
        return [{"reps": "10 phút", "rir": None}]
    reps, _ = _REPS.get(goal, ("10–12", 75))
    if exercise["pose"] == "plank":
        reps = "30 giây"
    count = 2 if settings["level"] == "beginner" else (4 if settings["level"] == "advanced" else 3)
    sets = [{"reps": reps, "rir": 2} for _ in range(count)]
    if not has_condition and settings["level"] != "beginner":
        sets[-1]["rir"] = 0  # hiệp cuối tập đến failure
    return sets


def build_week(settings: dict, goal: str, risks: set[str], weight_kg, has_condition: bool | None = None) -> list[dict]:
    has_condition = bool(risks) if has_condition is None else has_condition
    days = min(int(settings["days_per_week"]), max_days(has_condition))
    usable = _usable(settings, risks)
    priority = set(settings.get("priority_groups") or [])
    cardio = [i for i in usable if CATALOG[i]["form"] == "cardio"]
    if not cardio:  # luôn có bài khởi động
        cardio = ["walking"]
    week = []
    for index, (key, focus, groups) in enumerate(_SPLITS[days]):
        pools = {g: [i for i in usable if CATALOG[i]["group"] == g] for g in groups}
        target = 4 if key == "light" else min(8, 5 + (days >= 5) + bool(priority & set(groups)))
        order = sorted(groups, key=lambda g: g not in priority)
        picked: list[str] = []
        turn = 0
        while len(picked) < target and turn < 6:
            for group in order:
                pool = pools[group]
                take = 2 if group in priority and turn == 0 else 1
                for step in range(take):
                    if pool and len(picked) < target:
                        # Xoay vòng theo buổi để các buổi giống tên không trùng bài
                        move = pool[(index + turn + step) % len(pool)]
                        if move not in picked:
                            picked.append(move)
            turn += 1
        moves = [cardio[index % len(cardio)]] + picked
        wants_finisher = "cardio" in settings["forms"] or goal == "LOSE_WEIGHT" or key == "light"
        if wants_finisher and len(cardio) > 1:
            moves.append(cardio[(index + 1) % len(cardio)])
        exercises = [{"id": i, **{k: CATALOG[i][k] for k in ("name", "group", "form", "pose", "cue")},
                      "sets": _sets(CATALOG[i], settings, goal, has_condition),
                      "rest_seconds": _REPS.get(goal, ("", 75))[1]} for i in moves]
        minutes = sum(10 if m["form"] == "cardio" else len(m["sets"]) * 2 for m in exercises)
        met = sum(CATALOG[i]["met"] for i in moves) / len(moves)
        week.append({"weekday": _WEEKDAYS[days][index], "focus": focus, "exercises": exercises,
                     "minutes": minutes, "kcal": round(calories_burned(met, weight_kg or 60, minutes))})
    return week
