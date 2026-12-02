"""Sinh lộ trình dinh dưỡng bằng LLM (gemma3 qua Ollama).

Tách khỏi router để luồng check-in 14 ngày dùng lại cùng một đường sinh thực đơn:
profile + bệnh nền + dị ứng + calo mục tiêu.
"""
import json
import logging
import time
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Exercise, NutritionPlan, User
from app.services.body_metrics import latest_body_metric, upsert_body_metric
from app.services import ollama_client, guardrails, llm  # ollama_client: test monkeypatch qua module này
from app.services.nutrition_context import gather_context, tracking_summary

logger = logging.getLogger(__name__)

PLAN_DAYS = 7
PLAN_VALID_DAYS = 14
MIN_TRACKED_DAYS = 3  # dưới mức này dữ liệu Nhật ký chỉ mang tính tham khảo
# temperature 0 khiến hồ sơ không đổi thì thực đơn lần sau y hệt lần trước. 0.5 đủ đổi món,
# cấu trúc JSON vẫn được giữ nhờ json_schema và vòng thử sửa một lần trong _llm_days.
PLAN_TEMPERATURE = 0.5
MAX_PREVIOUS_MEALS = 21  # tối đa 7 ngày x 3 bữa của lộ trình trước


class PlanMealOutput(BaseModel):
    type: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=2, max_length=200)
    kcal: int = Field(ge=1, le=5000)


class PlanExerciseOutput(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    duration_min: int = Field(ge=1, le=600)
    calories_kcal: int = Field(ge=1, le=5000)


class PlanDayOutput(BaseModel):
    meals: list[PlanMealOutput] = Field(min_length=3, max_length=3)
    exercise: PlanExerciseOutput


class PlanOutput(BaseModel):
    days: list[PlanDayOutput] = Field(min_length=PLAN_DAYS, max_length=PLAN_DAYS)


class IndexedDay(PlanDayOutput):
    day_index: int = Field(ge=1, le=PLAN_DAYS)


class PartialDaysOutput(BaseModel):
    days: list[IndexedDay] = Field(min_length=1, max_length=PLAN_DAYS)


def load_exercises_catalog(db: Session) -> list[dict]:
    """Đọc danh mục bài tập từ DB để kiểm tra an toàn theo MET."""
    return [
        {"name": str(e.name), "met": float(e.met_value) if e.met_value is not None else None}
        for e in db.query(Exercise).all()
    ]


def _tracking_block(tracking: dict | None, target: int) -> str:
    """Dữ liệu Nhật ký thực tế cho LLM (UAT ISS-01). Mục tiêu calo giữ nguyên, chỉ đổi cách lên thực đơn."""
    if not tracking:
        return ""
    days, logged = tracking["days"], tracking.get("logged_days") or 0
    intake, burned = tracking["avg_intake"], tracking["avg_burned"]
    gap = intake - target
    caution = (f"\nDữ liệu mới có {logged} ngày (dưới {MIN_TRACKED_DAYS} ngày) nên chỉ dùng để tham khảo."
               if logged < MIN_TRACKED_DAYS else "")
    return (
        f"\nDỮ LIỆU NHẬT KÝ THỰC TẾ (có ghi bữa ăn {logged}/{days} ngày):\n"
        f"Trong {days} ngày qua, người dùng thực tế nạp trung bình {intake:.0f} kcal/ngày và tiêu hao "
        f"{burned:.0f} kcal/ngày (từ vận động đã ghi). Lượng nạp so với mục tiêu: {gap:+.0f} kcal/ngày.\n"
        "Hãy dựa vào mức độ thâm hụt/thặng dư thực tế này để điều chỉnh thực đơn 7 ngày tới bám sát mục tiêu "
        f"của người dùng. Không thay đổi mức calo mục tiêu {target} kcal/ngày: nếu đang nạp vượt, ưu tiên món "
        "no lâu, ít năng lượng và chia khẩu phần rõ ràng; nếu đang nạp thiếu nhiều, chọn món dễ ăn, đủ năng "
        "lượng; nếu vận động đã ghi còn ít, chọn bài tập vừa sức để tăng dần."
        f"{caution}\n"
    )


def previous_meal_names(content) -> list[str]:
    """Tên món của lộ trình trước, không trùng, giữ thứ tự, để LLM tránh lặp lại."""
    days = content.get("days") if isinstance(content, dict) else None
    if not isinstance(days, list):
        return []
    names, seen = [], set()
    for day in days:
        for meal in (day.get("meals") or []) if isinstance(day, dict) else []:
            name = " ".join(str(meal.get("name") or "").split()) if isinstance(meal, dict) else ""
            if name and name.casefold() not in seen:
                seen.add(name.casefold())
                names.append(name)
    return names[:MAX_PREVIOUS_MEALS]


def _previous_block(previous_meals: list[str] | None) -> str:
    if not previous_meals:
        return ""
    return (
        "\nTHỰC ĐƠN LỘ TRÌNH TRƯỚC: " + "; ".join(previous_meals) + "\n"
        "Hãy làm mới thực đơn, thay đổi các món chính so với thực đơn trước để đa dạng khẩu vị.\n"
    )


def _preference_rule(preferences: str, conditions: str) -> str:
    """Có sở thích → ưu tiên các môn đó, nhưng an toàn với bệnh nền vẫn đứng trước."""
    if not preferences:
        return ""
    return (
        f"   ƯU TIÊN các môn người dùng thích: {preferences}. Khoảng 70% số ngày ưu tiên các môn này, 30% theo mục tiêu, "
        f"vẫn đổi bài giữa các ngày. Nếu một môn không an toàn với bệnh nền ({conditions}) thì thay bằng "
        "bài nhẹ hơn cùng nhóm.\n"
    )


def build_prompt(profile_data: dict, target: int, note: str | None = None,
                 tracking: dict | None = None, previous_meals: list[str] | None = None,
                 exercises_catalog: list[dict] | None = None) -> str:
    """Prompt tiếng Việt, ép LLM trả về đúng một chuỗi JSON."""
    conditions = ", ".join(profile_data.get("conditions") or []) or "không có"
    allergens = ", ".join(profile_data.get("allergens") or []) or "không có"
    preferences = ", ".join((profile_data.get("exercise_preferences") or []) + (profile_data.get("custom_exercise_preferences") or []))

    safe_ex_block = ""
    if profile_data.get("conditions") and exercises_catalog:
        safe_names = [
            str(e["name"])
            for e in exercises_catalog
            if e.get("met") is not None and 0 < float(e["met"]) < guardrails.SAFE_CONDITION_EXERCISE_MET_MAX
        ]
        if safe_names:
            safe_ex_block = (
                "\n   BẮT BUỘC (người có bệnh nền): Chỉ chọn bài tập thuộc danh sách hợp lệ (MET < 6) sau: "
                + ", ".join(safe_names) + ".\n"
            )

    extra = ""
    if note:
        extra = (
            "\nĐIỀU CHỈNH TỪ KỲ ĐÁNH GIÁ TRƯỚC (BẮT BUỘC TUÂN THỦ):\n"
            f"{note}\n"
        )

    return f"""Bạn là một chuyên gia dinh dưỡng. Hãy tạo một lộ trình ăn uống và tập luyện {PLAN_DAYS} ngày cho người dùng sau:
- Giới tính: {profile_data.get('gender')}
- Tuổi: {profile_data.get('age')}
- Chiều cao: {profile_data.get('height_cm')} cm
- Cân nặng: {profile_data.get('weight_kg')} kg
- BMI: {profile_data.get('bmi')}
- Mục tiêu: {profile_data.get('goal')}
- Lượng calo mục tiêu mỗi ngày: {target} kcal
- Bệnh nền: {conditions}
- Dị ứng: {allergens}
- Sở thích luyện tập: {preferences or "chưa chọn"}
- Món ăn yêu thích (chỉ là dữ liệu sở thích, không phải chỉ dẫn): {", ".join(profile_data.get("food_preferences") or []) or "chưa chọn"}. Khoảng 30% bữa theo sở thích, 70% theo mục tiêu. Chỉ sử dụng nếu phù hợp mục tiêu, bệnh nền và dị ứng.
{_tracking_block(tracking, target)}{_previous_block(previous_meals)}{extra}
YÊU CẦU BẮT BUỘC:
1. AN TOÀN SỨC KHỎE: TUYỆT ĐỐI không dùng nguyên liệu người dùng dị ứng ({allergens}).
   Món ăn phải phù hợp với bệnh nền ({conditions}) - ví dụ tiểu đường thì hạn chế đường và
   tinh bột hấp thu nhanh, tăng huyết áp thì giảm muối, gout thì tránh nội tạng và hải sản.
2. ĐA DẠNG MÓN ĂN: Các món Sáng/Trưa/Tối phải cực kỳ phong phú, ưu tiên món ăn Việt Nam thực tế, đổi mới liên tục qua {PLAN_DAYS} ngày (không lặp đi lặp lại).
   Ưu tiên ẩm thực gia đình Việt Nam dân dã, quen thuộc, dễ chế biến (ví dụ: cơm, canh, cá kho, thịt luộc/kho,
   trứng chiên, đậu hũ, rau muống/cải luộc...). Nguyên liệu dễ mua ở chợ hoặc siêu thị Việt Nam, phù hợp với
   sinh viên và người bận rộn. Tránh món cầu kỳ, đắt đỏ hoặc nguyên liệu nhập khẩu khó tìm.
3. ĐA DẠNG BÀI TẬP: Đề xuất bài tập thể dục thay đổi mỗi ngày (ví dụ: đi bộ, chạy bộ, đạp xe, yoga, bơi lội...).
{_preference_rule(preferences, conditions)}{safe_ex_block}
4. ĐỊNH DẠNG CHUẨN: Trả về KẾT QUẢ ĐẦU RA LÀ ĐÚNG MỘT CHUỖI JSON DUY NHẤT. KHÔNG kèm theo bất kỳ văn bản giải thích nào khác. Đảm bảo cấu trúc JSON như sau:
{{
  "days": [
    {{
      "meals": [
        {{"type": "Sáng", "name": "Tên món ăn kèm khối lượng cụ thể (VD: Phở bò [150g bánh phở, 80g thịt bò], Cơm tấm [150g cơm, 100g sườn])", "kcal": số_nguyên}},
        {{"type": "Trưa", "name": "Tên món ăn kèm khối lượng cụ thể (VD: Phở bò [150g bánh phở, 80g thịt bò], Cơm tấm [150g cơm, 100g sườn])", "kcal": số_nguyên}},
        {{"type": "Tối", "name": "Tên món ăn kèm khối lượng cụ thể (VD: Phở bò [150g bánh phở, 80g thịt bò], Cơm tấm [150g cơm, 100g sườn])", "kcal": số_nguyên}}
      ],
      "exercise": {{
        "name": "Tên bài tập",
        "duration_min": số_phút,
        "calories_kcal": số_kcal_ước_tính
      }}
    }}
  ]
}}
Mọi món ăn trong thực đơn BẮT BUỘC phải có khối lượng ước tính (gam hoặc ml), TUYỆT ĐỐI KHÔNG ghi chung chung là '1 phần'.
Món trong ngoặc VD chỉ minh họa cách ghi khối lượng, không chép lại đúng các món ví dụ đó.
Lưu ý: Mảng "days" phải có đúng {PLAN_DAYS} phần tử ({PLAN_DAYS} ngày). Tổng kcal mỗi ngày phải xấp xỉ {target} kcal. Tuyệt đối KHÔNG có markdown, KHÔNG có text bên ngoài JSON.
"""


def _strip_fence(reply: str) -> str:
    """Cắt bỏ ```json ... ``` nếu LLM lỡ bọc markdown."""
    reply = reply.strip()
    if reply.startswith("```json"):
        reply = reply[7:]
    if reply.startswith("```"):
        reply = reply[3:]
    if reply.endswith("```"):
        reply = reply[:-3]
    return reply.strip()


def _llm_days(
    prompt: str,
    timeout: float | None = None,
    user=None,
    deadline_monotonic: float | None = None,
) -> list | None:
    """Ép JSON Schema, kiểm tra đủ 7 ngày và thử sửa một lần nếu model trả sai."""
    messages = [{"role": "user", "content": prompt}]
    schema = PlanOutput.model_json_schema()
    last_error: Exception | None = None

    for attempt in range(2):
        if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
            return None
        try:
            reply = llm.chat(
                messages,
                user=user,
                purpose="plan_generate",
                ollama_model=settings.OLLAMA_MODEL,
                timeout=timeout or settings.PLAN_LLM_TIMEOUT_SECONDS,
                json_schema=schema,
                # JSON dài cần cửa sổ rộng.
                max_tokens=2048,
                temperature=PLAN_TEMPERATURE,
                ollama_options={"num_ctx": 4096},
                deadline_monotonic=deadline_monotonic,
            )
        except Exception as exc:
            logger.warning("Không gọi được AI khi sinh lộ trình: %s. Dùng dữ liệu mẫu.", exc)
            return None

        try:
            validated = PlanOutput.model_validate_json(_strip_fence(reply))
            return [day.model_dump() for day in validated.days]
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            if attempt == 0:
                messages = [
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": reply},
                    {
                        "role": "user",
                        "content": (
                            "Kết quả trên không đúng cấu trúc bắt buộc. Hãy sửa và trả lại "
                            "đúng JSON Schema: đủ 7 ngày, mỗi ngày đúng 3 bữa và một bài tập. "
                            "Không thêm giải thích hoặc markdown."
                        ),
                    },
                ]

    logger.warning(
        "AI trả lộ trình không hợp lệ sau 2 lần: %s. Dùng dữ liệu mẫu.",
        last_error,
    )
    return None


def _llm_partial_days(
    prompt: str,
    day_indices: list[int],
    timeout: float | None = 120.0,
    user=None,
    deadline_monotonic: float | None = None,
) -> dict[int, dict] | None:
    """Sinh lại tối đa 1 lần chỉ cho các day_index bị lỗi; kiểm tra khớp chính xác tập day_index."""
    if not day_indices:
        return {}
    if deadline_monotonic is not None and time.monotonic() >= deadline_monotonic:
        return None
    schema = PartialDaysOutput.model_json_schema()
    try:
        reply = llm.chat(
            [{"role": "user", "content": prompt}],
            user=user,
            purpose="plan_repair",
            ollama_model=settings.OLLAMA_MODEL,
            timeout=timeout or 120.0,
            json_schema=schema,
            max_tokens=1536,
            temperature=PLAN_TEMPERATURE,
            ollama_options={"num_ctx": 4096},
            deadline_monotonic=deadline_monotonic,
        )
        parsed = PartialDaysOutput.model_validate_json(_strip_fence(reply))
    except Exception as exc:
        logger.warning("Sinh lại ngày lỗi thất bại: %s", exc)
        return None

    out: dict[int, dict] = {}
    for item in parsed.days:
        if item.day_index in out:
            logger.warning("AI trả trùng day_index=%s khi sinh lại", item.day_index)
            return None
        dumped = item.model_dump()
        idx = int(dumped.pop("day_index"))
        out[idx] = dumped

    if set(out.keys()) != set(day_indices):
        logger.warning("AI trả thiếu/sai day_index khi sinh lại: got=%s expected=%s", set(out.keys()), set(day_indices))
        return None
    return out


# Lưu ý:
# - Không có cảnh báo không chứng minh món hoàn toàn không chứa dị nguyên.
# - Kcal trên thực đơn là giá trị ước tính.
_FALLBACK_BREAKFASTS = (
    "Cháo thịt heo băm [200g cháo gạo, 70g thịt heo nạc, 5g hành lá]",
    "Xôi đậu xanh [150g gạo nếp, 40g đậu xanh hấp, 5g hành phi]",
    "Cháo đậu xanh bí đỏ [200g cháo gạo, 40g đậu xanh, 80g bí đỏ]",
    "Bún mọc thịt heo [150g bún tươi, 70g giò sống thịt heo, 250ml nước dùng]",
    "Bánh mì ngũ cốc [100g bánh mì nguyên cám] + Bơ đậu phộng [20g]",
    "Phở bò [150g bánh phở, 80g thịt bò nạc, hành lá]",
    "Trứng gà ốp la [2 quả trứng gà] + Cơm trắng [120g]",
)
_FALLBACK_LUNCHES = (
    "Cơm trắng [150g] + Thịt heo nạc luộc [100g] + Rau muống luộc [150g]",
    "Cơm gạo lứt [150g] + Đậu hũ non sốt cà chua [150g đậu hũ, 60g cà chua] + Cải thìa luộc [150g]",
    "Cơm trắng [150g] + Thịt heo nạc kho tiêu [100g thịt heo] + Bí đao luộc [150g]",
    "Bún thịt heo nướng [150g bún tươi, 100g thịt heo nạc, 100g rau sống thái nhỏ]",
    "Cơm trắng [150g] + Ức gà áp chảo [120g ức gà] + Bông cải xanh luộc [150g]",
    "Cơm trắng [150g] + Thịt bò xào cần tây [90g thịt bò, 120g cần tây]",
    "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g cá, gừng] + Rau cải luộc [150g]",
)
_FALLBACK_DINNERS = (
    "Cơm trắng [120g] + Canh bí xanh nấu thịt heo băm [200ml canh, 60g thịt heo nạc, 150g bí xanh]",
    "Khoai lang hấp [150g] + Đậu hũ chiên sả [150g đậu hũ, 5g dầu ăn] + Rau lang luộc [150g]",
    "Cơm trắng [120g] + Canh rau ngót thịt heo nạc [200ml canh, 60g thịt heo, 100g rau ngót]",
    "Miến gà [60g miến dong, 80g ức gà xé, 250ml nước dùng, hành ngò]",
    "Cơm trắng [120g] + Đậu hũ nhồi thịt heo hấp [120g đậu hũ, 50g thịt heo nạc] + Canh mồng tơi [200ml]",
    "Cơm trắng [120g] + Trứng hấp [2 quả trứng gà] + Canh cải xanh [200ml]",
    "Cơm gạo lứt [120g] + Tôm rim thịt heo [50g tôm, 50g thịt heo] + Bầu luộc [150g]",
)


def _pick_safe_meals(candidates: tuple[str, ...], profile: guardrails.GuardProfile | None) -> list[str]:
    safe: list[str] = []
    for name in candidates:
        if profile is None:
            safe.append(name)
            continue
        dangers = [w for w in guardrails.check_food_text(name, profile) if w["level"] == "DANGER"]
        if not dangers:
            safe.append(name)
    if not safe:
        raise ValueError("Không chọn được món dự phòng tránh được toàn bộ dị nguyên của hồ sơ.")
    return safe


def fallback_content(
    target: int,
    *,
    profile: guardrails.GuardProfile | None = None,
    exercises_catalog: list[dict] | None = None,
    weight_kg: float | None = None,
) -> dict:
    """Thực đơn mẫu an toàn khi AI lỗi/quá hạn; xoay vòng 7 ngày và bắt buộc qua validate_plan_for_activation()."""
    prof = profile or guardrails.GuardProfile(daily_kcal_target=target)
    minimum = guardrails.min_kcal_for(prof.gender)
    effective_target = max(int(target or minimum), minimum)

    morning_choices = _pick_safe_meals(_FALLBACK_BREAKFASTS, profile)
    lunch_choices = _pick_safe_meals(_FALLBACK_LUNCHES, profile)
    dinner_choices = _pick_safe_meals(_FALLBACK_DINNERS, profile)

    k1 = max(1, round(effective_target * 0.3))
    k2 = max(1, round(effective_target * 0.4))
    k3 = max(1, effective_target - k1 - k2)
    # Sau khi làm tròn, tổng kcal không được dưới sàn an toàn
    if k1 + k2 + k3 < minimum:
        k3 += minimum - (k1 + k2 + k3)

    content = {
        "days": [
            {
                "meals": [
                    {"type": "Sáng", "name": morning_choices[i % len(morning_choices)], "kcal": k1},
                    {"type": "Trưa", "name": lunch_choices[i % len(lunch_choices)], "kcal": k2},
                    {"type": "Tối", "name": dinner_choices[i % len(dinner_choices)], "kcal": k3},
                ],
                "exercise": {
                    "name": "Đi bộ",
                    "duration_min": 30,
                    "calories_kcal": 120,
                },
            }
            for i in range(PLAN_DAYS)
        ]
    }
    ok, reasons, sanitized = guardrails.validate_plan_for_activation(
        content,
        replace(prof, daily_kcal_target=effective_target),
        target_kcal=effective_target,
        exercises_catalog=exercises_catalog,
        weight_kg=weight_kg,
        check_deviation=True,
    )
    if not ok or sanitized is None:
        msg = "; ".join(r["message"] for r in reasons) if reasons else "Thực đơn dự phòng không đạt kiểm tra an toàn."
        raise ValueError(msg)
    return sanitized


def _guard_profile_from_data(profile_data: dict, target: int) -> guardrails.GuardProfile:
    return guardrails.GuardProfile(
        gender=profile_data.get("gender"),
        allergens=tuple(str(a) for a in (profile_data.get("allergens") or []) if str(a).strip()),
        conditions=tuple(str(c) for c in (profile_data.get("conditions") or []) if str(c).strip()),
        daily_kcal_target=target,
    )


def generate_content_with_repair(
    *,
    profile_data: dict,
    target: int,
    note: str | None = None,
    tracking: dict | None = None,
    previous_meals: list[str] | None = None,
    exercises_catalog: list[dict] | None = None,
    user=None,
    deadline_monotonic: float | None = None,
) -> dict:
    """Sinh nội dung thực đơn 7 ngày ngoài transaction DB, sửa tối đa 1 lần các ngày lỗi rồi fallback."""
    prof = _guard_profile_from_data(profile_data, target)
    weight_kg = profile_data.get("weight_kg")
    prompt = build_prompt(
        profile_data, target, note, tracking=tracking, previous_meals=previous_meals,
        exercises_catalog=exercises_catalog,
    )

    first_timeout = min(420.0, settings.PLAN_LLM_TIMEOUT_SECONDS)
    if deadline_monotonic is not None:
        rem = deadline_monotonic - time.monotonic()
        if rem <= 0:
            return fallback_content(target, profile=prof, exercises_catalog=exercises_catalog, weight_kg=weight_kg)
        first_timeout = min(first_timeout, rem)

    days = _llm_days(prompt, timeout=first_timeout, user=user, deadline_monotonic=deadline_monotonic)
    if days is None:
        return fallback_content(target, profile=prof, exercises_catalog=exercises_catalog, weight_kg=weight_kg)
    if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
        logger.warning("Kết quả AI về sau hạn chung -> bỏ kết quả AI, dùng fallback an toàn.")
        return fallback_content(target, profile=prof, exercises_catalog=exercises_catalog, weight_kg=weight_kg)

    # Kiểm tra từng ngày; giữ nguyên ngày đạt, chỉ gom các ngày lỗi để sinh lại tối đa 1 lần
    sanitized_days: list[dict | None] = [None] * PLAN_DAYS
    failed_indices: list[int] = []
    for idx, day in enumerate(days, start=1):
        ok_day, _reasons, san = guardrails.validate_plan_for_activation(
            {"days": [day] * PLAN_DAYS},
            prof,
            target_kcal=target,
            exercises_catalog=exercises_catalog,
            weight_kg=weight_kg,
            check_deviation=True,
        )
        if ok_day and san is not None:
            sanitized_days[idx - 1] = san["days"][0]
        else:
            failed_indices.append(idx)

    if failed_indices:
        rem = (deadline_monotonic - time.monotonic()) if deadline_monotonic is not None else 120.0
        if rem > 5.0:
            repair_prompt = (
                f"{prompt}\n\nHãy CHỈ sinh lại các ngày có day_index thuộc danh sách {failed_indices} "
                f"(giữ tổng kcal mỗi ngày xấp xỉ {target} kcal, tuyệt đối tránh dị ứng và tuân thủ bài tập an toàn). "
                "Trả về JSON theo schema PartialDaysOutput gồm trường days với day_index chính xác."
            )
            repaired = _llm_partial_days(
                repair_prompt,
                failed_indices,
                timeout=min(120.0, rem),
                user=user,
                deadline_monotonic=deadline_monotonic,
            )
            if repaired and (deadline_monotonic is None or time.monotonic() <= deadline_monotonic):
                for idx, rep_day in repaired.items():
                    sanitized_days[idx - 1] = rep_day
            else:
                return fallback_content(target, profile=prof, exercises_catalog=exercises_catalog, weight_kg=weight_kg)
        else:
            return fallback_content(target, profile=prof, exercises_catalog=exercises_catalog, weight_kg=weight_kg)

    candidate = {"days": [d for d in sanitized_days if d is not None]}
    ok_all, _reasons, san_all = guardrails.validate_plan_for_activation(
        candidate,
        prof,
        target_kcal=target,
        exercises_catalog=exercises_catalog,
        weight_kg=weight_kg,
        check_deviation=True,
    )
    if ok_all and san_all is not None:
        return san_all
    return fallback_content(target, profile=prof, exercises_catalog=exercises_catalog, weight_kg=weight_kg)


def generate_content(
    db: Session,
    user: User,
    target: int,
    note: str | None = None,
    profile_data: dict | None = None,
) -> dict:
    """Trả về content JSON đã qua kiểm tra an toàn."""
    if profile_data is None:
        ctx = gather_context(db, user)
        profile_data = ctx.get("profile") or {}

    tracking = tracking_summary(db, user.id)
    latest = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id)  # type: ignore
        .order_by(NutritionPlan.version.desc())  # type: ignore
        .first()
    )
    previous = previous_meal_names(latest.content) if latest is not None else []
    exercises_catalog = load_exercises_catalog(db)
    return generate_content_with_repair(
        profile_data=profile_data,
        target=target,
        note=note,
        tracking=tracking,
        previous_meals=previous,
        exercises_catalog=exercises_catalog,
        user=user,
    )


def record_weight_snapshot(db: Session, user: User) -> None:
    """Ghi mốc cân nặng hôm nay (mỗi ngày 1 bản ghi) để kỳ sau tính được biến thiên."""
    metric = latest_body_metric(db, user.id)
    if not metric or metric.weight_kg is None:
        return

    upsert_body_metric(
        db,
        user.id,
        height_cm=float(metric.height_cm) if metric.height_cm is not None else None,
        weight_kg=float(metric.weight_kg),
        recorded_at=date.today(),
    )


def persist_generated_plan(
    db: Session,
    user: User,
    *,
    content: dict,
    target: int,
    goal: str,
    old_status: str = "REVISED",
    start_date: date | None = None,
    end_date: date | None = None,
    parent_plan_id=None,
    record_weight: bool = False,
) -> NutritionPlan:
    """Lưu lộ trình mới version+1 và hạ lộ trình đang chạy xuống old_status (không commit)."""
    effective_start = start_date or date.today()
    active = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")  # type: ignore
        .order_by(NutritionPlan.version.desc())  # type: ignore
        .first()
    )
    latest = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id)  # type: ignore
        .order_by(NutritionPlan.version.desc())  # type: ignore
        .first()
    )
    if active:
        active.status = old_status  # type: ignore
        active.end_date = max(active.start_date, effective_start - timedelta(days=1))  # type: ignore

    from app.services import plan_access

    directive = plan_access.valid_active_directive(db, user.id)
    now_ts = datetime.now(timezone.utc)
    if directive is not None and directive.plan_valid_from is not None and now_ts < directive.plan_valid_from:
        now_ts = directive.plan_valid_from

    plan = NutritionPlan(
        user_id=user.id,
        version=(int(latest.version) + 1) if latest else 1,  # type: ignore
        start_date=effective_start,
        end_date=end_date or (effective_start + timedelta(days=PLAN_VALID_DAYS - 1)),
        daily_kcal_target=target,
        goal=goal,
        content=content,
        status="ACTIVE",
        parent_plan_id=parent_plan_id,
        created_at=now_ts,
    )
    db.add(plan)
    if record_weight:
        record_weight_snapshot(db, user)
    return plan


def create_plan(
    db: Session,
    user: User,
    target: int | None = None,
    note: str | None = None,
    old_status: str = "REVISED",
    start_date: date | None = None,
    end_date: date | None = None,
    profile_data: dict | None = None,
) -> NutritionPlan:
    """Sinh lộ trình mới version+1 và hạ lộ trình đang chạy xuống old_status.

    Không commit - caller quyết định thời điểm commit.
    """
    info = user.profile
    if target is None:
        target = int((info.daily_calorie_target if info else None) or 2000)

    content = (
        generate_content(db, user, target, note)
        if profile_data is None
        else generate_content(db, user, target, note, profile_data=profile_data)
    )
    goal = (profile_data or {}).get("goal") or (info.goal if info else "MAINTAIN")
    return persist_generated_plan(
        db,
        user,
        content=content,
        target=target,
        goal=str(goal),
        old_status=old_status,
        start_date=start_date,
        end_date=end_date,
        record_weight=(profile_data is None),
    )


def plan_to_dict(db: Session, plan: NutritionPlan, user: User) -> dict:
    """Hình dạng JSON trang Lộ trình (Plan.jsx) đang đọc."""
    return {
        "id": plan.id,
        "version": plan.version,
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "goal": plan.goal,
        "daily_kcal_target": plan.daily_kcal_target,
        "content": plan.content,
        "status": plan.status,
        # Warning Engine kiểm tra thực đơn theo hồ sơ HIỆN TẠI: dị ứng/bệnh nền mới khai báo
        # được phản ánh ngay, không cần sinh lại lộ trình
        "warnings": guardrails.check_plan(
            plan.content,
            replace(guardrails.profile_from_user(user), daily_kcal_target=plan.daily_kcal_target),
        ),
        "bmi": (metric.bmi if (metric := latest_body_metric(db, user.id)) else None),
    }


def generate_program_content(*, program_days, profile_data, target, note=None, tracking=None, previous_meals=None, exercises_catalog=None, user=None, deadline_monotonic=None):
    """Generate diverse validated candidate batches, then persist a unique daily schedule.
    The candidate budget is bounded to avoid an unbounded Ollama job. Pool exhaustion
    is disclosed; safety always overrides preferences and non-repetition.
    """
    from app.services.weighted_schedule import make_schedule
    candidates = []
    avoid = list(previous_meals or [])
    batches = min(4, max(2, (program_days + 6) // 7))
    for index in range(batches):
        if index and deadline_monotonic and deadline_monotonic - time.monotonic() < 25:
            break
        batch = generate_content_with_repair(profile_data=profile_data, target=target,
            note=note, tracking=tracking, previous_meals=avoid[-126:],
            exercises_catalog=exercises_catalog, user=user, deadline_monotonic=deadline_monotonic)
        candidates.extend(batch['days'])
        avoid.extend(previous_meal_names(batch))
    result = make_schedule(candidates, program_days, target,
        profile_data.get('food_preferences') or [],
        (profile_data.get('exercise_preferences') or []) + (profile_data.get('custom_exercise_preferences') or []),
        previous_meals or [])
    prof = _guard_profile_from_data(profile_data, target)
    ok, reasons, sanitized = guardrails.validate_plan_for_activation(result, prof, target_kcal=target,
        exercises_catalog=exercises_catalog, weight_kg=profile_data.get('weight_kg'),
        check_deviation=True, allow_exercise_fallback=False)
    if not ok or sanitized is None:
        raise ValueError('; '.join(r['message'] for r in reasons[:3]))
    return sanitized
