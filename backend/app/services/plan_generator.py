"""Sinh lộ trình dinh dưỡng bằng LLM (gemma3 qua Ollama).

Tách khỏi router để luồng check-in 14 ngày dùng lại cùng một đường sinh thực đơn:
profile + bệnh nền + dị ứng + calo mục tiêu.
"""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import replace
from datetime import date, timedelta

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Exercise, NutritionPlan, PlanCheckin, PlanCheckinSeries, User
from app.services.body_metrics import latest_body_metric, upsert_body_metric
from app.services import ollama_client, guardrails, llm  # ollama_client: test monkeypatch qua module này
from app.services.calorie import CalorieSafetyError
from app.services.nutrition_context import gather_context, tracking_summary

logger = logging.getLogger(__name__)

PLAN_DAYS = 7
PLAN_VALID_DAYS = 14
MIN_TRACKED_DAYS = 3  # dưới mức này dữ liệu Nhật ký chỉ mang tính tham khảo
# temperature 0 khiến hồ sơ không đổi thì thực đơn lần sau y hệt lần trước. 0.5 đủ đổi món,
# cấu trúc JSON vẫn được giữ nhờ json_schema và vòng thử sửa một lần trong _llm_days.
PLAN_TEMPERATURE = 0.5
MAX_PREVIOUS_MEALS = 21  # tối đa 7 ngày x 3 bữa của lộ trình trước
MAX_DAY_RETRIES = 2


class PlanSafetyError(ValueError):
    """Lỗi chặn lưu/kích hoạt lộ trình khi thực đơn vẫn còn vi phạm mức BLOCK."""

    def __init__(self, reasons: list[dict], message: str | None = None) -> None:
        self.reasons = list(reasons or [])
        if message is not None:
            self.message = message
        elif self.reasons:
            details = "; ".join(str(r.get("message") or r.get("code") or "Vi phạm an toàn") for r in self.reasons)
            self.message = f"Thực đơn không đạt kiểm tra an toàn: {details}"
        else:
            self.message = "Thực đơn không đạt kiểm tra an toàn: không thể tạo lộ trình phù hợp với hồ sơ."
        super().__init__(self.message)


_safety_errors: dict[str, PlanSafetyError | CalorieSafetyError] = {}
_safety_lock = threading.Lock()


def record_safety_error(user_id, error: PlanSafetyError | CalorieSafetyError) -> None:
    """Lưu lỗi an toàn gần nhất theo user_id để tầng router trả đúng HTTP 422."""
    if user_id is None:
        return
    with _safety_lock:
        _safety_errors[str(user_id)] = error


def pop_last_safety_error(user_id) -> PlanSafetyError | CalorieSafetyError | None:
    """Đọc và xóa lỗi an toàn gần nhất của user_id."""
    if user_id is None:
        return None
    with _safety_lock:
        return _safety_errors.pop(str(user_id), None)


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
    if not hasattr(db, "query"):
        return []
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
        f"   ƯU TIÊN các môn người dùng thích: {preferences}. Phần lớn số ngày nên dùng các môn này, "
        f"vẫn đổi bài giữa các ngày. Nếu một môn không an toàn với bệnh nền ({conditions}) thì thay bằng "
        "bài nhẹ hơn cùng nhóm.\n"
    )


def build_prompt(profile_data: dict, target: int, note: str | None = None,
                 tracking: dict | None = None, previous_meals: list[str] | None = None,
                 exercises_catalog: list[dict] | None = None) -> str:
    """Prompt tiếng Việt, ép LLM trả về đúng một chuỗi JSON."""
    conditions = ", ".join(profile_data.get("conditions") or []) or "không có"
    allergens = ", ".join(profile_data.get("allergens") or []) or "không có"
    preferences = ", ".join(profile_data.get("exercise_preferences") or [])

    safe_ex_block = ""
    has_conditions = bool(profile_data.get("conditions"))
    if has_conditions and exercises_catalog:
        safe_names = [
            str(e["name"])
            for e in exercises_catalog
            if e.get("met") is not None and 0 < float(e["met"]) < 6.0
        ]
        if safe_names:
            safe_ex_block = (
                "\n   BẮT BUỘC (người có bệnh nền): Chỉ chọn bài tập nhẹ/vừa (MET < 6) như: "
                + ", ".join(safe_names) + ". Tuyệt đối tránh HIIT, chạy nước rút, nâng tạ nặng.\n"
            )

    ex_examples = "đi bộ, yoga, đạp xe chậm, bơi nhẹ" if has_conditions else "đi bộ, chạy bộ, gym, yoga, bơi lội"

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
{_tracking_block(tracking, target)}{_previous_block(previous_meals)}{extra}
YÊU CẦU BẮT BUỘC:
1. AN TOÀN SỨC KHỎE: TUYỆT ĐỐI không dùng nguyên liệu người dùng dị ứng ({allergens}).
   Món ăn phải phù hợp với bệnh nền ({conditions}) - ví dụ tiểu đường thì hạn chế đường và
   tinh bột hấp thu nhanh, tăng huyết áp thì giảm muối, gout thì tránh nội tạng và hải sản.
2. ĐA DẠNG MÓN ĂN: Các món Sáng/Trưa/Tối phải cực kỳ phong phú, ưu tiên món ăn Việt Nam thực tế, đổi mới liên tục qua {PLAN_DAYS} ngày (không lặp đi lặp lại).
   Ưu tiên ẩm thực gia đình Việt Nam dân dã, quen thuộc, dễ chế biến (ví dụ: cơm, canh, cá kho, thịt luộc/kho,
   trứng chiên, đậu hũ, rau muống/cải luộc...). Nguyên liệu dễ mua ở chợ hoặc siêu thị Việt Nam, phù hợp với
   sinh viên và người bận rộn. Tránh món cầu kỳ, đắt đỏ hoặc nguyên liệu nhập khẩu khó tìm.
3. ĐA DẠNG BÀI TẬP: Đề xuất bài tập thể dục thay đổi mỗi ngày (ví dụ: {ex_examples}...).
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


def _llm_days(prompt: str, timeout: float | None = None, user=None) -> list | None:
    """Ép JSON Schema, kiểm tra đủ 7 ngày và thử sửa một lần nếu model trả sai."""
    messages = [{"role": "user", "content": prompt}]
    schema = PlanOutput.model_json_schema()
    last_error: Exception | None = None

    for attempt in range(2):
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
    timeout: float | None = None,
    user=None,
) -> dict[int, dict] | None:
    """Sinh lại chỉ những ngày có day_index thuộc day_indices; kiểm tra khớp chính xác tập chỉ số."""
    if not day_indices:
        return {}
    schema = PartialDaysOutput.model_json_schema()
    try:
        reply = llm.chat(
            [{"role": "user", "content": prompt}],
            user=user,
            purpose="plan_repair",
            ollama_model=settings.OLLAMA_MODEL,
            timeout=timeout or min(120.0, float(settings.PLAN_LLM_TIMEOUT_SECONDS)),
            json_schema=schema,
            max_tokens=1536,
            temperature=PLAN_TEMPERATURE,
            ollama_options={"num_ctx": 4096},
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
        logger.warning("AI trả sai tập day_index khi sinh lại: got=%s expected=%s", set(out.keys()), set(day_indices))
        return None
    return out


_FALLBACK_BREAKFASTS = (
    "Phở bò [150g bánh phở, 80g thịt bò nạc, hành lá]",
    "Cháo thịt heo nạc băm [200g cháo gạo, 70g thịt heo nạc, 5g hành lá]",
    "Cháo ức gà bí xanh [200g cháo gạo, 70g ức gà nạc, 60g bí xanh]",
    "Miến dong nấu thịt heo nạc [60g miến dong, 70g thịt heo nạc, 80g cải xanh]",
    "Bún mọc thịt heo [150g bún tươi, 70g giò sống thịt heo nạc, 250ml nước dùng]",
    "Cháo cá lóc rau ngót [200g cháo gạo, 80g cá lóc nạc, 50g rau ngót]",
    "Trứng gà hấp [2 quả trứng gà] + Cơm trắng [120g]",
    "Cháo đậu xanh bí đỏ [200g cháo gạo, 40g đậu xanh, 80g bí đỏ]",
    "Yến mạch nấu táo [60g yến mạch, 250ml nước, 80g táo]",
)
_FALLBACK_LUNCHES = (
    "Cơm trắng [150g] + Thịt heo nạc luộc [100g] + Rau muống luộc [150g]",
    "Cơm gạo lứt [150g] + Đậu hũ non hấp nấm [150g đậu hũ, 60g nấm rơm] + Cải thìa luộc [150g]",
    "Cơm trắng [150g] + Thịt heo nạc hấp gừng [100g thịt heo nạc] + Bí đao luộc [150g]",
    "Cơm trắng [150g] + Ức gà áp chảo ít dầu [120g ức gà] + Bông cải xanh luộc [150g]",
    "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g cá, gừng] + Rau cải luộc [150g]",
    "Cơm trắng [150g] + Thịt bò áp chảo [90g thịt bò] + Đậu que luộc [150g]",
    "Bún thịt heo nạc luộc [150g bún tươi, 100g thịt heo nạc, 100g rau sống]",
)
_FALLBACK_DINNERS = (
    "Cơm trắng [120g] + Canh bí xanh nấu thịt heo băm [200ml canh, 60g thịt heo nạc, 150g bí xanh]",
    "Bún gạo lứt [150g] + Đậu hũ hấp sả [150g đậu hũ] + Rau lang luộc [150g]",
    "Cơm trắng [120g] + Canh rau ngót thịt heo nạc [200ml canh, 60g thịt heo, 100g rau ngót]",
    "Miến dong nấu ức gà [60g miến dong, 80g ức gà xé, 250ml nước dùng]",
    "Cơm trắng [120g] + Đậu hũ nhồi thịt heo hấp [120g đậu hũ, 50g thịt heo nạc] + Canh mồng tơi [200ml]",
    "Cơm trắng [120g] + Trứng gà hấp [2 quả trứng gà] + Canh cải xanh [200ml]",
    "Cơm gạo lứt [120g] + Tôm rim thịt heo [50g tôm, 50g thịt heo] + Bầu luộc [150g]",
)


def _pick_safe_meals(
    candidates: tuple[str, ...],
    profile: guardrails.GuardProfile,
) -> list[str]:
    """Lọc các món mẫu không vi phạm mức BLOCK (dị ứng / bệnh nền)."""
    safe: list[str] = []
    for name in candidates:
        blocks = guardrails.blocking_violations(guardrails.check_plan_meal(name, profile))
        if not blocks:
            safe.append(name)
    if not safe:
        raise PlanSafetyError([
            {
                "level": "DANGER",
                "severity": "BLOCK",
                "code": "NO_SAFE_FALLBACK_MEAL",
                "message": "Không tìm được món mẫu phù hợp để tránh toàn bộ dị ứng/bệnh nền trong hồ sơ.",
            }
        ])
    return safe


def _pick_safe_exercise(
    profile: guardrails.GuardProfile,
    exercises_catalog: list[dict] | None = None,
) -> dict:
    default_ex = {"name": "Đi bộ", "duration_min": 30, "calories_kcal": 120}
    if not guardrails.check_exercise(default_ex, profile, exercises_catalog=exercises_catalog):
        return default_ex
    for item in exercises_catalog or []:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        candidate = {"name": name, "duration_min": 30, "calories_kcal": 120}
        if not guardrails.check_exercise(candidate, profile, exercises_catalog=exercises_catalog):
            met = item.get("met") if item.get("met") is not None else item.get("met_value")
            if met is not None:
                try:
                    candidate["calories_kcal"] = max(1, round(float(met) * 3.5 * 60.0 / 200.0 * 30))
                except (TypeError, ValueError):
                    pass
            return candidate
    return default_ex


def fallback_content(
    target: int,
    *,
    profile: guardrails.GuardProfile | None = None,
    exercises_catalog: list[dict] | None = None,
) -> dict:
    """Thực đơn mẫu an toàn khi Ollama lỗi/timeout; bắt buộc lọc món và chạy qua check_plan()."""
    prof = replace(profile, daily_kcal_target=int(target)) if profile else guardrails.GuardProfile(daily_kcal_target=int(target))
    minimum = guardrails.min_kcal_for(prof.gender)
    effective_target = int(target)
    if effective_target < minimum:
        raise CalorieSafetyError(effective_target, minimum, prof.gender)

    morning_choices = _pick_safe_meals(_FALLBACK_BREAKFASTS, prof)
    lunch_choices = _pick_safe_meals(_FALLBACK_LUNCHES, prof)
    dinner_choices = _pick_safe_meals(_FALLBACK_DINNERS, prof)
    safe_exercise = _pick_safe_exercise(prof, exercises_catalog=exercises_catalog)

    k1 = max(1, round(effective_target * 0.3))
    k2 = max(1, round(effective_target * 0.4))
    k3 = max(1, effective_target - k1 - k2)

    content = {
        "days": [
            {
                "meals": [
                    {"type": "Sáng", "name": morning_choices[i % len(morning_choices)], "kcal": k1},
                    {"type": "Trưa", "name": lunch_choices[i % len(lunch_choices)], "kcal": k2},
                    {"type": "Tối", "name": dinner_choices[i % len(dinner_choices)], "kcal": k3},
                ],
                "exercise": dict(safe_exercise),
            }
            for i in range(PLAN_DAYS)
        ]
    }
    warnings = guardrails.check_plan(
        content,
        prof,
        exercises_catalog=exercises_catalog,
        check_target_deviation=True,
    )
    blocks = guardrails.blocking_violations(warnings)
    if blocks:
        raise PlanSafetyError(blocks)
    return content


def _guard_profile_from_data(profile_data: dict, target: int) -> guardrails.GuardProfile:
    return guardrails.GuardProfile(
        gender=profile_data.get("gender"),
        allergens=tuple(dict.fromkeys(str(a).strip() for a in (profile_data.get("allergens") or []) if str(a).strip())),
        conditions=tuple(dict.fromkeys(str(c).strip() for c in (profile_data.get("conditions") or []) if str(c).strip())),
        daily_kcal_target=target,
    )


def _merge_guard_profiles(profile_data: dict, user: User | None, target: int) -> guardrails.GuardProfile:
    data_prof = _guard_profile_from_data(profile_data, target)
    if user is None or getattr(user, "profile", None) is None:
        return data_prof
    user_prof = guardrails.profile_from_user(user)
    return guardrails.GuardProfile(
        gender=user_prof.gender or data_prof.gender,
        allergens=tuple(dict.fromkeys((*data_prof.allergens, *user_prof.allergens))),
        conditions=tuple(dict.fromkeys((*data_prof.conditions, *user_prof.conditions))),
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
    fallback_profile: guardrails.GuardProfile | None = None,
) -> dict:
    """Sinh nội dung thực đơn 7 ngày, retry tối đa MAX_DAY_RETRIES lần cho đúng các ngày lỗi BLOCK rồi fallback."""
    prof = replace(fallback_profile, daily_kcal_target=int(target)) if fallback_profile else _merge_guard_profiles(profile_data, user, int(target))
    minimum = guardrails.min_kcal_for(prof.gender)
    if int(target) < minimum:
        raise CalorieSafetyError(int(target), minimum, prof.gender)

    prompt = build_prompt(
        profile_data,
        int(target),
        note,
        tracking=tracking,
        previous_meals=previous_meals,
        exercises_catalog=exercises_catalog,
    )

    days = _llm_days(prompt, user=user)
    if days is not None:
        warnings = guardrails.check_plan(
            {"days": days},
            prof,
            exercises_catalog=exercises_catalog,
            check_target_deviation=True,
        )
        blocks = guardrails.blocking_violations(warnings)
        if not blocks:
            return {"days": days}

        failed_indices = guardrails.blocked_day_indices(warnings)
        for retry_no in range(MAX_DAY_RETRIES):
            if not failed_indices:
                break
            reason_summary = "; ".join(f"{w['code']}: {w['message']}" for w in blocks)
            repair_prompt = (
                f"{prompt}\n\n"
                f"LỖI AN TOÀN CẦN SỬA (lần thử lại {retry_no + 1}/{MAX_DAY_RETRIES}): {reason_summary}\n"
                f"Hãy CHỈ sinh lại các ngày có day_index thuộc danh sách {failed_indices} "
                f"(giữ tổng kcal mỗi ngày xấp xỉ {target} kcal và >= {minimum} kcal, "
                "tuyệt đối tránh dị ứng/bệnh nền và chọn bài tập an toàn). "
                "Trả về JSON theo schema PartialDaysOutput gồm trường days với day_index chính xác."
            )
            repaired = _llm_partial_days(repair_prompt, failed_indices, user=user)
            if not repaired:
                break
            for idx, rep_day in repaired.items():
                days[idx - 1] = rep_day

            warnings = guardrails.check_plan(
                {"days": days},
                prof,
                exercises_catalog=exercises_catalog,
                check_target_deviation=True,
            )
            blocks = guardrails.blocking_violations(warnings)
            if not blocks:
                return {"days": days}
            failed_indices = guardrails.blocked_day_indices(warnings)

    fb = fallback_content(int(target), profile=prof, exercises_catalog=exercises_catalog)
    fb_warnings = guardrails.check_plan(
        fb,
        prof,
        exercises_catalog=exercises_catalog,
        check_target_deviation=True,
    )
    fb_blocks = guardrails.blocking_violations(fb_warnings)
    if fb_blocks:
        raise PlanSafetyError(fb_blocks)
    return fb


def generate_content(
    db: Session,
    user: User,
    target: int,
    note: str | None = None,
    profile_data: dict | None = None,
) -> dict:
    """Trả về content JSON đã qua cổng kiểm duyệt an toàn check_plan()."""
    if profile_data is None:
        ctx = gather_context(db, user)
        profile_data = ctx.get("profile") or {}

    # Router truyền sẵn profile_data nên Nhật ký luôn được đọc riêng ở đây.
    tracking = tracking_summary(db, user.id)
    # Lúc này lộ trình mới chưa được tạo, nên bản mới nhất chính là lộ trình trước.
    latest = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id)  # type: ignore
        .order_by(NutritionPlan.version.desc())  # type: ignore
        .first()
    )
    previous = previous_meal_names(latest.content) if latest is not None else []
    exercises_catalog = load_exercises_catalog(db)
    prof = _merge_guard_profiles(profile_data, user, int(target))
    return generate_content_with_repair(
        profile_data=profile_data,
        target=int(target),
        note=note,
        tracking=tracking,
        previous_meals=previous,
        exercises_catalog=exercises_catalog,
        user=user,
        fallback_profile=prof,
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


def deactivate_unsafe_active_plans(
    db: Session,
    user: User,
    *,
    exercises_catalog: list[dict] | None = None,
) -> list[NutritionPlan]:
    """Kiểm tra lộ trình ACTIVE theo hồ sơ hiện tại; nếu mất an toàn thì ngừng gợi ý (CANCELLED)."""
    if not hasattr(db, "query"):
        return []
    active_plans = (
        db.query(NutritionPlan)
        .filter(
            NutritionPlan.user_id == user.id,  # type: ignore
            NutritionPlan.status == "ACTIVE",  # type: ignore
        )
        .all()
    )
    if not active_plans:
        return []

    base_prof = guardrails.profile_from_user(user)
    catalog = exercises_catalog if exercises_catalog is not None else load_exercises_catalog(db)
    deactivated: list[NutritionPlan] = []
    for plan in active_plans:
        if not isinstance(plan.content, dict) or not plan.content.get("days"):
            continue
        warnings = guardrails.check_plan(
            plan.content,
            replace(base_prof, daily_kcal_target=plan.daily_kcal_target),
            exercises_catalog=catalog,
            check_target_deviation=False,
        )
        if guardrails.blocking_violations(warnings):
            plan.status = "CANCELLED"  # type: ignore
            deactivated.append(plan)

    if deactivated:
        plan_ids = [p.id for p in deactivated]
        open_checkins = (
            db.query(PlanCheckin)
            .filter(
                PlanCheckin.user_id == user.id,  # type: ignore
                PlanCheckin.plan_id.in_(plan_ids),  # type: ignore
                PlanCheckin.status == "OPEN",  # type: ignore
            )
            .all()
        )
        for chk in open_checkins:
            chk.status = "CANCELLED"  # type: ignore

        active_series = (
            db.query(PlanCheckinSeries)
            .filter(
                PlanCheckinSeries.user_id == user.id,  # type: ignore
                PlanCheckinSeries.status == "ACTIVE",  # type: ignore
            )
            .all()
        )
        for series in active_series:
            series.status = "CLOSED"  # type: ignore
            series.closed_at = date.today()  # type: ignore
            series.completion_reason = "UNSAFE_PROFILE_CHANGE"  # type: ignore

    return deactivated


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
    Nếu không đạt kiểm duyệt an toàn: tuyệt đối không hạ lộ trình cũ và không lưu bản ghi mới.
    """
    info = user.profile
    if target is None:
        if info is not None and info.daily_calorie_target is not None:
            target = int(info.daily_calorie_target)
        else:
            target = 2000

    gender = (profile_data or {}).get("gender") or (info.gender if info else None)
    minimum = guardrails.min_kcal_for(gender)
    if int(target) < minimum:
        err = CalorieSafetyError(int(target), minimum, gender)
        record_safety_error(user.id, err)
        raise err

    try:
        content = (
            generate_content(db, user, int(target), note)
            if profile_data is None
            else generate_content(db, user, int(target), note, profile_data=profile_data)
        )
    except (PlanSafetyError, CalorieSafetyError) as exc:
        record_safety_error(user.id, exc)
        raise

    if isinstance(content, dict) and content.get("days"):
        prof = _merge_guard_profiles(profile_data or {}, user, int(target))
        catalog = load_exercises_catalog(db)
        warnings = guardrails.check_plan(
            content,
            prof,
            exercises_catalog=catalog,
            check_target_deviation=True,
        )
        blocks = guardrails.blocking_violations(warnings)
        if blocks:
            err2 = PlanSafetyError(blocks)
            record_safety_error(user.id, err2)
            raise err2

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

    plan = NutritionPlan(
        user_id=user.id,
        version=(int(latest.version) + 1) if latest else 1,  # type: ignore
        start_date=effective_start,
        end_date=end_date or (effective_start + timedelta(days=PLAN_VALID_DAYS - 1)),
        daily_kcal_target=int(target),
        goal=(profile_data or {}).get("goal") or (info.goal if info else "MAINTAIN"),
        content=content,
        status="ACTIVE",
    )
    db.add(plan)
    if profile_data is None:
        record_weight_snapshot(db, user)
    return plan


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
            exercises_catalog=load_exercises_catalog(db),
            check_target_deviation=False,
        ),
        "bmi": (metric.bmi if (metric := latest_body_metric(db, user.id)) else None),
    }
