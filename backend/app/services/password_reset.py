from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import HTTPException
from sqlalchemy import func, text
from app.config import settings
from app.models import EmailPin, PinSendEvent, User
from app.security import hash_password, verify_password
from app.services import email_policy
from app.services.email import send_pin_email


def pin_key(email):
    canonical = email_policy.canonical(str(email).strip().lower())
    return "reset:" + hashlib.sha256(canonical.encode()).hexdigest()


def _lock(db, key):
    # Khóa bền vững giữa các worker, kể cả khi chưa có dòng PIN trong bảng.
    value = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": value})


def send(db, email, ip, find_user):
    now = datetime.now(timezone.utc)
    key = pin_key(email)
    _lock(db, "reset-ip:" + ip)
    _lock(db, key)
    since = now - timedelta(hours=1)
    for column, value, limit in (
        (PinSendEvent.ip, ip, settings.PIN_SENDS_PER_IP_PER_HOUR),
        (PinSendEvent.email, key, settings.PIN_SENDS_PER_EMAIL_PER_HOUR),
    ):
        count = db.query(func.count(PinSendEvent.id)).filter(
            column == value, PinSendEvent.created_at > since,
        ).scalar() or 0
        if count >= limit:
            raise HTTPException(429, "RESET_RATE_LIMIT")
    record = db.query(EmailPin).filter(EmailPin.email == key).with_for_update().first()
    if record and (now - record.created_at).total_seconds() < 60:
        raise HTTPException(429, "RESET_WAIT")
    pin = f"{secrets.randbelow(1000000):06d}"
    hashed = hash_password(pin)
    user = find_user(db, email)
    # Cùng phản hồi cho email có và chưa có tài khoản.
    if record is None:
        record = EmailPin(email=key)
        db.add(record)
    record.pin_hash = hashed
    record.attempts = 0
    record.expires_at = now + timedelta(minutes=10)
    record.created_at = now
    db.add(PinSendEvent(email=key, ip=ip, created_at=now))
    if user:
        try:
            send_pin_email(str(user.email), pin, purpose="reset")
        except RuntimeError as exc:
            db.rollback()
            raise HTTPException(503, "RESET_EMAIL_UNAVAILABLE") from exc
    db.commit()
    return {"status": "sent", "expires_in_seconds": 600, "retry_after_seconds": 60}


def finish(db, email, pin, password, find_user):
    key = pin_key(email)
    _lock(db, key)
    record = db.query(EmailPin).filter(EmailPin.email == key).with_for_update().first()
    now = datetime.now(timezone.utc)
    if record is None or record.expires_at <= now:
        raise HTTPException(400, "RESET_PIN_EXPIRED")
    if record.attempts >= 5:
        raise HTTPException(429, "RESET_PIN_LOCKED")
    if not verify_password(pin, record.pin_hash):
        record.attempts += 1
        db.commit()
        raise HTTPException(400, "RESET_PIN_INVALID")
    user = find_user(db, email)
    if user is None:
        raise HTTPException(400, "RESET_PIN_INVALID")
    # Đọc lại phiên sau khi khóa tài khoản để không mất cập nhật khi đăng nhập đồng thời.
    db.query(User).filter(User.id == user.id).with_for_update().first()
    db.refresh(user)
    user.password_hash = hash_password(password)
    user.token_version = int(user.token_version or 1) + 1
    user.email_verified = True
    db.delete(record)
    db.commit()
    return {"status": "reset"}
