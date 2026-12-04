"""Google web authentication: Google claims verified server-side, no health data sent."""
from datetime import datetime, timedelta, timezone
import secrets
from fastapi import HTTPException
from jose import jwt, JWTError
from google.oauth2 import id_token
from google.auth.transport import requests
from google.auth.exceptions import GoogleAuthError
from app.config import settings


def sign(purpose, claims, minutes):
    return jwt.encode({**claims, "purpose": purpose,
                       "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)},
                      settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def read(token, purpose):
    try:
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if claims.get("purpose") != purpose or not claims.get("exp"):
            raise ValueError()
        return claims
    except (JWTError, ValueError):
        raise HTTPException(400, "GOOGLE_SESSION_EXPIRED")


def challenge():
    if not settings.GOOGLE_WEB_CLIENT_ID:
        raise HTTPException(503, "GOOGLE_NOT_CONFIGURED")
    nonce = secrets.token_urlsafe(32)
    return {"nonce": nonce, "challenge": sign("google_challenge", {"nonce": nonce}, 15),
            "client_id": settings.GOOGLE_WEB_CLIENT_ID}


class TimedRequest(requests.Request):
    def __call__(self, *args, **kwargs):
        kwargs["timeout"] = 10
        return super().__call__(*args, **kwargs)


def verify(credential, challenge_token):
    if not settings.GOOGLE_WEB_CLIENT_ID:
        raise HTTPException(503, "GOOGLE_NOT_CONFIGURED")
    expected = read(challenge_token, "google_challenge")
    try:
        info = id_token.verify_oauth2_token(credential, TimedRequest(), settings.GOOGLE_WEB_CLIENT_ID)
    except (ValueError, GoogleAuthError):
        raise HTTPException(400, "GOOGLE_INVALID_CREDENTIAL")
    email = str(info.get("email") or "").strip().lower()
    sub = str(info.get("sub") or "")
    if (info.get("email_verified") is not True or not email or len(email) > 255
            or not sub or len(sub) > 255 or info.get("nonce") != expected.get("nonce")):
        raise HTTPException(400, "GOOGLE_INVALID_CREDENTIAL")
    # Google is authoritative for Gmail and verified Workspace domains only.
    if not (email.endswith("@gmail.com") or email.endswith("@googlemail.com") or info.get("hd")):
        raise HTTPException(400, "GOOGLE_EMAIL_NOT_SUPPORTED")
    return {"email": email, "sub": sub, "name": str(info.get("name") or "")[:100],
            "nonce": expected["nonce"]}
