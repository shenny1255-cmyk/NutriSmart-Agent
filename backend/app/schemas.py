from datetime import date, datetime
import re
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, ConfigDict, BeforeValidator, AfterValidator, field_validator, model_validator


def _normalize_email(v: str) -> str:
    """Trim + thường hoá email trước khi EmailStr kiểm tra → không phân biệt hoa/thường."""
    return v.strip().lower() if isinstance(v, str) else v


# Chấp nhận MỌI nhà cung cấp (EmailStr không chặn theo domain), luôn lưu ở dạng chuẩn hoá.
NormalizedEmail = Annotated[EmailStr, BeforeValidator(_normalize_email)]


def _enforce_email_policy(value: str) -> str:
    """Đăng ký chỉ nhận nhà cung cấp chính thống, không nhận bí danh + và chặn email rác."""
    from app.services import email_policy
    reason = email_policy.rejection_reason(str(value))
    if reason:
        raise ValueError(reason)
    return value


# Chỉ dùng khi tạo tài khoản; đăng nhập vẫn nhận NormalizedEmail để tài khoản cũ không bị khóa ngoài.
RegistrationEmail = Annotated[NormalizedEmail, AfterValidator(_enforce_email_policy)]

PASSWORD_SPECIALS = "!@#$%^&*()_+-=[]{}|;:,.<>?"
COMMON_PASSWORDS = frozenset({
    "12345678", "123456789", "1234567890", "87654321", "11111111", "00000000", "12341234",
    "password", "password1", "password123", "password@123", "passw0rd", "p@ssw0rd", "p@ssword1",
    "admin123", "admin1234", "admin@123", "administrator", "qwerty123", "qwertyuiop", "abc12345",
    "abcd1234", "iloveyou", "letmein1", "welcome1", "welcome123", "matkhau123", "nutrismart", "healthyroute", "healthyroute123", "healthyroute@123",
    "nutrismart123", "nutrismart@123", "demo1234", "changeme", "test1234",
})


def _validate_strong_password(value: str) -> str:
    """Mật khẩu 8-64 ký tự, đủ hoa/thường/số/ký tự đặc biệt và không nằm trong danh sách phổ biến."""
    if len(value) < 8:
        raise ValueError("Mật khẩu phải có ít nhất 8 ký tự")
    if len(value) > 64:
        raise ValueError("Mật khẩu không được dài quá 64 ký tự")
    if any(char.isspace() for char in value):
        raise ValueError("Mật khẩu không được chứa khoảng trắng")
    missing = []
    if not any(char.isupper() for char in value):
        missing.append("1 chữ hoa")
    if not any(char.islower() for char in value):
        missing.append("1 chữ thường")
    if not any(char.isdigit() for char in value):
        missing.append("1 chữ số")
    if not any(char in PASSWORD_SPECIALS for char in value):
        missing.append("1 ký tự đặc biệt (!@#$%^&*...)")
    if missing:
        raise ValueError("Mật khẩu cần có ít nhất " + ", ".join(missing))
    if value.lower() in COMMON_PASSWORDS:
        raise ValueError("Mật khẩu này quá phổ biến, vui lòng chọn mật khẩu khác")
    return value


StrongPassword = Annotated[str, AfterValidator(_validate_strong_password)]


def _validate_birth_date(value: date) -> date:
    """Ngày sinh phải từ 15 đến 100 tuổi và không ở trong tương lai hoặc trước năm 1920."""
    today = date.today()
    if value > today:
        raise ValueError("Ngày sinh không được ở trong tương lai")
    age = today.year - value.year - (
        (today.month, today.day) < (value.month, value.day)
    )
    if age < 15:
        raise ValueError("Người dùng phải từ 15 tuổi trở lên")
    if age > 100 or value < date(1920, 1, 1):
        raise ValueError("Tuổi không được vượt quá 100 hoặc sinh trước năm 1920")
    return value


BirthDate = Annotated[date, AfterValidator(_validate_birth_date)]


def validate_body_metrics(height_cm: float, weight_kg: float) -> None:
    """Chặn tổ hợp số đo ngoài phạm vi hệ thống có thể tính dinh dưỡng an toàn."""
    bmi = weight_kg / (height_cm / 100) ** 2
    if not 10 <= bmi <= 80:
        raise ValueError("Tổ hợp chiều cao và cân nặng không hợp lý (BMI phải từ 10 đến 80)")


def _validate_full_name(value: str) -> str:
    """Chuẩn hóa và chỉ chấp nhận tên người gồm chữ cùng dấu phân cách thông dụng."""
    normalized = " ".join(value.strip().split())
    if not 2 <= len(normalized) <= 100:
        raise ValueError("Họ và tên phải có từ 2 đến 100 ký tự")
    parts = re.split(r"[ '\-’]", normalized)
    if any(not part or not all(char.isalpha() for char in part) for part in parts):
        raise ValueError("Họ và tên không được chứa emoji hoặc ký tự đặc biệt")
    return normalized


FullName = Annotated[str, AfterValidator(_validate_full_name)]


def _validate_food_name(value: str) -> str:
    """Tên món phải dễ đọc nhưng vẫn cho phép số và dấu thường gặp trong thực phẩm."""
    normalized = " ".join(value.strip().split())
    if not 2 <= len(normalized) <= 100:
        raise ValueError("Tên món phải có từ 2 đến 100 ký tự")
    if sum(char.isalpha() for char in normalized) < 2:
        raise ValueError("Tên món phải có ít nhất 2 chữ cái")
    allowed_punctuation = " &/().,'’+-%"
    if any(not (char.isalpha() or char.isdigit() or char in allowed_punctuation) for char in normalized):
        raise ValueError("Tên món không được chứa emoji hoặc ký tự đặc biệt")
    return normalized


FoodName = Annotated[str, AfterValidator(_validate_food_name)]


def _validate_custom_health_term(value: str) -> str:
    """Kiểm tra dữ liệu sức khỏe tự khai báo mà không giả vờ xác minh chẩn đoán."""
    normalized = " ".join(value.strip().split())
    if not 2 <= len(normalized) <= 80:
        raise ValueError("Tên tự khai báo phải có từ 2 đến 80 ký tự")
    letters = [char.casefold() for char in normalized if char.isalpha()]
    if len(letters) < 2:
        raise ValueError("Tên tự khai báo phải chứa ít nhất 2 chữ cái")
    allowed_punctuation = " -'’()/&.,"
    if any(not char.isalnum() and char not in allowed_punctuation for char in normalized):
        raise ValueError("Tên tự khai báo không được chứa emoji hoặc ký tự đặc biệt")
    if len(set(letters)) < 2:
        raise ValueError("Tên tự khai báo có nội dung lặp không hợp lệ")
    return normalized


CustomHealthTerm = Annotated[str, AfterValidator(_validate_custom_health_term)]


class CustomAllergenItem(BaseModel):
    name: CustomHealthTerm
    severity: Literal["UNKNOWN", "MILD", "MODERATE", "SEVERE"] = "UNKNOWN"


def _normalize_custom_allergen(value):
    # Tương thích dữ liệu chuỗi đã lưu trước khi bổ sung mức độ.
    return {"name": value, "severity": "UNKNOWN"} if isinstance(value, str) else value


CustomAllergen = Annotated[CustomAllergenItem, BeforeValidator(_normalize_custom_allergen)]


# Sở thích luyện tập: mã lưu trong DB → nhãn tiếng Việt (dùng cho prompt lộ trình và giao diện)
EXERCISE_PREFERENCE_LABELS: dict[str, str] = {
    "WALKING": "Đi bộ",
    "RUNNING": "Chạy bộ",
    "CYCLING": "Đạp xe",
    "SWIMMING": "Bơi lội",
    "YOGA": "Yoga, giãn cơ",
    "GYM": "Gym, tập tạ",
    "HOME_WORKOUT": "Tập tại nhà",
    "TEAM_SPORTS": "Thể thao đồng đội (bóng đá, cầu lông...)",
    "FOOTBALL": "Bóng đá",
    "BADMINTON": "Cầu lông",
    "PICKLEBALL": "Pickleball",
    "TENNIS": "Quần vợt (tennis)",
    "TABLE_TENNIS": "Bóng bàn",
    "BASKETBALL": "Bóng rổ",
    "VOLLEYBALL": "Bóng chuyền",
    "AEROBICS": "Aerobic, Zumba, nhảy",
    "PILATES": "Pilates",
    "HIIT": "HIIT cường độ cao",
    "MARTIAL_ARTS": "Võ thuật, boxing",
    "HIKING": "Leo núi, trekking",
    "JUMP_ROPE": "Nhảy dây",
    "STAIRS": "Leo cầu thang",
    "TAI_CHI": "Thái cực quyền, dưỡng sinh",
}
from app.services.food_preferences import (
    FOOD_PREFERENCE_LABELS,
    MAX_FOOD_DISLIKES,
    MAX_FOOD_PREFERENCES,
    validate_food_code_list,
    validate_no_pref_dislike_overlap,
)

# Tạo Literal từ chính danh sách trên để không phải viết mã 2 lần
ExercisePreference = Literal[tuple(EXERCISE_PREFERENCE_LABELS)]  # type: ignore[valid-type]
MAX_EXERCISE_PREFERENCES = len(EXERCISE_PREFERENCE_LABELS)
FoodPreference = Literal[tuple(FOOD_PREFERENCE_LABELS)]  # type: ignore[valid-type]


def _unique_preferences(values: list[str] | None) -> list[str] | None:
    """Bỏ mã trùng, giữ thứ tự người dùng chọn."""
    return list(dict.fromkeys(values)) if values is not None else None


def _unique_health_terms(values: list[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = value.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(value)
    return unique


def _unique_custom_allergens(values: list[CustomAllergenItem]) -> list[CustomAllergenItem]:
    unique: list[CustomAllergenItem] = []
    seen: set[str] = set()
    for value in values:
        key = value.name.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(value)
    return unique


# ---------- Register ----------
class ProfileIn(BaseModel):
    gender: Literal["MALE", "FEMALE", "OTHER"]
    birth_date: BirthDate
    height_cm: float = Field(gt=50, lt=250)
    weight_kg: float = Field(ge=20, le=300)
    activity_level: int = Field(ge=1, le=5)
    goal: Literal["LOSE_WEIGHT", "MAINTAIN", "GAIN_MUSCLE", "GAIN_WEIGHT", "MEDICAL"] = 'MAINTAIN'
    condition_ids: list[int] = []
    allergen_ids: list[int] = []
    custom_conditions: list[CustomHealthTerm] = Field(default_factory=list, max_length=10)
    custom_allergens: list[CustomAllergen] = Field(default_factory=list, max_length=10)
    food_preferences: list[FoodPreference] = Field(default_factory=list, max_length=MAX_FOOD_PREFERENCES)
    food_dislikes: list[FoodPreference] = Field(default_factory=list, max_length=MAX_FOOD_DISLIKES)
    custom_exercise_preferences: list[CustomHealthTerm] = Field(default_factory=list, max_length=10)
    exercise_preferences: list[ExercisePreference] = Field(default_factory=list, max_length=MAX_EXERCISE_PREFERENCES)

    @field_validator("food_preferences", mode="before")
    @classmethod
    def check_food_preferences(cls, values):
        if not isinstance(values, list):
            raise ValueError("Món thích phải là danh sách mã hợp lệ.")
        return validate_food_code_list(values, field_label="Món thích", max_items=MAX_FOOD_PREFERENCES)

    @field_validator("food_dislikes", mode="before")
    @classmethod
    def check_food_dislikes(cls, values):
        if not isinstance(values, list):
            raise ValueError("Món không ăn phải là danh sách mã hợp lệ.")
        return validate_food_code_list(values, field_label="Món không ăn", max_items=MAX_FOOD_DISLIKES)

    @field_validator("exercise_preferences", "custom_exercise_preferences")
    @classmethod
    def unique_preferences(cls, values: list[str]) -> list[str]:
        return _unique_health_terms(values) if values else []

    @field_validator("custom_conditions")
    @classmethod
    def unique_custom_terms(cls, values: list[str]) -> list[str]:
        return _unique_health_terms(values)

    @field_validator("custom_allergens")
    @classmethod
    def unique_custom_allergens(cls, values: list[CustomAllergenItem]) -> list[CustomAllergenItem]:
        return _unique_custom_allergens(values)

    @model_validator(mode="after")
    def validate_metrics(self):
        validate_body_metrics(self.height_cm, self.weight_kg)
        validate_no_pref_dislike_overlap(self.food_preferences, self.food_dislikes)
        return self


class ConsentsIn(BaseModel):
    """Đồng ý khi đăng ký (Nghị định 13/2023): tách từng mục đích, không có giá trị mặc định
    'đã đồng ý' - client phải gửi tường minh."""
    terms: bool
    health_data: bool
    cloud_ai: bool = False
    medical_review: bool | None = None
    cloud_ai_medical: bool | None = None

    @model_validator(mode="after")
    def _bat_buoc(self):
        if not self.terms:
            raise ValueError("Cần đồng ý Điều khoản sử dụng và Chính sách quyền riêng tư")
        if not self.health_data:
            raise ValueError("Cần đồng ý cho phép xử lý dữ liệu sức khỏe để dùng HealthyRoute")
        return self


class ConsentUpdateIn(BaseModel):
    """Cập nhật trạng thái đồng ý/rút lại cho từng mục đích tùy chọn (Nghị định 13/2023)."""
    consent_type: Literal["CLOUD_AI", "MEDICAL_REVIEW", "CLOUD_AI_MEDICAL"]
    granted: bool
    source: Literal["PROFILE", "PLAN", "MEDICAL_UPLOAD", "MEDICAL_SUBMIT"] = "PROFILE"


class RegisterIn(BaseModel):
    email: RegistrationEmail
    password: StrongPassword
    full_name: FullName
    profile: ProfileIn
    consents: ConsentsIn
    honeypot: str | None = None  # trường ẩn chống bot: người thật không bao giờ điền
    pin_token: str | None = None


class GoogleStartIn(BaseModel):
    credential: str = Field(min_length=1, max_length=16000)
    challenge: str = Field(min_length=1, max_length=4096)
    mode: Literal["login", "register"]


class GoogleCompleteIn(BaseModel):
    registration_token: str = Field(min_length=1, max_length=4096)
    full_name: FullName
    profile: ProfileIn
    consents: ConsentsIn
    honeypot: str | None = None


class SendPinIn(BaseModel):
    email: RegistrationEmail


class VerifyPinIn(BaseModel):
    email: RegistrationEmail
    pin: str = Field(pattern=r"^\d{6}$")


class VerifyPinOut(BaseModel):
    verified: bool
    pin_token: str


class PasswordResetRequestIn(BaseModel):
    email: NormalizedEmail


class PasswordResetConfirmIn(PasswordResetRequestIn):
    pin: str = Field(pattern=r"^[0-9]{6}$")
    password: StrongPassword

    @field_validator("password")
    @classmethod
    def password_byte_limit(cls, value):
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Mật khẩu vượt quá 72 byte")
        return value


class GoogleLinkIn(BaseModel):
    link_token: str = Field(max_length=5000)
    password: str = Field(min_length=1, max_length=128)


class ConsentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    consent_type: str
    granted: bool
    version: str
    source: str
    created_at: datetime


class LoginIn(BaseModel):
    email: NormalizedEmail
    password: str


class EmailAvailabilityIn(BaseModel):
    email: NormalizedEmail


class EmailAvailabilityOut(BaseModel):
    available: bool
    reason: Literal["taken", "not_allowed", "disposable"] | None = None
    message: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Catalog ----------
class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class RolePermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    role: str
    can_manage_users: bool = False
    can_manage_foods: bool = False
    can_manage_categories: bool = False
    can_review_documents: bool = False
    can_review_plans: bool = False
    can_review_ai_chat: bool = False
    can_review_logs: bool = False
    can_manage_permissions: bool = False


class StaffProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    staff_code: str
    full_name: str
    gender: str | None = None
    birth_date: date | None = None
    specialization: str | None = None
    qualification: str | None = None
    employment_status: str = "ACTIVE"


# ---------- User ----------
class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    full_name: str | None = None
    role: str
    staff_profile: StaffProfileOut | None = None
    role_permission: RolePermissionOut | None = None


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    gender: str | None = None
    birth_date: date | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    bmi: float | None = None
    activity_level: int | None = None
    goal: str | None = None
    daily_calorie_target: int | None = None
    target_weight_kg: float | None = None
    goal_weeks: int | None = None
    conditions: list[ItemOut] = []
    allergens: list[ItemOut] = []
    custom_conditions: list[str] = []
    custom_allergens: list[CustomAllergenItem] = []
    food_preferences: list[str] = []
    food_dislikes: list[str] = []
    food_favorite_items: list[dict] = []
    food_dislike_items: list[dict] = []
    custom_exercise_preferences: list[str] = []
    exercise_preferences: list[str] = []
    ai_local_only: bool = False

    @field_validator("exercise_preferences", "food_preferences", "food_dislikes", "food_favorite_items",
                     "food_dislike_items", "custom_exercise_preferences", mode="before")
    @classmethod
    def _none_la_rong(cls, value):
        # Hồ sơ chưa flush xuống DB thì cột JSONB chưa có default → None nghĩa là chưa chọn
        return value if value is not None else []

    @field_validator("ai_local_only", mode="before")
    @classmethod
    def _none_la_tat(cls, value):
        # Hồ sơ chưa flush xuống DB thì default của cột chưa được gán → None nghĩa là tắt
        return bool(value) if value is not None else False


class MeOut(UserOut):
    """GET /auth/me trả về kèm hồ sơ sức khỏe để frontend dùng."""
    profile: ProfileOut | None = None
    avatar: str | None = None


class AvatarIn(BaseModel):
    """Ảnh đại diện dạng data URL đã thu nhỏ; null để gỡ ảnh."""
    avatar: str | None = Field(max_length=210_000)


class UserProfileUpdateIn(BaseModel):
    """Cập nhật thông tin cá nhân + hồ sơ sức khỏe."""
    full_name: FullName | None = None
    # Hồ sơ sức khỏe
    gender: Literal["MALE", "FEMALE", "OTHER"] | None = None
    birth_date: BirthDate | None = None
    height_cm: float | None = Field(default=None, gt=50, lt=250)
    weight_kg: float | None = Field(default=None, ge=20, le=300)
    activity_level: int | None = Field(default=None, ge=1, le=5)
    goal: Literal["LOSE_WEIGHT", "MAINTAIN", "GAIN_MUSCLE", "GAIN_WEIGHT", "MEDICAL"] | None = None
    # Cân nặng mong muốn (gửi null để xóa)
    target_weight_kg: float | None = Field(default=None, ge=20, le=300, allow_inf_nan=False)
    goal_weeks: int | None = Field(default=None, ge=1, le=52)
    condition_ids: list[int] | None = None
    allergen_ids: list[int] | None = None
    custom_conditions: list[CustomHealthTerm] | None = Field(default=None, max_length=10)
    custom_allergens: list[CustomAllergen] | None = Field(default=None, max_length=10)
    food_preferences: list[FoodPreference] | None = Field(default=None, max_length=MAX_FOOD_PREFERENCES)
    food_dislikes: list[FoodPreference] | None = Field(default=None, max_length=MAX_FOOD_DISLIKES)
    # Mã món cụ thể trong Bảng thành phần thực phẩm VN; tên do máy chủ tra, không nhận tên từ client
    food_favorite_codes: list[str] | None = Field(default=None, max_length=MAX_FOOD_PREFERENCES)
    food_dislike_codes: list[str] | None = Field(default=None, max_length=MAX_FOOD_DISLIKES)
    custom_exercise_preferences: list[CustomHealthTerm] | None = Field(default=None, max_length=10)
    exercise_preferences: list[ExercisePreference] | None = Field(default=None, max_length=MAX_EXERCISE_PREFERENCES)
    # Quyền riêng tư: chỉ xử lý bằng AI nội bộ (không gửi dữ liệu ra cloud)
    ai_local_only: bool | None = None

    @field_validator("food_preferences", mode="before")
    @classmethod
    def check_food_preferences(cls, values):
        if values is None:
            return None
        if not isinstance(values, list):
            raise ValueError("Món thích phải là danh sách mã hợp lệ.")
        return validate_food_code_list(values, field_label="Món thích", max_items=MAX_FOOD_PREFERENCES)

    @field_validator("food_dislikes", mode="before")
    @classmethod
    def check_food_dislikes(cls, values):
        if values is None:
            return None
        if not isinstance(values, list):
            raise ValueError("Món không ăn phải là danh sách mã hợp lệ.")
        return validate_food_code_list(values, field_label="Món không ăn", max_items=MAX_FOOD_DISLIKES)

    @field_validator("exercise_preferences", "custom_exercise_preferences")
    @classmethod
    def unique_preferences(cls, values: list[str] | None) -> list[str] | None:
        return _unique_health_terms(values) if values is not None else None

    @field_validator("custom_conditions")
    @classmethod
    def unique_custom_terms(cls, values: list[str] | None) -> list[str] | None:
        return _unique_health_terms(values) if values is not None else None

    @field_validator("custom_allergens")
    @classmethod
    def unique_custom_allergens(cls, values: list[CustomAllergenItem] | None) -> list[CustomAllergenItem] | None:
        return _unique_custom_allergens(values) if values is not None else None

    @model_validator(mode="after")
    def validate_metrics(self):
        if self.height_cm is not None and self.weight_kg is not None:
            validate_body_metrics(self.height_cm, self.weight_kg)
        validate_no_pref_dislike_overlap(self.food_preferences, self.food_dislikes)
        return self


# ---------- Tạo chương trình dinh dưỡng ----------
class PlanGenerateIn(BaseModel):
    medical_document_ids: list[UUID] | None = Field(default=None, max_length=20)
    height_cm: float = Field(gt=50, lt=250, allow_inf_nan=False)
    weight_kg: float = Field(ge=20, le=300, allow_inf_nan=False)
    duration_months: int = Field(default=3, ge=1, le=12)
    checkin_count: int | None = Field(default=None, ge=1, le=51)
    confirm_recreate: bool = False
    expected_active_plan_id: UUID | None = None
    # Mục tiêu cân nặng cụ thể (giảm/tăng cân): đơn vị thời gian là TUẦN
    target_weight_kg: float | None = Field(default=None, ge=20, le=300, allow_inf_nan=False)
    goal_weeks: int | None = Field(default=None, ge=1, le=52)
    accept_risk: bool = False

    @model_validator(mode="after")
    def validate_metrics(self):
        validate_body_metrics(self.height_cm, self.weight_kg)
        if self.checkin_count is not None:
            from app.services.program_schedule import split_periods
            split_periods(self.duration_months, self.checkin_count)
        return self


class GoalRiskIn(BaseModel):
    current_weight_kg: float = Field(ge=20, le=300, allow_inf_nan=False)
    target_weight_kg: float | None = Field(default=None, ge=20, le=300, allow_inf_nan=False)
    goal_weeks: int = Field(ge=1, le=52)
    height_cm: float | None = Field(default=None, gt=50, lt=250, allow_inf_nan=False)
    # Mục tiêu đang chọn trong form (chưa lưu); bỏ trống thì dùng mục tiêu đã lưu
    goal: Literal["LOSE_WEIGHT", "MAINTAIN", "GAIN_MUSCLE", "GAIN_WEIGHT", "MEDICAL"] | None = None


class ProgramFinishIn(BaseModel):
    current_weight_kg: float = Field(ge=20, le=300, allow_inf_nan=False)
    confirm_not_achieved: bool = False


class PlanExtendIn(BaseModel):
    additional_months: int = Field(ge=1, le=11)


PlanItemKey = Literal["meal:0", "meal:1", "meal:2", "meal:3", "exercise"]


class PlanProgressIn(BaseModel):
    checked_items: list[PlanItemKey] = Field(default_factory=list, max_length=4)

    @field_validator("checked_items")
    @classmethod
    def unique_items(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Danh sách mục hoàn thành không được trùng")
        return values


# ---------- Check-in tiến độ 14 ngày ----------
class CheckinSubmitIn(BaseModel):
    actual_weight_kg: float = Field(ge=20, le=300, allow_inf_nan=False)
    actual_waist_cm: float | None = Field(default=None, ge=30, le=250, allow_inf_nan=False)
    actual_activity_level: int = Field(ge=1, le=5)
    adherence_pct: int = Field(ge=0, le=100)
    energy_level: int | None = Field(default=None, ge=1, le=5)
    hunger_level: int | None = Field(default=None, ge=1, le=5)
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=1000)


class CheckinDecisionIn(BaseModel):
    action: Literal["CONTINUE", "APPLY_ADJUSTMENT"]


class PlanCheckinOut(BaseModel):
    id: UUID
    plan_id: UUID
    period_number: int
    start_date: date
    period_end: date
    due_date: date
    grace_until: date
    display_status: str
    status: str
    baseline_weight_kg: float
    expected_weight_min_kg: float
    expected_weight_max_kg: float
    target_kcal_snapshot: int
    goal_snapshot: str
    actual_weight_kg: float | None = None
    actual_waist_cm: float | None = None
    actual_activity_level: int | None = None
    adherence_pct: int | None = None
    energy_level: int | None = None
    hunger_level: int | None = None
    sleep_quality: int | None = None
    notes: str | None = None
    meal_log_days: int | None = None
    avg_kcal_intake: float | None = None
    weight_change_kg: float | None = None
    data_quality_result: str | None = None
    adherence_result: str | None = None
    outcome_result: str | None = None
    safety_flags: list[str] = Field(default_factory=list)
    recommendation: str | None = None
    recommendation_reason: str | None = None
    proposed_kcal_target: int | None = None
    training_summary: dict | None = None
    ai_feedback: str | None = None
    feedback_status: str
    decision: str | None = None
    adjusted_plan_id: UUID | None = None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    title: str
    body: str | None = None
    is_read: bool
    created_at: datetime


# ---------- Tracking ----------
class DailySummaryOut(BaseModel):
    day: date
    kcal_intake: float
    kcal_burned: float
    daily_calorie_target: int | None
    kcal_remaining: float | None


class ActivityIn(BaseModel):
    steps: int = Field(ge=0, le=100_000, default=0)
    calories_burned: float = Field(ge=0, le=10_000, default=0.0)
    distance_km: float = Field(ge=0, le=200, default=0.0)
    log_date: date | None = None  # None = hôm nay
    replace: bool = False  # True: ghi đè chính xác số bước (Web khi sửa); False: dùng max(cũ, mới) (Mobile)


class PlanExerciseSyncOut(BaseModel):
    exercise_name: str
    required_kcal: float
    actual_kcal: float
    remaining_kcal: float
    progress_date: date
    checked: bool
    auto_checked: bool
    eligible: bool
    reason: Literal[
        "BELOW_TARGET",
        "TARGET_REACHED",
        "AUTO_CHECKED",
        "ALREADY_CHECKED",
        "CHECKIN_CLOSED",
        "PROGRAM_INACTIVE",
    ]
    source: Literal["MOBILE", "PLAN"] | None = None


class TodayActivityOut(BaseModel):
    steps: int
    calories_burned: float
    distance_km: float
    log_date: date
    plan_exercise: PlanExerciseSyncOut | None = None


# ---------- Nhật ký thủ công (bữa ăn / vận động / cân nặng) ----------
class FoodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    serving_desc: str | None = None
    calories_kcal: float
    protein_g: float | None = None
    carb_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = Field(default=None, ge=0, le=500)



class FoodCompositionOut(BaseModel):
    """Một dòng Bảng thành phần thực phẩm Việt Nam 2007 (giá trị/100 g phần ăn được)."""
    model_config = ConfigDict(from_attributes=True)
    code: str
    name_vi: str
    name_en: str | None = None
    food_group: str | None = None
    waste_pct: float | None = None
    energy_kcal: float
    protein_g: float | None = None
    fat_g: float | None = None
    carb_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None
    cholesterol_mg: float | None = None
    purine_mg: float | None = None
    book_page: int | None = None
    source: str
    check_note: str | None = None
    review_status: str


class FoodCompositionDetailOut(FoodCompositionOut):
    per_portion: dict | None = None   # giá trị đã quy đổi theo ?grams=

class ExerciseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    met_value: float | None = None
    category: str | None = None


def _not_future_vn(value: date | None) -> date | None:
    """Ngày ghi nhật ký không được vượt quá hôm nay theo giờ Việt Nam."""
    from datetime import timedelta, timezone
    if value is not None and value > datetime.now(timezone(timedelta(hours=7))).date():
        raise ValueError("Ngày ghi nhật ký không được ở trong tương lai")
    return value


MealDate = Annotated[date | None, AfterValidator(_not_future_vn)]


class ManualMealIn(BaseModel):
    """Ghi bữa ăn tay: chọn món có sẵn (food_id) hoặc gõ tên món mới."""
    food_id: UUID | None = None
    food_name: FoodName | None = None
    calories_kcal: float | None = Field(default=None, ge=1, le=5000)
    protein_g: float = Field(default=0.0, ge=0, le=500)
    carb_g: float = Field(default=0.0, ge=0, le=1000)
    fat_g: float = Field(default=0.0, ge=0, le=500)
    fiber_g: float | None = Field(default=None, ge=0, le=500)
    meal_type: Literal["BREAKFAST", "LUNCH", "DINNER", "SNACK"] = "LUNCH"
    quantity: float = Field(default=1.0, ge=0.5, le=20)
    log_date: MealDate = None


class MealIngredientIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    grams: float = Field(gt=0, le=3000, allow_inf_nan=False)


class MealIngredientsIn(BaseModel):
    components: list[MealIngredientIn] = Field(min_length=1, max_length=15)


class MealLogOut(BaseModel):
    components: list[dict] = Field(default_factory=list)
    id: int
    food_name: str
    meal_type: str
    quantity: float
    calories_kcal: float
    protein_g: float | None = None
    carb_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    nutrition_partial: list[str] = Field(default_factory=list)
    log_date: date
    source_type: str | None = None
    # True khi bữa ăn vừa ghi đã tự đánh dấu hoàn thành ô tương ứng trên Lộ trình.
    plan_synced: bool = False


class ManualActivityIn(BaseModel):
    """Ghi buổi tập tay. Bỏ trống calories_burned → tự tính theo MET × cân nặng × phút."""
    exercise_id: int | None = None
    exercise_name: str | None = Field(default=None,min_length=2,max_length=200)
    duration_min: int = Field(ge=1, le=600)
    calories_burned: float | None = Field(default=None, ge=1, le=5000,allow_inf_nan=False)
    steps: int = Field(default=0, ge=0)
    started_at: datetime | None = None
    ended_at: datetime | None = None

    @field_validator('exercise_name',mode='before')
    @classmethod
    def clean_exercise_name(cls,value):
        return ' '.join(value.split()) if isinstance(value,str) else value

    @model_validator(mode='after')
    def valid_exercise_selection(self):
        if (self.exercise_id is None)==(self.exercise_name is None):
            raise ValueError('Chọn một bài có sẵn hoặc nhập tên bài tập khác.')
        if self.exercise_name is not None:
            if not any(c.isalpha() for c in self.exercise_name):
                raise ValueError('Tên bài tập cần có chữ cái.')
            if self.calories_burned is None:
                raise ValueError('Bài tập tự nhập cần có kcal thực tế; hệ thống chưa có MET để tự tính.')
        return self


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    exercise_name: str
    duration_min: int
    calories_burned: float
    steps: int
    started_at: datetime | None = None
    ended_at: datetime | None = None
    logged_at: datetime
    source_type: str | None = None
    # Kết quả đồng bộ với Lộ trình khi ghi buổi tập (None = ngày đó không có lộ trình đang chạy)
    plan_synced: bool = False
    plan_remaining_kcal: float | None = None


class WeightIn(BaseModel):
    weight_kg: float = Field(ge=20, le=300)
    recorded_at: date | None = None


class WeightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    recorded_at: date
    weight_kg: float
    bmi: float | None = None


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    # Đây là schema TRẢ VỀ: email đã được validate lúc đăng ký, không validate lại.
    # Dùng EmailStr ở đây thì chỉ cần MỘT bản ghi cũ/rác có domain lạ (vd .local)
    # là cả danh sách người dùng hỏng → HTTP 500.
    email: str
    full_name: str | None
    role: str
    updated_at: datetime


class UpdateRoleIn(BaseModel):
    role: Literal["ADMIN", "EXPERT", "USER"]


class AdminCreateUserIn(BaseModel):
    full_name: FullName
    email: RegistrationEmail
    password: StrongPassword
    role: Literal["ADMIN", "EXPERT", "USER"]

    @field_validator("email")
    @classmethod
    def require_gmail(cls, value: EmailStr) -> EmailStr:
        if not str(value).lower().endswith("@gmail.com"):
            raise ValueError("Tài khoản do admin tạo phải dùng địa chỉ @gmail.com")
        return value


class BulkDeleteUsersIn(BaseModel):
    user_ids: list[UUID] = Field(min_length=1, max_length=100)

    @field_validator("user_ids")
    @classmethod
    def unique_user_ids(cls, value: list[UUID]) -> list[UUID]:
        return list(dict.fromkeys(value))


class BulkDeleteUsersOut(BaseModel):
    deleted_count: int


# ---------- Danh mục (tài liệu / thuốc) ----------
class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    parent_id: int | None = None      # chỉ dùng cho danh mục tài liệu

    @field_validator("name")
    @classmethod
    def validate_category_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2 or len(normalized) > 100:
            raise ValueError("Tên danh mục phải có từ 2 đến 100 ký tự")
        if not any(char.isalpha() for char in normalized):
            raise ValueError("Tên danh mục phải chứa chữ cái")
        allowed_punctuation = " &/().,'’+%-"
        if any(not char.isalnum() and char not in allowed_punctuation for char in normalized):
            raise ValueError("Tên danh mục không được chứa emoji hoặc ký tự đặc biệt")
        return normalized


class DocCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    parent_id: int | None = None
    so_tai_lieu: int = 0


# ---------- Documents ----------
class DocumentOut(BaseModel):
    reject_reason: str | None = None
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    source_url: str | None
    source_name: str | None
    category_id: int | None = None
    raw_text: str | None = None
    summary: str | None = None
    cover_image_url: str | None = None
    image_credit: str | None = None
    status: str
    created_at: datetime
    author_name: str | None = None
    source_organization: str | None = None


class DocumentReviewIn(BaseModel):
    status: Literal["APPROVED", "REJECTED"]
    category_id: int | None = None
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def reason_required_when_rejected(self):
        if self.status == "REJECTED" and not (self.reason or "").strip():
            raise ValueError("Bắt buộc nhập lý do khi từ chối tài liệu")
        return self


class DocumentCategoryUpdateIn(BaseModel):
    category_id: int | None = None


class CrawlIn(BaseModel):
    urls: list[str] = Field(min_length=1)
    category_id: int | None = None


class CrawlOut(BaseModel):
    inserted: int
    skipped: int
    documents: list[DocumentOut]


class CrawlPresetIn(BaseModel):
    # "who" là bí danh cũ của "vinmec", giữ để giao diện cũ không vỡ
    source: Literal["moh", "vinmec", "who", "all"] = "moh"
    limit: int = Field(default=10, ge=1, le=50)
    category_id: int | None = None


class DocPreviewChunkOut(BaseModel):
    chunk_index: int
    content: str
    token_count: int


class DocPreviewOut(BaseModel):
    id: UUID
    title: str
    source_name: str | None = None
    source_url: str | None = None
    category_id: int | None = None
    status: str
    raw_text: str
    content: str = ""
    summary: str | None = None
    cover_image_url: str | None = None
    image_credit: str | None = None
    author_name: str | None = None
    source_organization: str | None = None
    estimated_chunks: list[DocPreviewChunkOut]


class CrawlSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    source_key: str
    domain: str
    base_urls: list[str]
    is_active: bool
    created_at: datetime


class CrawlSourceCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    source_key: str = Field(min_length=2, max_length=100)
    domain: str = Field(min_length=3, max_length=255)
    base_urls: list[str] = []





# ---------- Audit ----------
class AuditOut(BaseModel):
    id: int
    actor_id: UUID | None
    actor_name: str | None = None
    actor_email: str | None = None
    action: str
    entity: str
    entity_id: str | None
    target_label: str | None = None
    description: str
    before_data: dict | None = None
    after_data: dict | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditListOut(BaseModel):
    items: list[AuditOut]
    total: int
    page: int
    page_size: int


# ---------- Chat (Trợ lý AI) ----------
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    language: Literal["vi", "en", "zh"] = "vi"


class CitationOut(BaseModel):
    """Nguồn trích dẫn - đúng hình dạng Chat.jsx đang đọc."""
    document_id: UUID | None = None
    title: str
    url: str | None = None
    snippet: str | None = None
    source_type: Literal["RAG", "EXTERNAL"] = "RAG"


class ChatFlagIn(BaseModel):
    reason: Literal["INACCURATE", "UNSAFE_CONDITION", "MISSING_CITATION", "OTHER"] = "INACCURATE"
    user_note: str | None = Field(default=None, max_length=1000)


class ChatFlagSummaryOut(BaseModel):
    hide_ai_answer: bool = False
    id: UUID
    status: str
    reason: str
    user_note: str | None = None
    expert_reply: str | None = None   # chỉ có sau khi Admin duyệt
    reject_reason: str | None = None  # chỉ có khi Chuyên gia từ chối
    created_at: datetime
    resolved_at: datetime | None = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: str
    content: str
    created_at: datetime
    citations: list[CitationOut] = []
    flag: ChatFlagSummaryOut | None = None


class ExpertChatFlagOut(BaseModel):
    hide_ai_answer: bool = False
    id: UUID
    message_id: int
    user_question: str | None = None
    ai_answer: str
    citations: list[CitationOut] = []
    reason: str
    user_note: str | None = None
    status: str
    expert_reply: str | None = None
    expert_note: str | None = None
    add_to_rag: bool = True
    user_health_summary: dict = {}
    rag_question: str | None = None
    sources: list[dict] = []
    reject_reason: str | None = None
    return_reason: str | None = None
    document_id: UUID | None = None
    submitted_at: datetime | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class ExpertChatFlagReviewIn(BaseModel):
    """Bước 1 - Chuyên gia: từ chối báo cáo, lưu nháp hoặc gửi Admin duyệt."""
    action: Literal["REJECT", "SAVE", "SUBMIT"]
    expert_reply: str | None = Field(default=None, max_length=5000)
    reject_reason: str | None = Field(default=None, max_length=1000)
    add_to_rag: bool = False
    rag_question: str | None = Field(default=None, max_length=500)
    source_ids: list[UUID] = Field(default_factory=list, max_length=10)


class ExpertChatFlagResolveIn(BaseModel):
    """Bước 2 - Admin: duyệt cuối hoặc trả lại kèm lý do."""
    action: Literal["APPROVE", "RETURN"]
    hide_ai_answer: bool = False
    return_reason: str | None = Field(default=None, max_length=1000)


class ExpertChatFlagResolveOut(BaseModel):
    hide_ai_answer: bool = False
    id: UUID
    status: str
    expert_reply: str | None = None
    expert_note: str | None = None
    add_to_rag: bool
    document_id: UUID | None = None
    document_status: str | None = None
    # None = không lưu RAG; False = chờ duyệt tài liệu / chưa index RAG nên AI chưa dùng
    rag_indexed: bool | None = None
    resolved_at: datetime | None = None


class GuardWarningOut(BaseModel):
    """Cảnh báo của Warning Engine (services/guardrails.py)."""
    level: Literal["DANGER", "WARNING", "INFO"]
    code: str
    message: str
    source: str | None = None
    context: str | None = None


class ChatReplyOut(BaseModel):
    reply: str
    citations: list[CitationOut] = []
    warnings: list[GuardWarningOut] = []


# ---------- Vision & Meal Logging ----------
class VisionComponentOut(BaseModel):
    name: str
    grams: float
    ai_grams: float
    source: Literal["FCT", "AI_ESTIMATE"]
    fct_code: str | None = None
    fct_name: str | None = None
    per_100g: dict[str, float | None]


class VisionComponentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    grams: float = Field(gt=0, le=3000)
    fct_code: str | None = Field(default=None, max_length=10)


class VisionFeedbackReviewOut(BaseModel):
    """Ca sửa cho Expert. Cố ý không có thông tin định danh người gửi."""
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    food_name: str
    ai_total_kcal: float | None = None
    predicted_kcal: float
    final_kcal: float | None = None
    predicted_components: list[VisionComponentOut]
    final_components: list[VisionComponentOut]
    status: str
    review_status: str
    review_note: str | None = None
    created_at: datetime


class VisionFeedbackReviewIn(BaseModel):
    action: Literal["APPROVE", "REJECT"]
    note: str | None = Field(default=None, max_length=500)
    components: list[VisionComponentIn] | None = Field(default=None, min_length=1, max_length=15)


class FewShotExampleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    food_name: str
    components: list[dict]
    total_kcal: float
    is_active: bool
    created_at: datetime


class FewShotExampleUpdateIn(BaseModel):
    is_active: bool


class MealAnalyzeOut(BaseModel):
    is_food_image: bool
    food_probability: float = Field(ge=0, le=1)
    rejection_reason: str | None = None
    food_name: FoodName | None = None
    calories_kcal: float | None = None
    protein_g: float | None = None
    carb_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = Field(default=None, ge=0, le=500)
    description: str | None = None
    confidence: float = Field(default=0, ge=0, le=1)
    warnings: list[GuardWarningOut] = []
    scan_id: UUID | None = None
    ai_total_kcal: float | None = None
    few_shot_used: int = 0
    components: list[VisionComponentOut] = []


class MealLogIn(BaseModel):
    # Cùng giới hạn với ManualMealIn: số liệu phi lý bị chặn ở đây thay vì tràn cột NUMERIC (500)
    # hoặc lọt vào bảng foods dùng chung (macro âm).
    food_name: FoodName
    calories_kcal: float = Field(ge=0, le=5000)
    protein_g: float = Field(default=0.0, ge=0, le=500)
    carb_g: float = Field(default=0.0, ge=0, le=1000)
    fat_g: float = Field(default=0.0, ge=0, le=500)
    fiber_g: float | None = Field(default=None, ge=0, le=500)
    meal_type: Literal["BREAKFAST", "LUNCH", "DINNER", "SNACK"] = "LUNCH"
    quantity: float = Field(default=1.0, gt=0, le=20)
    log_date: MealDate = None
    scan_id: UUID | None = None
    components: list[VisionComponentIn] | None = Field(default=None, min_length=1, max_length=15)

    @model_validator(mode="after")
    def scan_can_co_thanh_phan(self):
        if self.scan_id is not None and not self.components:
            raise ValueError("Vui lòng gửi các thành phần đã xác nhận của lần phân tích ảnh.")
        return self


# ---------- Kho bài viết (Articles) ----------
class ArticleCategoryBrief(BaseModel):
    id: int
    name: str
    slug: str


class ArticleOut(BaseModel):
    id: UUID
    title: str
    excerpt: str
    source_name: str | None = None
    source_url: str | None = None
    display_source: str | None = None  # source_name, hoặc tên miền của source_url cho bài cũ
    category: ArticleCategoryBrief | None = None
    approved_at: datetime | None = None
    summary: str | None = None
    cover_image_url: str | None = None
    image_credit: str | None = None
    reading_minutes: int = 1
    citation_line: str | None = None   # "Tên bài — Tác giả — Tổ chức"


class ArticleDetailOut(ArticleOut):
    source_citation: dict | None = None  # tiêu đề, mục, tác giả, năm của nguồn nội bộ
    """Một bài viết đầy đủ để người dùng đọc ngay trong ứng dụng."""
    content: str
    created_at: datetime | None = None


class DocumentCreateIn(BaseModel):
    source_url: str | None = Field(None, max_length=2048)
    title: str = Field(min_length=2, max_length=300)
    source_name: str = Field(min_length=2, max_length=150)
    content: str = Field(min_length=100)
    category_id: int | None = None
    summary: str | None = Field(None, max_length=300)
    cover_image_url: str | None = None
    image_credit: str | None = Field(None, max_length=200)


class DocExtractOut(BaseModel):
    """Kết quả tách file PDF/Word để Chuyên gia chỉnh tiếp trong trình soạn."""
    title_guess: str
    content: str
    images: list[str]
    word_count: int


class ImageUploadOut(BaseModel):
    url: str


class ArticleListOut(BaseModel):
    items: list[ArticleOut]
    total: int
    page: int
    page_size: int


class ArticleCategoryOut(BaseModel):
    id: int
    name: str
    slug: str
    article_count: int


# ---------- Duyệt y tế Pha 1 (MEDICAL) ----------

class PlanAccessOut(BaseModel):
    can_generate: bool
    can_use_current_plan: bool
    reason_code: str | None = None
    message: str | None = None
    review_status: str | None = None
    directive_id: UUID | None = None


class MedicalDirectiveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    version: int
    status: str
    approved_kcal_target: int | None = None
    guideline_notes: str | None = None
    macro_reference_notes: str | None = None
    source_reference: str | None = None
    is_doctor_ordered: bool = False
    plan_valid_from: datetime
    approved_at: datetime | None = None
    expires_at: datetime


class MedicalReviewUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    trigger_type: str
    pending_triggers: list[str] = []
    user_submitted: dict[str, Any] = {}
    status: str
    reviewer_note: str | None = None
    directive_id: UUID | None = None
    series_id: UUID | None = None
    checkin_id: UUID | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class PendingExpertPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    daily_kcal_target: int
    days_count: int = 7
    expert_edited: bool = False
    expert_review_note: str | None = None


class MedicalStatusOut(BaseModel):
    mode: str
    can_enter_queue: bool
    needs_medical_review: bool
    under_medical_control: bool
    has_medical_review_consent: bool
    has_cloud_ai_medical_consent: bool
    access: PlanAccessOut
    latest_review: MedicalReviewUserOut | None = None
    active_directive: MedicalDirectiveOut | None = None
    pending_resume: bool = False
    pending_expert_plan: PendingExpertPlanOut | None = None
    disclaimer: str


class MedicalReviewSubmitIn(BaseModel):
    user_submitted: dict[str, Any] = Field(default_factory=dict)


class ExpertMedicalReviewListOut(BaseModel):
    id: UUID
    trigger_type: str
    pending_triggers: list[str] = []
    status: str
    has_medical_review_consent: bool
    health_summary: dict[str, Any] = {}
    user_submitted: dict[str, Any] = {}
    reviewer_note: str | None = None
    directive_id: UUID | None = None
    checkin_id: UUID | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    document_count: int = 0


class ExpertMedicalReviewDetailOut(ExpertMedicalReviewListOut):
    document_assessment: dict[str, Any] = Field(default_factory=dict)
    needs_medical_review: bool = True
    gender: str | None = None
    age_range: str | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    checkin_summary: dict[str, Any] | None = None
    active_directive: MedicalDirectiveOut | None = None


from app.services.reviewed_health import ClinicalProfileIn


class ExpertMedicalDecisionIn(BaseModel):
    clinical_profile: ClinicalProfileIn | None = None
    records_version: str | None = Field(default=None, min_length=64, max_length=64)
    rejection_reason: Literal['INVALID_MEDICAL_DOCUMENT'] | None = None
    documents_verified: bool = False
    document_ids: list[UUID] | None = Field(default=None, max_length=50)
    decision: Literal["APPROVED", "ADJUSTED", "SEE_DOCTOR", "NEED_MORE_INFO", "CLEARED"]
    approved_kcal_target: int | None = None
    guideline_notes: str | None = Field(default=None, max_length=2000)
    macro_reference_notes: str | None = Field(default=None, max_length=2000)
    source_reference: str | None = Field(default=None, max_length=500)
    is_doctor_ordered: bool = False
    expires_days: int | None = Field(default=None, ge=1, le=365)
    reviewer_note: str | None = Field(default=None, max_length=2000)
    invalidate_current_plan: bool = False


class ExpertMedicalDecisionOut(BaseModel):
    id: UUID
    status: str
    reviewer_note: str | None = None
    directive_id: UUID | None = None
    directive: MedicalDirectiveOut | None = None
    reviewed_at: datetime | None = None


class ExpertPlanValidationOut(BaseModel):
    ok: bool
    reasons: list[GuardWarningOut] = []
    warnings: list[GuardWarningOut] = []


class ExpertPlanReviewListOut(BaseModel):
    id: UUID
    version: int
    status: str
    goal: str
    daily_kcal_target: int
    days_count: int = 7
    has_medical_review_consent: bool
    health_summary: dict[str, Any] = {}
    expert_edited: bool = False
    expert_review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class ExpertPlanReviewDetailOut(ExpertPlanReviewListOut):
    gender: str | None = None
    age_range: str | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    content: dict[str, Any] = {}
    meta: dict[str, Any] | None = None
    active_directive: MedicalDirectiveOut | None = None
    validation: ExpertPlanValidationOut


class ExpertPlanMealEditIn(BaseModel):
    type: str = Field(..., min_length=1, max_length=40)
    name: str = Field(..., min_length=2, max_length=300)
    kcal: int = Field(..., ge=50, le=2500)
    notes: str | None = Field(default=None, max_length=300)


class ExpertPlanExerciseEditIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    duration_min: int = Field(..., ge=0, le=600)  # 0: ngày nghỉ
    calories_kcal: int = Field(..., ge=0, le=3000)


class ExpertPlanDayEditIn(BaseModel):
    day: int | None = Field(default=None, ge=1, le=360)
    meals: list[ExpertPlanMealEditIn] = Field(..., min_length=3, max_length=3)
    exercise: ExpertPlanExerciseEditIn
    note: str | None = Field(default=None, max_length=300)


class ExpertPlanReviewUpdateIn(BaseModel):
    daily_kcal_target: int | None = Field(default=None, ge=1200, le=4000)
    days: list[ExpertPlanDayEditIn] = Field(..., min_length=7, max_length=360)
    expert_review_note: str | None = Field(default=None, max_length=2000)


class ExpertPlanReviewApproveIn(BaseModel):
    expert_review_note: str | None = Field(default=None, max_length=2000)


class ExpertPlanReviewRejectIn(BaseModel):
    expert_review_note: str = Field(..., min_length=2, max_length=2000)



class TrainingSettingsIn(BaseModel):
    forms: list[Literal["weight", "calisthenics", "cardio"]] = Field(min_length=1, max_length=2)
    form_weights: dict[Literal["weight", "calisthenics", "cardio"], Annotated[int, Field(strict=True, ge=1, le=100)]] | None = None
    priority_groups: list[Literal["chest", "back", "shoulders", "arms", "legs", "glutes", "core"]] = Field(default=[], max_length=7)
    level: Literal["beginner", "intermediate", "advanced"]
    days_per_week: int = Field(ge=3, le=7)
    equipment: Literal["gym", "home", "none"]

    @model_validator(mode="after")
    def valid_mix(self):
        if len(set(self.forms)) != len(self.forms):
            raise ValueError("Không được chọn trùng hình thức tập")
        if self.form_weights is None:
            self.form_weights = {form: 100 // len(self.forms) for form in self.forms}
        if set(self.form_weights) != set(self.forms) or sum(self.form_weights.values()) != 100:
            raise ValueError("Tỷ lệ phải khớp hình thức đã chọn và có tổng bằng 100%")
        if self.equipment == "none" and "weight" in self.forms:
            raise ValueError("Tập với tạ, máy cần dụng cụ. Hãy chọn tạ tại nhà/phòng gym hoặc đổi sang tự trọng.")
        return self



class TrainingProgressIn(BaseModel):
    exercise_id: str = Field(max_length=40)
    sets_done: int = Field(ge=0, le=100)
