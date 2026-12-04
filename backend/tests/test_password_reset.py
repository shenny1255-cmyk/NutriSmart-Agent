from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.services import password_reset as reset
from app.security import hash_password, verify_password


class FakeDB:
    def __init__(self, record):
        self.record = record
        self.deleted = []
        self.commits = 0

    def query(self, *args):
        return self

    def filter(self, *args):
        return self

    def with_for_update(self, **kwargs):
        return self

    def first(self):
        return self.record

    def delete(self, record):
        self.deleted.append(record)
        self.record = None

    def commit(self):
        self.commits += 1

    def execute(self, *args, **kwargs):
        pass

    def refresh(self, user):
        pass


def pin_record(**changes):
    return SimpleNamespace(pin_hash=hash_password("012345"), attempts=0,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10), **changes)


def test_reset_consumes_pin_and_invalidates_sessions():
    db = FakeDB(pin_record())
    user = SimpleNamespace(id="user", password_hash=hash_password("OldValid1!"), token_version=7, email_verified=False)
    reset.finish(db, "a@gmail.com", "012345", "NewValid2!", lambda *args: user)
    assert verify_password("NewValid2!", user.password_hash)
    assert user.token_version == 8
    assert user.email_verified is True
    assert db.record is None
    with pytest.raises(HTTPException):
        reset.finish(db, "a@gmail.com", "012345", "OtherValid3!", lambda *args: user)


def test_wrong_and_expired_codes_do_not_change_password():
    db = FakeDB(pin_record())
    user = SimpleNamespace(password_hash=hash_password("OldValid1!"), token_version=1)
    with pytest.raises(HTTPException):
        reset.finish(db, "a@gmail.com", "111111", "NewValid2!", lambda *args: user)
    assert db.record.attempts == 1
    assert db.commits == 1
    assert verify_password("OldValid1!", user.password_hash)
    db.record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(HTTPException):
        reset.finish(db, "a@gmail.com", "012345", "NewValid2!", lambda *args: user)
    assert user.token_version == 1


def test_registration_pin_is_separate_and_max_attempts_apply():
    assert reset.pin_key("a@gmail.com") != "a@gmail.com"
    assert reset.pin_key("A.B@gmail.com") == reset.pin_key("ab@gmail.com")
    db = FakeDB(pin_record())
    db.record.attempts = 5
    with pytest.raises(HTTPException) as error:
        reset.finish(db, "a@gmail.com", "012345", "NewValid2!", lambda *args: None)
    assert error.value.status_code == 429


def test_send_reuses_mail_service_and_has_cooldown(monkeypatch):
    class SendDB(FakeDB):
        def scalar(self):
            return 0

        def add(self, item):
            if hasattr(item, "pin_hash"):
                self.record = item

    db = SendDB(None)
    delivered = []
    monkeypatch.setattr(reset, "send_pin_email", lambda *args, **kwargs: delivered.append((args, kwargs)))
    user = SimpleNamespace(email="registered@gmail.com")
    result = reset.send(db, user.email, "127.0.0.1", lambda *args: user)
    assert result["expires_in_seconds"] == 600
    assert delivered[0][1] == {"purpose": "reset"}
    assert len(delivered[0][0][1]) == 6
    assert verify_password(delivered[0][0][1], db.record.pin_hash)
    with pytest.raises(HTTPException) as error:
        reset.send(db, user.email, "127.0.0.1", lambda *args: user)
    assert error.value.detail == "RESET_WAIT"
    unknown = reset.send(SendDB(None), "unknown@gmail.com", "127.0.0.1", lambda *args: None)
    assert unknown == result
    assert len(delivered) == 1
