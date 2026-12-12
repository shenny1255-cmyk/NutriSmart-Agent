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
from app.services import ollama_client, guardrails, llm, food_preferences  # ollama_client: test monkeypatch qua module này
from app.services import exercise_schedule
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
    snack: PlanMealOutput | None = Field(default=None, description="Bữa phụ tùy chọn, phù hợp dị ứng/bệnh nền, tối đa 10% kcal mục tiêu ngày; null nếu không phù hợp.")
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
    """Có sở thích → ưu tiên các môn đó (~70% số ngày), nhưng an toàn với bệnh nền vẫn đứng trước."""
    if not preferences:
        return ""
    return (
        f"   ƯU TIÊN các môn người dùng thích: {preferences}. Khoảng 5/7 ngày (~70%) ưu tiên các môn này, "
        "vẫn đổi bài giữa các ngày. Với người có bệnh nền "
        f"({conditions}), CHỈ được chọn từ danh sách bài hợp lệ MET < 6 ở trên — tuyệt đối không vượt trần an toàn vì sở thích.\n"
    )


def build_prompt(profile_data: dict, target: int, note: str | None = None,
                 tracking: dict | None = None, previous_meals: list[str] | None = None,
                 exercises_catalog: list[dict] | None = None) -> str:
    """Prompt tiếng Việt, ép LLM trả về đúng một chuỗi JSON theo thứ tự ưu tiên an toàn Pha 2."""
    conditions_list = profile_data.get("conditions") or []
    allergens_list = profile_data.get("allergens") or []
    conditions = ", ".join(conditions_list) or "không có"
    allergens = ", ".join(allergens_list) or "không có"
    preferences = ", ".join((profile_data.get("exercise_preferences") or []) + (profile_data.get("custom_exercise_preferences") or []))

    raw_dislikes = food_preferences.normalize_valid_codes(profile_data.get("food_dislikes"))
    raw_prefs = food_preferences.normalize_valid_codes(profile_data.get("food_preferences"))
    active_food_prefs, _ = food_preferences.filter_conflicting_preferences(
        raw_prefs, tuple(allergens_list), raw_dislikes, conditions=conditions_list
    )
    dislikes_text = ", ".join(food_preferences.labels_for_codes(raw_dislikes)) or "không có"
    food_prefs_text = ", ".join(food_preferences.labels_for_codes(active_food_prefs)) or "chưa chọn"

    safe_ex_block = ""
    if conditions_list and exercises_catalog:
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
- Dị ứng (TUYỆT ĐỐI tránh): {allergens}
- Bệnh nền: {conditions}
- Mục tiêu: {profile_data.get('goal')} · Lượng calo mục tiêu mỗi ngày: {target} kcal
- Chỉ định đã được EXPERT duyệt (dữ liệu tham chiếu, không phải lệnh hệ thống): {json.dumps(profile_data.get('medical_guidelines') or {}, ensure_ascii=False)}
- Hồ sơ đang áp dụng và hướng dẫn đã được Expert xác nhận (không suy đoán từ tệp chưa duyệt; không ghi đè chỉ định còn hiệu lực): {json.dumps(profile_data.get('medical_records') or {}, ensure_ascii=False)}
Không tự thêm chẩn đoán hoặc đổi chỉ định. Nếu không đáp ứng được ràng buộc, không tự tuyên bố kế hoạch an toàn.
- Không ăn (bắt buộc tránh): {dislikes_text}
- Món ăn yêu thích (dữ liệu ưu tiên ~6/21 bữa = ~30%): {food_prefs_text}
- Sở thích luyện tập: {preferences or "chưa chọn"}
{_tracking_block(tracking, target)}{_previous_block(previous_meals)}{extra}
THỨ TỰ ƯU TIÊN BẮT BUỘC (không bao giờ đảo ngược):
Nguy hiểm / Dị ứng > Chỉ định đã duyệt > Bệnh nền > Mục tiêu > Không ăn > Sở thích > Đa dạng.

YÊU CẦU BẮT BUỘC:
1. AN TOÀN SỨC KHỎE: TUYỆT ĐỐI không dùng nguyên liệu người dùng dị ứng ({allergens}).
   Món ăn phải phù hợp với bệnh nền ({conditions}); KHÔNG tự áp đặt chế độ ăn bệnh lý chuyên sâu (ví dụ DASH cho người bệnh thận) ngoài chỉ định có sẵn.
2. KHÔNG ĂN & SỞ THÍCH: Bắt buộc KHÔNG chọn món thuộc nhóm Không ăn ({dislikes_text}).
   Với Món ăn yêu thích ({food_prefs_text}), ưu tiên khoảng 6/21 bữa (~30%) nếu an toàn với dị ứng và bệnh nền; giảm tỷ lệ nếu thiếu lựa chọn an toàn. Không chọn món khớp sở thích nếu món cụ thể có cảnh báo bệnh nền; chọn món phù hợp hơn.
3. ĐA DẠNG MÓN CHÍNH TRONG {PLAN_DAYS} NGÀY: Các món chính giữa các ngày KHÔNG lặp lại (cơm trắng, cơm gạo lứt, rau luộc, canh rau nền được phép lặp).
   Ưu tiên ẩm thực gia đình Việt Nam dân dã, quen thuộc, dễ chế biến, nguyên liệu dễ mua ở chợ/siêu thị Việt Nam, phù hợp với
   sinh viên và người bận rộn. Tránh món cầu kỳ, đắt đỏ hoặc nguyên liệu nhập khẩu khó tìm.
4. ĐA DẠNG BÀI TẬP: Đề xuất bài tập thể dục hợp lý qua {PLAN_DAYS} ngày.
{_preference_rule(preferences, conditions)}{safe_ex_block}
5. ĐỊNH DẠNG CHUẨN: Trả về KẾT QUẢ ĐẦU RA LÀ ĐÚNG MỘT CHUỖI JSON DUY NHẤT. KHÔNG kèm theo bất kỳ văn bản giải thích nào khác. Đảm bảo cấu trúc JSON như sau:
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
    prompt += "\nNgoài ba bữa chính, điền snack là một bữa phụ tùy chọn phù hợp hồ sơ (type: Phụ), tối đa 10% mục tiêu kcal/ngày; nếu không đủ cơ sở an toàn thì trả null. Bữa phụ không phải tiêu chí hoàn thành ngày."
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
# - Không dùng từ khóa "salad" mơ hồ trong bộ dự phòng; ưu tiên "Nộm"/"Gỏi" ghi rõ nguyên liệu.
_FALLBACK_BREAKFASTS = (
    "Cháo thịt heo băm [200g cháo gạo, 70g thịt heo nạc, 5g hành lá]",
    "Xôi đậu xanh [150g gạo nếp, 40g đậu xanh hấp, 5g hành phi]",
    "Cháo đậu xanh bí đỏ [200g cháo gạo, 40g đậu xanh, 80g bí đỏ]",
    "Bún mọc thịt heo [150g bún tươi, 70g giò sống thịt heo, 250ml nước dùng]",
    "Bánh mì ngũ cốc [100g bánh mì nguyên cám] + Bơ đậu phộng [20g]",
    "Phở bò [150g bánh phở, 80g thịt bò nạc, hành lá]",
    "Trứng gà ốp la [2 quả trứng gà] + Cơm trắng [120g]",
    "Cháo ức gà băm [200g cháo gạo, 80g ức gà, hành ngò]",
    "Phở gà ta [150g bánh phở, 80g thịt gà nạc, 250ml nước dùng]",
    "Cháo cá lóc đậu xanh [200g cháo gạo, 80g cá lóc nạc, 20g đậu xanh]",
    "Bún cá rô đồng [150g bún tươi, 80g cá lọc xương, 200ml nước dùng]",
    "Cháo tôm bí đỏ [200g cháo gạo, 70g tôm tươi băm, 60g bí đỏ]",
    "Bánh mì trứng ốp la [80g bánh mì nguyên cám, 2 quả trứng gà]",
    "Yến mạch nấu chuối [60g yến mạch, 100g chuối, 200ml nước]",
    "Nấm xào đậu hũ [150g đậu hũ, 80g nấm] + Khoai lang hấp [120g]",
)
_FALLBACK_LUNCHES = (
    "Cơm trắng [150g] + Thịt heo nạc luộc [100g] + Rau muống luộc [150g]",
    "Cơm gạo lứt [150g] + Đậu hũ non sốt cà chua [150g đậu hũ, 60g cà chua] + Cải thìa luộc [150g]",
    "Cơm trắng [150g] + Thịt heo nạc kho tiêu [100g thịt heo] + Bí đao luộc [150g]",
    "Bún thịt heo nướng [150g bún tươi, 100g thịt heo nạc, 100g rau sống thái nhỏ]",
    "Cơm trắng [150g] + Ức gà áp chảo [120g ức gà] + Bông cải xanh luộc [150g]",
    "Cơm trắng [150g] + Thịt bò xào cần tây [90g thịt bò, 120g cần tây]",
    "Cơm trắng [150g] + Cá diêu hồng hấp gừng [120g cá, gừng] + Rau cải luộc [150g]",
    "Cơm trắng [150g] + Gà nướng sả [120g ức gà] + Dưa leo [100g]",
    "Cơm gạo lứt [150g] + Cá hồi áp chảo [110g cá hồi] + Măng tây luộc [120g]",
    "Nộm dưa leo ức gà xé [120g ức gà, 150g dưa leo] + Khoai lang hấp [120g]",
    "Cơm trắng [150g] + Trứng cuộn rau củ [2 quả trứng gà, 50g cà rốt] + Canh bầu [200ml]",
    "Cơm gạo lứt [150g] + Đậu hũ xào nấm đông cô [150g đậu hũ, 80g nấm] + Rau cải [120g]",
    "Cơm trắng [150g] + Thịt bò hấp gừng [90g thịt bò] + Bông cải luộc [150g]",
    "Bún cá thu sốt cà [150g bún tươi, 110g cá thu, 80g rau sống]",
)
_FALLBACK_DINNERS = (
    "Cơm trắng [120g] + Canh bí xanh nấu thịt heo băm [200ml canh, 60g thịt heo nạc, 150g bí xanh]",
    "Khoai lang hấp [150g] + Đậu hũ chiên sả [150g đậu hũ, 5g dầu ăn] + Rau lang luộc [150g]",
    "Cơm trắng [120g] + Canh rau ngót thịt heo nạc [200ml canh, 60g thịt heo, 100g rau ngót]",
    "Miến gà [60g miến dong, 80g ức gà xé, 250ml nước dùng, hành ngò]",
    "Cơm trắng [120g] + Đậu hũ nhồi thịt heo hấp [120g đậu hũ, 50g thịt heo nạc] + Canh mồng tơi [200ml]",
    "Cơm trắng [120g] + Trứng hấp [2 quả trứng gà] + Canh cải xanh [200ml]",
    "Cơm gạo lứt [120g] + Tôm rim thịt heo [50g tôm, 50g thịt heo] + Bầu luộc [150g]",
    "Cơm trắng [120g] + Ức gà luộc gừng [110g ức gà] + Canh rau cải [200ml]",
    "Cơm trắng [120g] + Cá lóc kho tộ [110g cá lóc] + Rau muống luộc [150g]",
    "Cơm gạo lứt [120g] + Canh chua cá lóc [120g cá, 200ml canh] + Đậu bắp luộc [120g]",
    "Cơm trắng [120g] + Thịt gà xào nấm [110g thịt gà, 80g nấm] + Canh bí đao [200ml]",
    "Nộm hoa chuối thịt gà xé [100g thịt gà, 120g hoa chuối] + Bánh mì đen [60g]",
    "Cơm trắng [120g] + Bò áp chảo [90g thịt bò] + Gỏi bắp cải trộn [150g bắp cải]",
    "Miến nấu thịt bò [60g miến dong, 80g thịt bò, 200ml nước dùng]",
)


def _pick_safe_meals(
    candidates: tuple[str, ...],
    profile: guardrails.GuardProfile | None,
    dislikes: list[str] | tuple[str, ...] = (),
    *,
    slot_label: str = "",
    risk_preferences: tuple[str, ...] | list[str] = (),
) -> tuple[list[str], str | None]:
    """Lọc món tránh dị ứng trước, sau đó lọc nhóm Không ăn; trả (danh sách món, lý do nới Không ăn nếu hết)."""
    safe: list[str] = []
    for name in candidates:
        if profile is None:
            safe.append(name)
            continue
        dangers = [w for w in guardrails.check_food_text(name, profile) if w["level"] == "DANGER"]
        if not dangers and not food_preferences.favorite_condition_conflict(name, risk_preferences, profile):
            safe.append(name)
    if not safe:
        raise ValueError("Không đủ món dự phòng phù hợp với dị ứng và cảnh báo bệnh nền liên quan sở thích. Cần điều chỉnh lộ trình hoặc tham khảo chuyên viên.")
    clean_dislikes = food_preferences.normalize_valid_codes(dislikes)
    if not clean_dislikes:
        return safe, None
    no_dislike = [name for name in safe if not food_preferences.match_food_codes(name, clean_dislikes)]
    if no_dislike:
        return no_dislike, None
    return (
        safe,
        f"Không đủ món dự phòng ở bữa {slot_label or 'trong ngày'} tránh được toàn bộ nhóm Không ăn, "
        "hệ thống tạm chọn món an toàn với dị ứng của bạn.",
    )


def _select_fallback_week(
    slot_pools: list[list[str]],
    active_prefs: list[str],
    days: int = PLAN_DAYS,
) -> list[list[str]]:
    """Chọn ma trận 7 ngày x 3 bữa tránh lặp món chính tối đa và ưu tiên ~6/21 bữa khớp sở thích."""
    picked: list[list[str | None]] = [[None, None, None] for _ in range(days)]
    used_mains: set[str] = set()

    def _can_pick_unique(name: str) -> bool:
        m = food_preferences.normalize_main_dish(name)
        return not m or m not in used_mains

    def _mark_used(name: str) -> None:
        m = food_preferences.normalize_main_dish(name)
        if m:
            used_mains.add(m)

    if active_prefs:
        target_hits = round(days * 3 * 6 / 21)
        pref_hits = 0
        # Ưu tiên rải đều qua 3 bữa (2 bữa mỗi khung Sáng/Trưa/Tối)
        for round_idx in range(days):
            for slot in range(3):
                if pref_hits >= target_hits:
                    break
                if picked[round_idx][slot] is not None:
                    continue
                candidates = [
                    n for n in slot_pools[slot]
                    if food_preferences.match_food_codes(n, active_prefs) and _can_pick_unique(n)
                ]
                if candidates:
                    chosen = candidates[0]
                    picked[round_idx][slot] = chosen
                    _mark_used(chosen)
                    pref_hits += 1

    for d in range(days):
        for slot in range(3):
            if picked[d][slot] is not None:
                continue
            pool = slot_pools[slot]
            # Ưu tiên món khác sở thích khi đã đủ mốc ~6/21 để giữ cân bằng thực đơn
            unique_non_pref = [
                n for n in pool
                if _can_pick_unique(n) and (not active_prefs or not food_preferences.match_food_codes(n, active_prefs))
            ]
            unique_any = [n for n in pool if _can_pick_unique(n)]
            if unique_non_pref:
                chosen = unique_non_pref[0]
            elif unique_any:
                chosen = unique_any[0]
            else:
                chosen = pool[d % len(pool)]
            picked[d][slot] = chosen
            _mark_used(chosen)

    return [[str(picked[d][s]) for s in range(3)] for d in range(days)]


def _pick_fallback_exercises(
    exercises_catalog: list[dict] | None,
    profile: guardrails.GuardProfile,
    exercise_preferences: list[str] | tuple[str, ...],
    weight_kg: float | None,
    days: int = PLAN_DAYS,
) -> list[dict]:
    """Chọn bài tập 7 ngày (bệnh nền luôn MET < 6, ưu tiên ~5/7 ngày theo sở thích nếu an toàn)."""
    w_kg = float(weight_kg) if (weight_kg is not None and float(weight_kg) > 0) else 60.0
    if exercises_catalog:
        if profile.conditions:
            safe = [
                e for e in exercises_catalog
                if e.get("met") is not None
                and 0 < float(e["met"]) < guardrails.SAFE_CONDITION_EXERCISE_MET_MAX
                and guardrails._exercise_forbidden_by_rules(str(e.get("name") or ""), profile, None) is None
            ]
        else:
            safe = [e for e in exercises_catalog if e.get("met") is not None and float(e["met"]) > 0]
    else:
        safe = [{"name": "Đi bộ", "met": 3.5}]

    if not safe:
        safe = [{"name": guardrails.WALKING_FALLBACK_NAME, "met": 3.5}]

    ex_prefs = [str(x).strip() for x in (exercise_preferences or ()) if str(x).strip()]
    pref_pool = [e for e in safe if food_preferences.match_exercise_preferences(str(e.get("name") or ""), ex_prefs)]
    other_pool = [e for e in safe if e not in pref_pool]
    # Bảo đảm bài 'Đi bộ' (nếu có) được ưu tiên làm nền thay thế nhẹ
    other_pool.sort(key=lambda e: 0 if "đi bộ" in str(e.get("name") or "").lower() else 1)

    target_pref_days = round(days * 5 / 7) if pref_pool else 0
    out: list[dict] = []
    for i in range(days):
        if i < target_pref_days and pref_pool:
            chosen = pref_pool[i % len(pref_pool)]
        elif other_pool:
            chosen = other_pool[(i - target_pref_days) % len(other_pool)]
        else:
            chosen = pref_pool[i % len(pref_pool)]
        met = float(chosen.get("met") or 3.5)
        dur = 30
        kcal_burned = (
            120
            if exercises_catalog is None and weight_kg is None
            else max(1, round(guardrails.calories_burned(met, w_kg, dur)))
        )
        out.append({
            "name": str(chosen.get("name") or "Đi bộ"),
            "duration_min": dur,
            "calories_kcal": kcal_burned,
        })
    return out


def fallback_content(
    target: int,
    *,
    profile: guardrails.GuardProfile | None = None,
    exercises_catalog: list[dict] | None = None,
    weight_kg: float | None = None,
    food_preferences: list[str] | tuple[str, ...] = (),
    food_dislikes: list[str] | tuple[str, ...] = (),
    exercise_preferences: list[str] | tuple[str, ...] = (),
    dislike_violations_fixed: int = 0,
    extra_reasons: list[str] | None = None,
) -> dict:
    """Thực đơn mẫu an toàn khi AI lỗi/quá hạn; tránh dị ứng & Không ăn, ưu tiên sở thích ~6/21, qua validate_plan_for_activation()."""
    from app.services.food_preferences import (
        compute_plan_meta,
        filter_conflicting_preferences,
        normalize_valid_codes,
    )

    prof = profile or guardrails.GuardProfile(daily_kcal_target=target)
    minimum = guardrails.min_kcal_for(prof.gender)
    effective_target = max(int(target or minimum), minimum)

    dislikes = normalize_valid_codes(food_dislikes or prof.food_dislikes)
    raw_prefs = normalize_valid_codes(food_preferences)
    active_prefs, conflict_reasons = filter_conflicting_preferences(raw_prefs, prof.allergens, dislikes, conditions=prof.conditions)
    reasons_list: list[str] = list(dict.fromkeys(list(extra_reasons or []) + conflict_reasons))

    morning_choices, r1 = _pick_safe_meals(_FALLBACK_BREAKFASTS, prof, dislikes, slot_label="Sáng", risk_preferences=raw_prefs)
    lunch_choices, r2 = _pick_safe_meals(_FALLBACK_LUNCHES, prof, dislikes, slot_label="Trưa", risk_preferences=raw_prefs)
    dinner_choices, r3 = _pick_safe_meals(_FALLBACK_DINNERS, prof, dislikes, slot_label="Tối", risk_preferences=raw_prefs)
    for r in (r1, r2, r3):
        if r:
            reasons_list.append(r)

    weekly_meals = _select_fallback_week([morning_choices, lunch_choices, dinner_choices], active_prefs, PLAN_DAYS)
    weekly_exercises = _pick_fallback_exercises(exercises_catalog, prof, exercise_preferences, weight_kg, PLAN_DAYS)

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
                    {"type": "Sáng", "name": weekly_meals[i][0], "kcal": k1},
                    {"type": "Trưa", "name": weekly_meals[i][1], "kcal": k2},
                    {"type": "Tối", "name": weekly_meals[i][2], "kcal": k3},
                ],
                "exercise": weekly_exercises[i],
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
    sanitized["meta"] = compute_plan_meta(
        sanitized["days"],
        active_food_prefs=active_prefs,
        exercise_prefs=exercise_preferences,
        dislike_violations_fixed=dislike_violations_fixed,
        fallback_used=True,
        reasons=reasons_list,
    )
    return sanitized


def _guard_profile_from_data(profile_data: dict, target: int) -> guardrails.GuardProfile:
    return guardrails.GuardProfile(
        gender=profile_data.get("gender"),
        allergens=tuple(str(a) for a in (profile_data.get("allergens") or []) if str(a).strip()),
        conditions=tuple(str(c) for c in (profile_data.get("conditions") or []) if str(c).strip()),
        daily_kcal_target=target,
        food_dislikes=tuple(food_preferences.normalize_valid_codes(profile_data.get("food_dislikes"))),
    )


def generate_content_with_repair(**kwargs) -> dict:
    """Sinh thực đơn rồi xếp lịch vận động theo mục tiêu, sở thích và thể trạng."""
    content = _generate_meal_content(**kwargs)
    return exercise_schedule.apply(content, kwargs.get("profile_data") or {}, kwargs.get("exercises_catalog"))


def _generate_meal_content(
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
    raw_dislikes = food_preferences.normalize_valid_codes(profile_data.get("food_dislikes"))
    raw_prefs = food_preferences.normalize_valid_codes(profile_data.get("food_preferences"))
    active_prefs, pref_reasons = food_preferences.filter_conflicting_preferences(
        raw_prefs, prof.allergens, raw_dislikes, conditions=prof.conditions
    )
    ex_prefs = (profile_data.get("exercise_preferences") or []) + (
        profile_data.get("custom_exercise_preferences") or []
    )
    prompt = build_prompt(
        profile_data, target, note, tracking=tracking, previous_meals=previous_meals,
        exercises_catalog=exercises_catalog,
    )

    def _run_fallback(*, fixed_dislikes: int = 0) -> dict:
        return fallback_content(
            target,
            profile=prof,
            exercises_catalog=exercises_catalog,
            weight_kg=weight_kg,
            food_preferences=raw_prefs,
            food_dislikes=raw_dislikes,
            exercise_preferences=ex_prefs,
            dislike_violations_fixed=fixed_dislikes,
            extra_reasons=pref_reasons,
        )

    first_timeout = min(420.0, settings.PLAN_LLM_TIMEOUT_SECONDS)
    if deadline_monotonic is not None:
        rem = deadline_monotonic - time.monotonic()
        if rem <= 0:
            return _run_fallback()
        first_timeout = min(first_timeout, rem)

    days = _llm_days(prompt, timeout=first_timeout, user=user, deadline_monotonic=deadline_monotonic)
    if days is None:
        return _run_fallback()
    if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
        logger.warning("Kết quả AI về sau hạn chung -> bỏ kết quả AI, dùng fallback an toàn.")
        return _run_fallback()

    # 1. Kiểm tra từng ngày theo an toàn Pha 0 + nhóm Không ăn + trùng món chính trong 7 ngày
    sanitized_days: list[dict | None] = [None] * PLAN_DAYS
    safety_failed: set[int] = set()
    dislike_failed: set[int] = set()
    initial_dislike_hits = 0

    for idx, day in enumerate(days, start=1):
        ok_day, _reasons, san = guardrails.validate_plan_for_activation(
            {"days": [day] * PLAN_DAYS},
            prof,
            target_kcal=target,
            exercises_catalog=exercises_catalog,
            weight_kg=weight_kg,
            check_deviation=True,
        )
        if ok_day and san is not None and not food_preferences.day_has_favorite_condition_conflict(day, raw_prefs, prof):
            sanitized_days[idx - 1] = san["days"][0]
        else:
            safety_failed.add(idx)

        d_hits = food_preferences.check_day_dislike_violations(day, raw_dislikes)
        if d_hits:
            dislike_failed.add(idx)
            initial_dislike_hits += len(d_hits)

    dup_failed, _ = food_preferences.find_duplicate_main_days(days)
    failed_indices = sorted(safety_failed | dislike_failed | dup_failed)

    # 2. Sinh lại tối đa ĐÚNG 1 LẦN cho hợp của mọi ngày lỗi (an toàn + không ăn + trùng món)
    if failed_indices:
        rem = (deadline_monotonic - time.monotonic()) if deadline_monotonic is not None else 120.0
        if rem > 5.0:
            kept_mains = sorted({
                m for day_idx, d in enumerate(days, start=1)
                if day_idx not in failed_indices
                for meal in (d.get("meals") or [])
                if (m := food_preferences.normalize_main_dish(meal.get("name")))
            })
            avoid_dup_hint = (
                f" Không lặp lại các món chính đã có ở ngày giữ nguyên: {', '.join(kept_mains)}."
                if kept_mains else ""
            )
            repair_prompt = (
                f"{prompt}\n\nHãy CHỈ sinh lại các ngày có day_index thuộc danh sách {failed_indices} "
                f"(giữ tổng kcal mỗi ngày xấp xỉ {target} kcal, tuyệt đối tránh dị ứng, tránh nhóm Không ăn "
                f"và tuân thủ bài tập an toàn.{avoid_dup_hint}) "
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
                    if 1 <= idx <= PLAN_DAYS:
                        sanitized_days[idx - 1] = rep_day
            elif safety_failed or dislike_failed:
                return _run_fallback()
        elif safety_failed or dislike_failed:
            return _run_fallback()

    if any(d is None for d in sanitized_days):
        return _run_fallback()

    candidate = {"days": [d for d in sanitized_days if d is not None]}
    ok_all, _reasons, san_all = guardrails.validate_plan_for_activation(
        candidate,
        prof,
        target_kcal=target,
        exercises_catalog=exercises_catalog,
        weight_kg=weight_kg,
        check_deviation=True,
    )
    if not ok_all or san_all is None:
        return _run_fallback()

    # Kiểm tra lại food_dislikes sau lượt sửa duy nhất; nếu vẫn vi phạm -> fallback tránh cả dị ứng lẫn Không ăn
    rem_dislike_days, rem_dislike_hits = food_preferences.check_plan_dislike_violations(
        san_all["days"], raw_dislikes
    )
    if rem_dislike_days or any(food_preferences.day_has_favorite_condition_conflict(day, raw_prefs, prof) for day in san_all["days"]):
        return _run_fallback(fixed_dislikes=initial_dislike_hits)

    # Đạt an toàn + Không ăn -> kích hoạt (dù vẫn còn lặp món chính thì ghi variety_ok=False + lý do)
    san_all["meta"] = food_preferences.compute_plan_meta(
        san_all["days"],
        active_food_prefs=active_prefs,
        exercise_prefs=ex_prefs,
        dislike_violations_fixed=max(0, initial_dislike_hits - rem_dislike_hits),
        fallback_used=False,
        reasons=pref_reasons,
    )
    return san_all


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
    status: str = "ACTIVE",
    start_date: date | None = None,
    end_date: date | None = None,
    parent_plan_id=None,
    record_weight: bool = False,
) -> NutritionPlan:
    """Lưu lộ trình mới version+1.

    - Nếu `status == "ACTIVE"`: hạ lộ trình đang ACTIVE xuống `old_status` (mặc định REVISED).
    - Nếu `status == "PENDING_EXPERT_REVIEW"`: giữ nguyên lộ trình đang ACTIVE cũ, chỉ hủy các bản nháp chưa duyệt cũ.
    Không commit - caller quyết định thời điểm commit.
    """
    from app.services import training_energy
    content = training_energy.tag_draft(db, user, content, target)
    effective_start = start_date or date.today()
    latest = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.user_id == user.id)  # type: ignore
        .order_by(NutritionPlan.version.desc())  # type: ignore
        .first()
    )
    if status == "PENDING_EXPERT_REVIEW":
        old_drafts = (
            db.query(NutritionPlan)
            .filter(
                NutritionPlan.user_id == user.id,  # type: ignore
                NutritionPlan.status == "PENDING_EXPERT_REVIEW",  # type: ignore
            )
            .all()
        )
        for draft in old_drafts:
            draft.status = "CANCELLED"  # type: ignore
    else:
        active = (
            db.query(NutritionPlan)
            .filter(NutritionPlan.user_id == user.id, NutritionPlan.status == "ACTIVE")  # type: ignore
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
        status=status,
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
    meta = plan.content.get("meta") if isinstance(plan.content, dict) else None
    return {
        "id": plan.id,
        "version": plan.version,
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "goal": plan.goal,
        "daily_kcal_target": plan.daily_kcal_target,
        "content": plan.content,
        "meta": meta,
        "status": plan.status,
        "expert_reviewed": bool(getattr(plan, "reviewed_by", None) or getattr(plan, "reviewed_at", None)),
        "expert_edited": bool(getattr(plan, "expert_edited", False)),
        "expert_review_note": getattr(plan, "expert_review_note", None),
        "reviewed_at": getattr(plan, "reviewed_at", None),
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
    raw_dislikes = food_preferences.normalize_valid_codes(profile_data.get("food_dislikes"))
    raw_prefs = food_preferences.normalize_valid_codes(profile_data.get("food_preferences"))
    prof = _guard_profile_from_data(profile_data, target)
    active_prefs, pref_reasons = food_preferences.filter_conflicting_preferences(
        raw_prefs, prof.allergens, raw_dislikes, conditions=prof.conditions
    )
    ex_prefs = (profile_data.get("exercise_preferences") or []) + (
        profile_data.get("custom_exercise_preferences") or []
    )

    candidates = []
    avoid = list(previous_meals or [])
    batches = min(settings.PLAN_PROGRAM_MAX_BATCHES, max(1, (program_days + 6) // 7))
    deadline = deadline_monotonic if deadline_monotonic is not None else time.monotonic() + settings.PLAN_JOB_BUDGET_SECONDS
    any_fallback = False
    for index in range(batches):
        now = time.monotonic()
        if index and deadline - now < 25:
            break
        # Chia ngân sách còn lại; lượt đầu không được chiếm toàn bộ thời gian.
        batch_deadline = min(deadline, now + max(0, deadline - now) / (batches - index))
        batch = generate_content_with_repair(profile_data=profile_data, target=target,
            note=note, tracking=tracking, previous_meals=avoid[-126:],
            exercises_catalog=exercises_catalog, user=user, deadline_monotonic=batch_deadline)
        if (batch.get("meta") or {}).get("fallback_used"):
            any_fallback = True
        candidates.extend(batch['days'])
        avoid.extend(previous_meal_names(batch))
        if any_fallback:
            # AI đã lỗi/quá hạn: không gọi tiếp chỉ để nhận thêm dữ liệu dự phòng.
            break
    result = make_schedule(
        candidates,
        program_days,
        target,
        active_prefs,
        ex_prefs,
        previous_meals or [],
    )
    snacks = [day['snack'] for day in candidates if isinstance(day.get('snack'), dict)
              and 0 < float(day['snack'].get('kcal') or 0) <= target * .1]
    for index, day in enumerate(result['days']):
        if snacks:
            safe = [snack for snack in snacks if not food_preferences.match_food_codes(str(snack.get('name') or ''), raw_dislikes)
                    and not guardrails.check_food_text(str(snack.get('name') or ''), prof)
                    and sum(float(meal.get('kcal') or 0) for meal in day['meals']) + float(snack['kcal']) <= target * 1.2]
            if safe:
                day['meals'].append({**safe[index % len(safe)], 'type':'Phụ', 'optional':True})
    # Xếp lại trên toàn chương trình để có ngày nghỉ và tăng dần thời lượng.
    exercise_schedule.apply(result, profile_data, exercises_catalog)
    ok, reasons, sanitized = guardrails.validate_plan_for_activation(result, prof, target_kcal=target,
        exercises_catalog=exercises_catalog, weight_kg=profile_data.get('weight_kg'),
        check_deviation=True, allow_exercise_fallback=False)
    if not ok or sanitized is None:
        raise ValueError('; '.join(r['message'] for r in reasons[:3]))
    sanitized["meta"] = food_preferences.compute_plan_meta(
        sanitized["days"],
        active_food_prefs=active_prefs,
        exercise_prefs=ex_prefs,
        fallback_used=any_fallback,
        reasons=pref_reasons,
    )
    return exercise_schedule.apply(sanitized, profile_data, exercises_catalog)
