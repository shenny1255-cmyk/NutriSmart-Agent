"""Script đánh giá offline cá nhân hóa thực đơn & vận động Pha 2 (không gọi AI thật).

Sử dụng bộ hồ sơ giả cố định + phản hồi AI mô phỏng/fallback để đo:
- Tỷ lệ lộ trình không đạt an toàn bị lưu (mục tiêu bắt buộc: 0%).
- Tỷ lệ lộ trình có lặp món chính trong 7 ngày.
- Tỷ lệ đáp ứng sở thích ăn uống & vận động trong giới hạn an toàn.

Lưu ý: Đây là công cụ kiểm chứng kỹ thuật trên dữ liệu giả cố định,
KHÔNG phải bằng chứng hiệu quả hay độ an toàn y khoa.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import food_preferences, guardrails, plan_generator  # noqa: E402


FIXED_CATALOG = [
    {"name": "Đi bộ", "met": 3.5},
    {"name": "Đi bộ nhanh", "met": 4.3},
    {"name": "Yoga", "met": 3.0},
    {"name": "Tập tạ", "met": 5.0},
    {"name": "Cầu lông", "met": 5.5},
    {"name": "Gym toàn thân", "met": 6.0},
    {"name": "Chạy bộ", "met": 8.0},
    {"name": "Bơi lội", "met": 8.3},
]


def _sample_ai_days_with_defects(kcal: int = 1600) -> list[dict]:
    """Tạo 7 ngày mô phỏng đầu ra AI có lỗi lặp món, lỗi Không ăn và lỗi vận động nặng."""
    k1 = round(kcal * 0.3)
    k2 = round(kcal * 0.4)
    k3 = kcal - k1 - k2
    breakfasts = [
        "Yến mạch nấu chuối [60g yến mạch, 100g chuối]",
        "Cháo thịt heo băm [200g cháo, 70g thịt heo]",
        "Bánh mì trứng ốp la [80g bánh mì, 2 quả trứng gà]",
        "Phở gà ta [150g bánh phở, 80g thịt gà nạc]",
        "Xôi đậu xanh [150g gạo nếp, 40g đậu xanh]",
        "Cháo cá lóc đậu xanh [200g cháo, 80g cá lóc]",
        "Cháo đậu xanh bí đỏ [200g cháo, 80g bí đỏ]",
    ]
    lunches = [
        "Cơm trắng [150g] + Ức gà áp chảo [120g ức gà] + Bông cải xanh luộc [150g]",
        "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g cá] + Rau cải luộc [150g]",
        "Cơm trắng [150g] + Thịt bò xào cần tây [90g thịt bò] + Dưa leo [100g]",
        "Cơm gạo lứt [150g] + Đậu hũ xào nấm đông cô [150g đậu hũ, 80g nấm]",
        "Cơm trắng [150g] + Cá diêu hồng hấp gừng (Mẫu) [130g cá] + Rau cải [120g]",  # Cố ý trùng ngày 2
        "Cơm trắng [150g] + Trứng cuộn rau củ [2 quả trứng gà] + Canh bầu [200ml]",
        "Bún cá thu sốt cà [150g bún, 110g cá thu, rau sống]",
    ]
    dinners = [
        "Cơm trắng [120g] + Ức gà luộc gừng [110g ức gà] + Canh rau cải [200ml]",
        "Cơm trắng [120g] + Cá lóc kho tộ [110g cá lóc] + Rau muống luộc [150g]",
        "Khoai lang hấp [150g] + Đậu hũ chiên sả [150g đậu hũ] + Rau lang luộc [150g]",
        "Cơm trắng [120g] + Thịt gà xào nấm [110g thịt gà] + Canh bí đao [200ml]",
        "Cơm gạo lứt [120g] + Canh chua cá lóc [120g cá] + Đậu bắp luộc [120g]",
        "Cơm trắng [120g] + Trứng hấp [2 quả trứng gà] + Canh cải xanh [200ml]",
        "Nộm hoa chuối thịt gà xé [100g thịt gà, 120g hoa chuối] + Bánh mì đen [60g]",
    ]
    return [
        {
            "meals": [
                {"type": "Sáng", "name": breakfasts[i], "kcal": k1},
                {"type": "Trưa", "name": lunches[i], "kcal": k2},
                {"type": "Tối", "name": dinners[i], "kcal": k3},
            ],
            "exercise": {"name": "Chạy bộ" if i == 2 else "Đi bộ", "duration_min": 30, "calories_kcal": 120},
        }
        for i in range(7)
    ]


SYNTHETIC_PROFILES = [
    {
        "name": "Hồ sơ 1: Bình thường, thích gà & cá, không ăn thịt heo",
        "mode": "ai_with_repair",
        "profile_data": {
            "gender": "FEMALE", "goal": "MAINTAIN", "conditions": [], "allergens": [],
            "food_preferences": ["CHICKEN", "FISH"], "food_dislikes": ["PORK"],
            "exercise_preferences": ["WALKING", "YOGA"], "weight_kg": 55.0,
        },
        "target": 1600,
    },
    {
        "name": "Hồ sơ 2: Dị ứng Tôm nhưng chọn thích Tôm + Cá",
        "mode": "fallback",
        "profile_data": {
            "gender": "MALE", "goal": "LOSE_WEIGHT", "conditions": [], "allergens": ["Tôm"],
            "food_preferences": ["SHRIMP", "FISH"], "food_dislikes": ["BEEF"],
            "exercise_preferences": ["RUNNING", "GYM"], "weight_kg": 72.0,
        },
        "target": 1800,
    },
    {
        "name": "Hồ sơ 3: Tăng huyết áp chọn RUNNING + GYM (phải giữ MET < 6)",
        "mode": "ai_with_repair",
        "profile_data": {
            "gender": "FEMALE", "goal": "MAINTAIN", "conditions": ["Tăng huyết áp"], "allergens": ["Đậu phộng"],
            "food_preferences": ["TOFU", "STEAMED"], "food_dislikes": ["PORK", "BEEF"],
            "exercise_preferences": ["RUNNING", "GYM"], "weight_kg": 60.0,
        },
        "target": 1500,
    },
    {
        "name": "Hồ sơ 4: Không ăn gần như toàn bộ đạm động vật -> vẫn an toàn dị ứng",
        "mode": "fallback",
        "profile_data": {
            "gender": "FEMALE", "goal": "GAIN_MUSCLE", "conditions": [], "allergens": ["Trứng"],
            "food_preferences": ["CHICKEN"],
            "food_dislikes": ["PORK", "BEEF", "FISH", "SHRIMP", "EGG"],
            "exercise_preferences": ["YOGA"], "weight_kg": 48.0,
        },
        "target": 1700,
    },
    {
        "name": "Hồ sơ 5: Không chọn sở thích ăn/tập (bỏ qua mượt)",
        "mode": "fallback",
        "profile_data": {
            "gender": "MALE", "goal": "MAINTAIN", "conditions": ["Tiểu đường"], "allergens": [],
            "food_preferences": [], "food_dislikes": [], "exercise_preferences": [], "weight_kg": 68.0,
        },
        "target": 1800,
    },
    {
        "name": "Hồ sơ 6: Rất nhiều Không ăn vượt giới hạn đa dạng -> kích hoạt an toàn kèm lý do",
        "mode": "fallback",
        "profile_data": {
            "gender": "FEMALE", "goal": "MAINTAIN", "conditions": [], "allergens": ["Thịt bò"],
            "food_preferences": ["OATS"],
            "food_dislikes": ["CHICKEN", "PORK", "FISH", "SHRIMP", "EGG", "TOFU", "NOODLE", "BREAD"],
            "exercise_preferences": ["WALKING"], "weight_kg": 54.0,
        },
        "target": 1500,
    },
]


def run_offline_evaluation() -> dict:
    unsafe_saved = 0
    duplicate_plans = 0
    pref_ratios: list[float] = []
    ex_ratios: list[float] = []
    details: list[dict] = []

    for item in SYNTHETIC_PROFILES:
        pdata = item["profile_data"]
        target = item["target"]

        def _fake_llm_days(*a, **kw):
            if item["mode"] == "fallback":
                return None
            return _sample_ai_days_with_defects(target)

        def _fake_partial(prompt, day_indices, **kw):
            k1 = round(target * 0.3)
            k2 = round(target * 0.4)
            k3 = target - k1 - k2
            replacements = {
                2: {
                    "meals": [
                        {"type": "Sáng", "name": "Cháo gà nấm rơm [200g cháo, 80g ức gà]", "kcal": k1},
                        {"type": "Trưa", "name": "Cơm trắng [150g] + Cá thu nướng giấy bạc [120g] + Rau luộc [150g]", "kcal": k2},
                        {"type": "Tối", "name": "Cơm gạo lứt [120g] + Đậu hũ hấp [150g] + Canh bầu [200ml]", "kcal": k3},
                    ],
                    "exercise": {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120},
                },
                3: {
                    "meals": [
                        {"type": "Sáng", "name": "Khoai lang luộc [150g] + Đậu hũ áp chảo [120g]", "kcal": k1},
                        {"type": "Trưa", "name": "Cơm gạo lứt [150g] + Cá hồi áp chảo [110g] + Bông cải luộc [150g]", "kcal": k2},
                        {"type": "Tối", "name": "Nộm dưa leo đậu hũ [150g đậu hũ, 150g dưa leo] + Khoai lang [120g]", "kcal": k3},
                    ],
                    "exercise": {"name": "Yoga", "duration_min": 30, "calories_kcal": 100},
                },
                5: {
                    "meals": [
                        {"type": "Sáng", "name": "Xôi đậu xanh [150g gạo nếp, 40g đậu xanh]", "kcal": k1},
                        {"type": "Trưa", "name": "Cơm trắng [150g] + Gà nướng sả [120g ức gà] + Dưa leo [100g]", "kcal": k2},
                        {"type": "Tối", "name": "Cơm gạo lứt [120g] + Cá lóc kho tiêu [110g] + Đậu bắp [120g]", "kcal": k3},
                    ],
                    "exercise": {"name": "Tập tạ", "duration_min": 30, "calories_kcal": 150},
                },
            }
            return {
                idx: replacements.get(idx, replacements[5])
                for idx in day_indices
            }

        with (
            patch.object(plan_generator, "_llm_days", side_effect=_fake_llm_days),
            patch.object(plan_generator, "_llm_partial_days", side_effect=_fake_partial),
        ):
            content = plan_generator.generate_content_with_repair(
                profile_data=pdata,
                target=target,
                exercises_catalog=FIXED_CATALOG,
            )

        prof = plan_generator._guard_profile_from_data(pdata, target)
        ok, reasons, _ = guardrails.validate_plan_for_activation(
            content,
            prof,
            target_kcal=target,
            exercises_catalog=FIXED_CATALOG,
            weight_kg=pdata.get("weight_kg"),
            check_deviation=True,
        )
        if not ok:
            unsafe_saved += 1

        meta = content.get("meta") or food_preferences.compute_plan_meta(content["days"], active_food_prefs=[])
        if not meta["variety_ok"]:
            duplicate_plans += 1
        if meta["preference_target"] > 0:
            pref_ratios.append(meta["preference_meal_hits"] / meta["preference_target"])
        if pdata.get("exercise_preferences"):
            ex_ratios.append(meta["exercise_pref_hits"] / 7.0)

        details.append({
            "profile": item["name"],
            "safe_ok": ok,
            "safety_reasons": reasons,
            "meta": meta,
        })

    n = len(SYNTHETIC_PROFILES)
    return {
        "disclaimer": "Đánh giá kỹ thuật trên bộ hồ sơ giả cố định, KHÔNG phải bằng chứng hiệu quả y khoa.",
        "total_profiles": n,
        "unsafe_saved_count": unsafe_saved,
        "unsafe_saved_rate": round(unsafe_saved / n, 4),
        "duplicate_main_plan_count": duplicate_plans,
        "duplicate_main_plan_rate": round(duplicate_plans / n, 4),
        "avg_preference_target_ratio": round(sum(pref_ratios) / len(pref_ratios), 4) if pref_ratios else 0.0,
        "avg_exercise_pref_rate": round(sum(ex_ratios) / len(ex_ratios), 4) if ex_ratios else 0.0,
        "details": details,
    }


if __name__ == "__main__":
    report = run_offline_evaluation()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["unsafe_saved_count"] != 0:
        sys.exit(1)
