from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.services import google_auth as g


def test_challenge_and_ticket_are_not_access_tokens(monkeypatch):
    from app.security import decode_token
    monkeypatch.setattr(g.settings, "GOOGLE_WEB_CLIENT_ID", "example.apps.googleusercontent.com")
    c = g.challenge()
    assert decode_token(c["challenge"]) is None
    t = g.sign("google_register", {"sub": "123", "email": "a@gmail.com"}, 30)
    assert decode_token(t) is None
    with pytest.raises(HTTPException):
        g.read(t, "google_challenge")


def test_verified_claims_and_nonce(monkeypatch):
    monkeypatch.setattr(g.settings, "GOOGLE_WEB_CLIENT_ID", "example.apps.googleusercontent.com")
    c = g.challenge()
    data = {"sub": "123", "email": "a@gmail.com", "email_verified": True, "nonce": c["nonce"]}
    monkeypatch.setattr(g.id_token, "verify_oauth2_token", lambda *a, **kw: data)
    assert g.verify("token", c["challenge"])["sub"] == "123"
    data["nonce"] = "wrong"
    with pytest.raises(HTTPException):
        g.verify("token", c["challenge"])
    data["nonce"] = c["nonce"]
    data["email_verified"] = False
    with pytest.raises(HTTPException):
        g.verify("token", c["challenge"])


def test_unverified_third_party_email(monkeypatch):
    monkeypatch.setattr(g.settings, "GOOGLE_WEB_CLIENT_ID", "example.apps.googleusercontent.com")
    c = g.challenge()
    monkeypatch.setattr(g.id_token, "verify_oauth2_token", lambda *a, **kw: {"sub": "123", "email": "a@yahoo.com", "email_verified": True, "nonce": c["nonce"]})
    with pytest.raises(HTTPException):
        g.verify("token", c["challenge"])
