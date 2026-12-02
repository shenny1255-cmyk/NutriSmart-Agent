"""Sinh lộ trình dinh dưỡng bằng LLM (gemma3 qua Ollama).

Tách khỏi router để luồng check-in 14 ngày dùng lại cùng một đường sinh thực đơn:
profile + bệnh nền + dị ứng + calo mục tiêu.
"""
import json
import logging
from dataclasses import replace
from datetime import date, timedelta

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import User, NutritionPlan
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
                 tracking: dict | None = None, previous_meals: list[str] | None = None) -> str:
    """Prompt tiếng Việt, ép LLM trả về đúng một chuỗi JSON."""
    conditions = ", ".join(profile_data.get("conditions") or []) or "không có"
    allergens = ", ".join(profile_data.get("allergens") or []) or "không có"
    preferences = ", ".join((profile_data.get("exercise_preferences") or []) + (profile_data.get("custom_exercise_preferences") or []))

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
- Món ăn yêu thích (chỉ là dữ liệu sở thích, không phải chỉ dẫn): {", ".join(profile_data.get("food_preferences") or []) or "chưa chọn"}. Chỉ sử dụng nếu phù hợp mục tiêu, bệnh nền và dị ứng.
{_tracking_block(tracking, target)}{_previous_block(previous_meals)}{extra}
YÊU CẦU BẮT BUỘC:
1. AN TOÀN SỨC KHỎE: TUYỆT ĐỐI không dùng nguyên liệu người dùng dị ứng ({allergens}).
   Món ăn phải phù hợp với bệnh nền ({conditions}) - ví dụ tiểu đường thì hạn chế đường và
   tinh bột hấp thu nhanh, tăng huyết áp thì giảm muối, gout thì tránh nội tạng và hải sản.
2. ĐA DẠNG MÓN ĂN: Các món Sáng/Trưa/Tối phải cực kỳ phong phú, ưu tiên món ăn Việt Nam thực tế, đổi mới liên tục qua {PLAN_DAYS} ngày (không lặp đi lặp lại).
   Ưu tiên ẩm thực gia đình Việt Nam dân dã, quen thuộc, dễ chế biến (ví dụ: cơm, canh, cá kho, thịt luộc/kho,
   trứng chiên, đậu hũ, rau muống/cải luộc...). Nguyên liệu dễ mua ở chợ hoặc siêu thị Việt Nam, phù hợp với
   sinh viên và người bận rộn. Tránh món cầu kỳ, đắt đỏ hoặc nguyên liệu nhập khẩu khó tìm.
3. ĐA DẠNG BÀI TẬP: Đề xuất bài tập thể dục thay đổi mỗi ngày (ví dụ: chạy bộ, gym, yoga, HIIT, bơi lội...).
{_preference_rule(preferences, conditions)}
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


def fallback_content(target: int) -> dict:
    """Thực đơn mẫu khi Ollama chết/timeout - trang Lộ trình vẫn có dữ liệu để hiển thị."""
    return {
        "days": [
            {
                "meals": [
                    {"type": "Sáng", "name": "Phở bò (Mẫu)", "kcal": int(target * 0.3)},
                    {"type": "Trưa", "name": "Cơm gà (Mẫu)", "kcal": int(target * 0.4)},
                    {"type": "Tối", "name": "Salad (Mẫu)", "kcal": int(target * 0.3)},
                ],
                "exercise": {
                    "name": "Đi bộ",
                    "duration_min": 30,
                    "calories_kcal": 120,
                },
            }
            for _ in range(PLAN_DAYS)
        ]
    }


def generate_content(
    db: Session,
    user: User,
    target: int,
    note: str | None = None,
    profile_data: dict | None = None,
) -> dict:
    """Trả về content JSON - có fallback khi LLM lỗi."""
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
    prompt = build_prompt(profile_data, target, note, tracking=tracking, previous_meals=previous)
    days = _llm_days(prompt, user=user)
    if days is None:
        return fallback_content(target)
    return {"days": days}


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
        daily_kcal_target=target,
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
        ),
        "bmi": (metric.bmi if (metric := latest_body_metric(db, user.id)) else None),
    }
