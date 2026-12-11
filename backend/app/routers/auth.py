import base64
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from pydantic import ValidationError
from app.services import google_auth
from sqlalchemy.orm import Session

from app.deps import get_db, get_current_user
from app.models import User, UserProfile, UserMedicalCondition, UserAllergen, BodyMetricHistory, EmailPin, PinSendEvent, PlanCheckinSeries
from app.schemas import (
    RegisterIn, LoginIn, TokenOut, UserOut, MeOut, ProfileOut, UserProfileUpdateIn,
    EmailAvailabilityIn, EmailAvailabilityOut, ConsentOut, ConsentUpdateIn,
    SendPinIn, VerifyPinIn, VerifyPinOut, GoogleStartIn, GoogleCompleteIn,
    PasswordResetRequestIn, PasswordResetConfirmIn, GoogleLinkIn, AvatarIn,
    validate_body_metrics,
)
from app.security import (
    hash_password, verify_password, create_access_token,
    decode_verification_token,
    create_pin_verified_token, decode_pin_verified_token,
)
from app.services.calorie import resolve_calorie_target
from app.services import goal_risk
from app.services.email import send_pin_email
from app.services.doc_upload import _duoi_anh
from app.services.body_metrics import latest_body_metric, upsert_body_metric
from app.services.activity_levels import get_activity_level
from app.services import consent, email_policy, food_preferences as food_pref_service, plan_access, password_reset, food_composition, food_lookup
from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequestIn, request: Request, db: Session = Depends(get_db)):
    return password_reset.send(db, str(payload.email), _client_ip(request), _find_existing_user)


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirmIn, db: Session = Depends(get_db)):
    return password_reset.finish(db, str(payload.email), payload.pin, payload.password, _find_existing_user)


def _find_existing_user(db: Session, email: str) -> User | None:
    """Gmail bỏ qua dấu chấm, nên so theo dạng chuẩn để chặn tạo nhiều tài khoản."""
    normalized_email = str(email).strip().lower()
    if email_policy.is_gmail(normalized_email):
        key = email_policy.canonical(normalized_email).replace(".", "").lower()
        stored = func.lower(func.replace(func.replace(User.email, "@googlemail.com", "@gmail.com"), ".", ""))
        return db.query(User).filter(stored == key).first()  # type: ignore
    return db.query(User).filter(func.lower(User.email) == normalized_email).first()  # type: ignore


def _profile_out(info: UserProfile, metric: BodyMetricHistory | None) -> ProfileOut:
    """Ghép hồ sơ ổn định với số đo cơ thể mới nhất mà không đổi hợp đồng API."""
    data = ProfileOut.model_validate(info).model_dump()
    data.update({
        "height_cm": float(metric.height_cm) if metric and metric.height_cm is not None else None,
        "weight_kg": float(metric.weight_kg) if metric and metric.weight_kg is not None else None,
        "bmi": metric.bmi if metric else None,
    })
    return ProfileOut(**data)


@router.post("/check-email", response_model=EmailAvailabilityOut)
def check_email_availability(payload: EmailAvailabilityIn, db: Session = Depends(get_db)):
    email_str = str(payload.email).strip().lower()
    reason = email_policy.rejection_reason(email_str)
    if reason:
        return EmailAvailabilityOut(available=False, reason="not_allowed", message=reason)
    if _find_existing_user(db, email_str):
        return EmailAvailabilityOut(
            available=False,
            reason="taken",
            message="Email này đã được đăng ký. Hãy dùng email khác hoặc đăng nhập.",
        )
    return EmailAvailabilityOut(available=True)


def _client_ip(request: Request) -> str:
    """IP người gọi. Chỉ tin X-Forwarded-For khi chạy sau reverse proxy tin cậy (TRUST_PROXY_HEADERS)."""
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first[:64]
    return (request.client.host if request.client else "unknown")[:64]


def _minutes_until_slot(db: Session, column, value, now: datetime) -> int:
    """Số phút đến khi lần gửi cũ nhất trong cửa sổ 1 giờ hết hạn."""
    oldest = db.query(func.min(PinSendEvent.created_at)).filter(
        column == value, PinSendEvent.created_at > now - timedelta(hours=1),
    ).scalar()
    if oldest is None:
        return 1
    return max(1, int((oldest + timedelta(hours=1) - now).total_seconds() // 60) + 1)


@router.post("/send-pin")
def send_register_pin(payload: SendPinIn, request: Request, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    ip = _client_ip(request)
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(hours=1)

    # Dọn dữ liệu cũ: nhật ký gửi quá 1 ngày, mã PIN bỏ dở quá 1 giờ (đã qua cả hạn 10 phút lẫn cửa sổ đếm)
    db.query(PinSendEvent).filter(PinSendEvent.created_at < now - timedelta(days=1)).delete()  # type: ignore
    db.query(EmailPin).filter(EmailPin.created_at < window_start).delete()  # type: ignore

    # Giới hạn theo IP trước: chặn một máy gửi mã tới hàng loạt địa chỉ khác nhau
    ip_count = db.query(func.count(PinSendEvent.id)).filter(
        PinSendEvent.ip == ip, PinSendEvent.created_at > window_start,
    ).scalar() or 0
    if ip_count >= settings.PIN_SENDS_PER_IP_PER_HOUR:
        db.commit()
        wait = _minutes_until_slot(db, PinSendEvent.ip, ip, now)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Thiết bị của bạn đã yêu cầu quá nhiều mã PIN. Vui lòng thử lại sau {wait} phút.",
        )

    if _find_existing_user(db, email):
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email đã được sử dụng")

    record = db.query(EmailPin).filter(EmailPin.email == email).first()  # type: ignore
    if record and record.created_at:
        elapsed = (now - record.created_at).total_seconds()
        if elapsed < 60:
            wait_sec = int(60 - elapsed) + 1
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Vui lòng đợi {wait_sec} giây trước khi gửi lại mã PIN.",
            )

    # Giới hạn theo email: mỗi lần gửi lại đặt lại số lần nhập sai, nên phải chặn số lần gửi để không dò được mã
    email_count = db.query(func.count(PinSendEvent.id)).filter(
        PinSendEvent.email == email, PinSendEvent.created_at > window_start,
    ).scalar() or 0
    if email_count >= settings.PIN_SENDS_PER_EMAIL_PER_HOUR:
        db.commit()
        wait = _minutes_until_slot(db, PinSendEvent.email, email, now)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Bạn đã yêu cầu quá nhiều mã PIN cho email này. Vui lòng thử lại sau {wait} phút.",
        )

    pin = f"{secrets.randbelow(1000000):06d}"
    pin_hashed = hash_password(pin)
    expires_at = now + timedelta(minutes=10)

    if record:
        record.pin_hash = pin_hashed
        record.attempts = 0
        record.expires_at = expires_at
        record.created_at = now
    else:
        db.add(EmailPin(email=email, pin_hash=pin_hashed, attempts=0, expires_at=expires_at, created_at=now))
    db.add(PinSendEvent(email=email, ip=ip, created_at=now))

    db.commit()
    send_pin_email(email, pin)
    return {"status": "sent", "expires_in_seconds": 600}


@router.post("/verify-pin", response_model=VerifyPinOut)
def verify_register_pin(payload: VerifyPinIn, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    record = db.query(EmailPin).filter(EmailPin.email == email).first()  # type: ignore
    if not record:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chưa có yêu cầu mã PIN cho email này. Vui lòng gửi lại mã.")

    now = datetime.now(timezone.utc)
    if record.expires_at < now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mã PIN đã hết hạn. Vui lòng gửi lại mã mới.")

    if record.attempts >= 5:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Bạn đã nhập sai quá 5 lần. Vui lòng gửi lại mã PIN mới.")

    if not verify_password(payload.pin, record.pin_hash):
        record.attempts = EmailPin.attempts + 1  # type: ignore[assignment]
        db.commit()
        db.refresh(record)
        remaining = max(0, 5 - record.attempts)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Mã PIN không đúng. Còn {remaining} lần thử.")

    # Mã PIN chỉ dùng một lần: xác thực xong thì xóa, bằng chứng còn lại là pin_token (sống 30 phút)
    db.delete(record)
    db.commit()
    return VerifyPinOut(verified=True, pin_token=create_pin_verified_token(email))


@router.post("/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    # Honeypot: ô ẩn trên form, chỉ bot tự điền. Trả lỗi chung để không lộ cơ chế.
    if payload.honeypot:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Yêu cầu không hợp lệ")
    email = str(payload.email).strip().lower()
    verified_email = decode_pin_verified_token(payload.pin_token) if payload.pin_token else None
    if not verified_email or verified_email != email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email chưa được xác thực bằng mã PIN")
    return _register_account(payload, db)


def _register_account(payload: RegisterIn, db: Session, google_sub: str | None = None):
    email = str(payload.email).strip().lower()
    # Serialize normal and Google registrations by canonical email; DB unique sub covers a concurrent Google signup.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:email))"), {"email": email_policy.canonical(email)})
    if _find_existing_user(db, email) or (google_sub and db.query(User).filter(User.google_sub == google_sub).first()):
        raise HTTPException(409, "ACCOUNT_ALREADY_EXISTS" if google_sub else "Email đã được sử dụng")
    p = payload.profile

    try:
        # 1. users
        user = User(
            email=payload.email,
            password_hash=hash_password(payload.password),
            google_sub=google_sub,
            role="USER",
        )
        db.add(user)
        db.flush()   # lấy user.id mà CHƯA commit

        # 2. user_profile + tính mục tiêu calo
        activity_level = get_activity_level(db, p.activity_level)
        target = resolve_calorie_target(
            gender=p.gender,
            birth_date=p.birth_date,
            height_cm=p.height_cm,
            weight_kg=p.weight_kg,
            activity_multiplier=float(activity_level.calorie_multiplier),
            goal=p.goal,
        )

        info = UserProfile(
            user_id=user.id,
            full_name=payload.full_name,
            gender=p.gender,
            birth_date=p.birth_date,
            activity_level=p.activity_level,
            goal=p.goal,
            daily_calorie_target=target,
            custom_conditions=p.custom_conditions,
            custom_allergens=[item.model_dump() for item in p.custom_allergens],
            food_preferences=list(p.food_preferences),
            food_dislikes=list(p.food_dislikes),
            custom_exercise_preferences=p.custom_exercise_preferences,
            exercise_preferences=list(p.exercise_preferences),
            # Không đồng ý gửi dữ liệu ra AI đám mây → chỉ dùng AI nội bộ
            ai_local_only=not payload.consents.cloud_ai,
            # KHÔNG set bmi - generated column
        )
        db.add(info)
        db.flush()
        db.add(BodyMetricHistory(
            user_id=user.id,
            recorded_at=date.today(),
            height_cm=p.height_cm,
            weight_kg=p.weight_kg,
        ))

        # 3. bệnh nền + dị ứng (nhiều-nhiều)
        for cid in p.condition_ids:
            db.add(UserMedicalCondition(user_id=user.id, condition_id=cid))
        for aid in p.allergen_ids:
            db.add(UserAllergen(user_id=user.id, allergen_id=aid))

        # 4. ghi nhận đồng ý (cùng giao dịch: không có tài khoản nào thiếu bằng chứng đồng ý)
        c = payload.consents
        for ctype, granted in (("TERMS", c.terms), ("HEALTH_DATA", c.health_data), ("CLOUD_AI", c.cloud_ai)):
            consent.record(db, user.id, ctype, granted, source="REGISTER")
        if c.medical_review is not None:
            consent.record(db, user.id, "MEDICAL_REVIEW", c.medical_review, source="REGISTER")
        if c.cloud_ai_medical is not None:
            consent.record(db, user.id, "CLOUD_AI_MEDICAL", c.cloud_ai_medical, source="REGISTER")
        db.flush()
        if plan_access.needs_medical_review(user, db=db):
            plan_access.create_or_update_pending_review(
                db, user, trigger_type="INITIAL", allow_replace_pending=False
            )

        # 5. Xóa mã PIN đã sử dụng
        db.query(EmailPin).filter(EmailPin.email == email).delete()  # type: ignore

        db.commit()

    except IntegrityError:
        db.rollback()
        if google_sub and (_find_existing_user(db, email) or db.query(User).filter(User.google_sub == google_sub).first()):
            raise HTTPException(409, "ACCOUNT_ALREADY_EXISTS")
        raise
    except Exception:
        db.rollback()   # thất bại giữa chừng → không để lại user mồ côi
        raise

    # Email đã được xác thực bằng mã PIN trước khi đăng ký nên không gửi thêm link xác minh.
    return TokenOut(access_token=create_access_token(str(user.id), user.token_version))


@router.get("/verify")
def verify_email(token: str, db: Session = Depends(get_db)):
    user_id = decode_verification_token(token)
    if not user_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Mã xác thực không hợp lệ",
        )
    import uuid
    user = db.query(User).filter(User.id == uuid.UUID(user_id)).first()  # type: ignore
    if not user:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Người dùng không tồn tại")

    return {"status": "verified"}


@router.post("/resend-verification")
def resend_verification():
    return {"status": "already_verified"}


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()  # type: ignore

    # Thông báo chung cho cả 2 trường hợp - tránh lộ email nào đã đăng ký
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email hoặc mật khẩu không đúng")

    # Đăng nhập đơn thiết bị: tăng phiên bản token (atomic trong DB) để token ở thiết bị cũ hết hiệu lực.
    user.token_version = User.token_version + 1  # type: ignore[assignment]
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(str(user.id), user.token_version))


@router.get("/me", response_model=MeOut)
def me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    metric = latest_body_metric(db, user.id)
    profile_out = _profile_out(user.profile, metric) if user.profile else None
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        staff_profile=user.staff_profile,
        role_permission=user.role_permission,
        profile=profile_out,
        avatar=user.avatar,
    )


_ANH_DAI_DIEN_TOI_DA = 150 * 1024


@router.put("/me/avatar")
def update_avatar(payload: AvatarIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Đổi hoặc gỡ ảnh đại diện của chính mình (JPG/PNG/WEBP, đã thu nhỏ ở trình duyệt)."""
    if payload.avatar is not None:
        khop = re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/]+={0,2})", payload.avatar)
        try:
            du_lieu = base64.b64decode(khop.group(1), validate=True) if khop else b""
        except ValueError:
            du_lieu = b""
        # Xét chữ ký file, không tin khai báo trong data URL
        if not _duoi_anh(du_lieu) or len(du_lieu) > _ANH_DAI_DIEN_TOI_DA:
            raise HTTPException(400, "Ảnh đại diện phải là JPG, PNG hoặc WEBP và không quá 150 KB.")
    db.query(User).filter(User.id == user.id).update({User.avatar: payload.avatar})
    db.commit()
    return {"avatar": payload.avatar}


def _mon_cu_the(db: Session, user: User, code: str, da_luu: list[dict]) -> dict | None:
    """Mã trong Bảng thành phần thực phẩm, hoặc "custom:<tên>" cho món người dùng tự nhập (không có số liệu)."""
    if code.startswith("custom:"):
        name = " ".join(unicodedata.normalize("NFC", code[len("custom:"):]).split())
        # Tên này đi vào câu nhắc cho AI nên chỉ nhận chữ, số và vài dấu thường gặp
        if not re.fullmatch(r"[\w ,.()\-]{2,80}", name):
            return None
        code = f"custom:{name.lower()}"
        # Món đã lưu giữ nguyên nguồn cũ, không tra lại
        cu = next((i for i in da_luu if i.get("code") == code), None)
        return cu or {"code": code, "name": name, "book_page": None, **(food_lookup.lookup(user, name) or {})}
    row = food_composition.get(db, code)
    return {"code": row.code, "name": row.name_vi, "book_page": row.book_page} if row else None


@router.put("/me", response_model=MeOut)
def update_me(
    payload: UserProfileUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Cập nhật thông tin cá nhân + hồ sơ sức khỏe của chính mình."""
    # Khóa dòng users FOR UPDATE trước khi đọc/ghi để đồng bộ với job nền sinh lộ trình & duyệt y tế
    user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    db.refresh(user)
    old_hash = plan_access.compute_submitted_hash(db, user)
    info = user.profile
    if info is None:
        info = UserProfile(user_id=user.id)
        db.add(info)
        db.flush()

    if payload.full_name is not None:
        info.full_name = payload.full_name

    selected_activity_level = None
    if payload.activity_level is not None:
        selected_activity_level = get_activity_level(db, payload.activity_level)

    metric = latest_body_metric(db, user.id)
    if payload.height_cm is not None or payload.weight_kg is not None:
        next_height = payload.height_cm if payload.height_cm is not None else (
            float(metric.height_cm) if metric and metric.height_cm is not None else None
        )
        next_weight = payload.weight_kg if payload.weight_kg is not None else (
            float(metric.weight_kg) if metric and metric.weight_kg is not None else None
        )
        if next_height is not None and next_weight is not None:
            validate_body_metrics(float(next_height), float(next_weight))
        metric = upsert_body_metric(
            db,
            user.id,
            height_cm=payload.height_cm,
            weight_kg=payload.weight_kg,
        )

    # Luồng chỉ định y tế (MEDICAL) có quy trình đổi mục tiêu riêng nên không bị khóa ở đây
    if (payload.goal is not None and info.goal is not None and str(payload.goal) != str(info.goal)
            and "MEDICAL" not in (str(payload.goal), str(info.goal))):
        running = db.query(PlanCheckinSeries).filter(
            PlanCheckinSeries.user_id == user.id, PlanCheckinSeries.status == "ACTIVE"  # type: ignore
        ).first()
        if running is not None:
            raise HTTPException(
                409,
                "Đang có lộ trình chạy nên không thể đổi mục tiêu. Hãy hoàn thành hoặc dừng lộ trình hiện tại trước.",
            )

    profile_fields = ["gender", "birth_date", "activity_level", "goal"]
    changed_profile = payload.height_cm is not None or payload.weight_kg is not None
    for field in profile_fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(info, field, val)
            changed_profile = True

    # Cân nặng mong muốn: chỉ áp dụng cho mục tiêu giảm/tăng cân; đổi sang mục tiêu khác thì xóa
    fields_set = payload.model_fields_set
    if "target_weight_kg" in fields_set:
        info.target_weight_kg = payload.target_weight_kg  # type: ignore
    if "goal_weeks" in fields_set:
        info.goal_weeks = payload.goal_weeks  # type: ignore
    if str(info.goal) not in goal_risk.LOSS_GOALS | goal_risk.GAIN_GOALS:
        info.target_weight_kg = None  # type: ignore
        info.goal_weeks = None  # type: ignore
    elif info.target_weight_kg is not None and info.goal_weeks is not None and metric and metric.weight_kg is not None:
        try:
            risk = goal_risk.assess_goal(
                str(info.goal), float(metric.weight_kg), float(info.target_weight_kg), int(info.goal_weeks),
                float(metric.height_cm) if metric.height_cm is not None else None,
            )
        except goal_risk.GoalRiskError as exc:
            raise HTTPException(422, str(exc)) from exc
        if risk["blocked"]:
            raise HTTPException(422, "Mục tiêu cân nặng không an toàn hoặc không khả thi (mức đỏ). " + " ".join(risk["messages"]))

    # Cập nhật bệnh nền + dị ứng nếu có gửi lên
    if payload.condition_ids is not None:
        db.query(UserMedicalCondition).filter(
            UserMedicalCondition.user_id == user.id
        ).delete()
        for cid in payload.condition_ids:
            db.add(UserMedicalCondition(user_id=user.id, condition_id=cid))

    if payload.allergen_ids is not None:
        db.query(UserAllergen).filter(
            UserAllergen.user_id == user.id
        ).delete()
        for aid in payload.allergen_ids:
            db.add(UserAllergen(user_id=user.id, allergen_id=aid))

    if payload.custom_conditions is not None:
        setattr(info, "custom_conditions", payload.custom_conditions)
    if payload.custom_allergens is not None:
        setattr(info, "custom_allergens", [item.model_dump() for item in payload.custom_allergens])

    # Kiểm tra xung đột giữa 'Món thích' và 'Không ăn' trên trạng thái cuối (dưới khóa users FOR UPDATE)
    final_food_prefs = (
        list(payload.food_preferences)
        if payload.food_preferences is not None
        else list(getattr(info, "food_preferences", None) or [])
    )
    final_food_dislikes = (
        list(payload.food_dislikes)
        if payload.food_dislikes is not None
        else list(getattr(info, "food_dislikes", None) or [])
    )
    try:
        food_pref_service.validate_no_pref_dislike_overlap(final_food_prefs, final_food_dislikes)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc

    items: dict[str, list[dict]] = {}
    for field, codes in (("food_favorite_items", payload.food_favorite_codes),
                         ("food_dislike_items", payload.food_dislike_codes)):
        if codes is None:
            items[field] = list(getattr(info, field, None) or [])
            continue
        da_luu = list(getattr(info, field, None) or [])
        rows = [_mon_cu_the(db, user, code, da_luu) for code in codes]
        if any(row is None for row in rows):
            db.rollback()
            raise HTTPException(422, "Tên món không hợp lệ hoặc mã không có trong Bảng thành phần thực phẩm Việt Nam.")
        items[field] = list({r["code"]: r for r in rows}.values())
    if {i["code"] for i in items["food_favorite_items"]} & {i["code"] for i in items["food_dislike_items"]}:
        db.rollback()
        raise HTTPException(422, "Một món không thể vừa yêu thích vừa không ăn.")
    info.food_favorite_items = items["food_favorite_items"]
    info.food_dislike_items = items["food_dislike_items"]

    if payload.food_preferences is not None:
        setattr(info, "food_preferences", list(payload.food_preferences))
    if payload.food_dislikes is not None:
        setattr(info, "food_dislikes", list(payload.food_dislikes))
    if payload.custom_exercise_preferences is not None:
        setattr(info, "custom_exercise_preferences", payload.custom_exercise_preferences)
    if payload.exercise_preferences is not None:
        setattr(info, "exercise_preferences", list(payload.exercise_preferences))
    if payload.ai_local_only is not None and bool(info.ai_local_only) != payload.ai_local_only:
        info.ai_local_only = payload.ai_local_only  # type: ignore
        # Bật "chỉ AI nội bộ" = rút lại đồng ý gửi dữ liệu ra AI đám mây (và ngược lại)
        consent.record(db, user.id, "CLOUD_AI", not payload.ai_local_only, source="PROFILE")

    db.flush()
    db.refresh(info)
    # Thứ tự khóa: users (đã khóa) -> medical_reviews -> medical_nutrition_directives
    plan_access.handle_profile_change(db, user, old_hash)
    if changed_profile and all([
        info.gender, info.birth_date,
        metric and metric.height_cm, metric and metric.weight_kg,
        info.activity_level, info.goal,
    ]):
        info.daily_calorie_target = resolve_calorie_target(  # type: ignore
            gender=str(info.gender),
            birth_date=info.birth_date,  # type: ignore
            height_cm=float(metric.height_cm),  # type: ignore
            weight_kg=float(metric.weight_kg),  # type: ignore
            activity_multiplier=float(
                selected_activity_level.calorie_multiplier
                if selected_activity_level is not None
                else info.activity_level_ref.calorie_multiplier
            ),
            goal=str(info.goal),
            directive=plan_access.valid_active_directive(db, user.id),
        )

    db.commit()
    db.refresh(user)
    db.refresh(info)
    metric = latest_body_metric(db, user.id)

    profile_out = _profile_out(info, metric)
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        staff_profile=user.staff_profile,
        role_permission=user.role_permission,
        profile=profile_out,
        avatar=user.avatar,
    )


@router.get("/consents", response_model=list[ConsentOut])
def my_consents(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Lịch sử đồng ý/rút lại của chính mình, mới nhất trước."""
    return consent.history(db, user.id)


@router.put("/consents", response_model=ConsentOut)
def update_my_consent(
    payload: ConsentUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Cập nhật đồng ý/rút lại cho CLOUD_AI, MEDICAL_REVIEW hoặc CLOUD_AI_MEDICAL."""
    user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    consent.record(db, user.id, payload.consent_type, payload.granted, source=payload.source)
    if payload.consent_type == "CLOUD_AI" and user.profile is not None:
        user.profile.ai_local_only = not payload.granted  # type: ignore[assignment]
    db.commit()
    latest_row = (
        consent.history(db, user.id)[0]
    )
    return latest_row


# Web Google authentication. No automatic linking to existing email/password accounts.
@router.get("/google/challenge")
def google_challenge():
    return google_auth.challenge()


@router.post("/google/start")
def google_start(payload: GoogleStartIn, db: Session = Depends(get_db)):
    try:
        claims = google_auth.verify(payload.credential, payload.challenge)
        # One use per signed browser challenge, even across workers. Expired rows are pruned.
        db.execute(text("DELETE FROM google_auth_nonces WHERE expires_at < now()"))
        claimed = db.execute(text("""INSERT INTO google_auth_nonces(nonce, expires_at)
            VALUES (:nonce, now() + interval '30 minutes') ON CONFLICT DO NOTHING RETURNING nonce"""),
            {"nonce": claims["nonce"]}).scalar_one_or_none()
        db.commit()
        if claimed is None:
            raise HTTPException(400, "GOOGLE_SESSION_EXPIRED")
        linked = db.query(User).filter(User.google_sub == claims["sub"]).first()
        existing = _find_existing_user(db, claims["email"])
        if linked is None and existing:
            if existing.role != "USER" or existing.google_sub:
                raise HTTPException(409, "ACCOUNT_ALREADY_EXISTS")
            nonce = secrets.token_urlsafe(24)
            key = "google-link:" + nonce
            db.add(EmailPin(email=key, pin_hash=hash_password(secrets.token_hex(16)), attempts=0,
                            created_at=datetime.now(timezone.utc),
                            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10)))
            db.commit()
            return {"link_token": google_auth.sign("google_link", {
                "sub": claims["sub"], "email": str(existing.email), "user_id": str(existing.id), "key": key,
            }, 10), "email": str(existing.email)}
        if linked is None:
            if email_policy.rejection_reason(claims["email"]):
                raise HTTPException(400, "GOOGLE_EMAIL_NOT_SUPPORTED")
            return {"registration_token": google_auth.sign("google_register", {
                "sub": claims["sub"], "email": claims["email"]}, 30),
                "email": claims["email"], "full_name": claims["name"]}
        if linked.role != "USER":
            raise HTTPException(403, "GOOGLE_LOGIN_USER_ONLY")
        linked.token_version = User.token_version + 1
        db.commit()
        db.refresh(linked)
        return TokenOut(access_token=create_access_token(str(linked.id), linked.token_version))
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "GOOGLE_DATABASE_UNAVAILABLE") from exc


@router.post("/google/link", response_model=TokenOut)
def google_link(payload: GoogleLinkIn, db: Session = Depends(get_db)):
    claims = google_auth.read(payload.link_token, "google_link")
    record = db.query(EmailPin).filter(EmailPin.email == claims.get("key")).with_for_update().first()
    if record is None or record.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(400, "GOOGLE_SESSION_EXPIRED")
    if record.attempts >= 5:
        raise HTTPException(429, "GOOGLE_LINK_LOCKED")
    user = db.query(User).filter(User.id == claims.get("user_id")).with_for_update().first()
    if user is None or user.role != "USER" or str(user.email) != claims.get("email") or user.google_sub:
        raise HTTPException(409, "ACCOUNT_ALREADY_EXISTS")
    if not verify_password(payload.password, user.password_hash):
        record.attempts += 1
        db.commit()
        raise HTTPException(400, "GOOGLE_LINK_PASSWORD_INVALID")
    user.google_sub = claims["sub"]
    user.token_version = int(user.token_version or 1) + 1
    db.delete(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "ACCOUNT_ALREADY_EXISTS") from exc
    return TokenOut(access_token=create_access_token(str(user.id), user.token_version))


@router.post("/google/complete", response_model=TokenOut, status_code=201)
def google_complete(payload: GoogleCompleteIn, db: Session = Depends(get_db)):
    if not settings.GOOGLE_WEB_CLIENT_ID:
        raise HTTPException(503, "GOOGLE_NOT_CONFIGURED")
    claims = google_auth.read(payload.registration_token, "google_register")
    email, sub = claims.get("email"), claims.get("sub")
    if not email or not sub:
        raise HTTPException(400, "GOOGLE_SESSION_EXPIRED")
    # Reuse exactly the ordinary profile/consent validators and atomic account creation.
    # Random server-only password satisfies the existing NOT NULL password_hash column.
    try:
        ordinary = RegisterIn(email=email, password="Aa1!" + secrets.token_hex(24),
            full_name=payload.full_name, profile=payload.profile, consents=payload.consents,
            honeypot=payload.honeypot)
    except ValidationError:
        raise HTTPException(400, "GOOGLE_PROFILE_INVALID")
    if ordinary.honeypot:
        raise HTTPException(400, "GOOGLE_PROFILE_INVALID")
    return _register_account(ordinary, db, google_sub=sub)
