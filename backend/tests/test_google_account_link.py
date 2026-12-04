from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.routers import auth
from app.schemas import GoogleStartIn, GoogleLinkIn
from app.security import hash_password, decode_token


class FakeDB:
    def __init__(self, *rows):
        self.rows = list(rows)
        self.added = []
        self.deleted = []
        self.commits = 0

    def query(self, *args):
        return self

    def filter(self, *args):
        return self

    def with_for_update(self, **kwargs):
        return self

    def first(self):
        return self.rows.pop(0) if self.rows else None

    def execute(self, *args, **kwargs):
        return self

    def scalar_one_or_none(self):
        return "nonce"

    def commit(self):
        self.commits += 1

    def refresh(self, row):
        pass

    def add(self, row):
        self.added.append(row)

    def delete(self, row):
        self.deleted.append(row)


def test_new_google_user_can_start_registration_from_login(monkeypatch):
    monkeypatch.setattr(auth.google_auth, "verify", lambda *args: {
        "sub": "google-id", "email": "new@gmail.com", "name": "New User", "nonce": "nonce",
    })
    monkeypatch.setattr(auth, "_find_existing_user", lambda *args: None)
    result = auth.google_start(GoogleStartIn(credential="x", challenge="x", mode="login"), FakeDB(None))
    assert result["registration_token"]
    assert decode_token(result["registration_token"]) is None
    assert result["email"] == "new@gmail.com"


def test_existing_password_account_requires_confirmation(monkeypatch):
    monkeypatch.setattr(auth.google_auth, "verify", lambda *args: {
        "sub": "google-id", "email": "old@gmail.com", "name": "Old User", "nonce": "nonce",
    })
    user = SimpleNamespace(id="user-id", email="old@gmail.com", role="USER", google_sub=None)
    monkeypatch.setattr(auth, "_find_existing_user", lambda *args: user)
    db = FakeDB(None)
    result = auth.google_start(GoogleStartIn(credential="x", challenge="x", mode="login"), db)
    assert result["link_token"]
    assert user.google_sub is None
    assert db.added[0].email.startswith("google-link:")


def test_google_link_checks_password_and_consumes_confirmation():
    key = "google-link:test"
    token = auth.google_auth.sign("google_link", {
        "key": key, "user_id": "user-id", "sub": "google-id", "email": "old@gmail.com",
    }, 10)
    record = SimpleNamespace(attempts=0, expires_at=datetime.now(timezone.utc) + timedelta(minutes=10))
    user = SimpleNamespace(id="user-id", role="USER", email="old@gmail.com", google_sub=None,
                           password_hash=hash_password("OldPass1!"), token_version=3)
    with pytest.raises(HTTPException) as error:
        auth.google_link(GoogleLinkIn(link_token=token, password="wrong"), FakeDB(record, user))
    assert error.value.detail == "GOOGLE_LINK_PASSWORD_INVALID"
    assert record.attempts == 1
    assert user.google_sub is None
    db = FakeDB(record, user)
    result = auth.google_link(GoogleLinkIn(link_token=token, password="OldPass1!"), db)
    assert user.google_sub == "google-id"
    assert user.token_version == 4
    assert db.deleted == [record]
    assert decode_token(result.access_token)["tv"] == 4
    with pytest.raises(HTTPException):
        auth.google_link(GoogleLinkIn(link_token=token, password="OldPass1!"), FakeDB(None))
