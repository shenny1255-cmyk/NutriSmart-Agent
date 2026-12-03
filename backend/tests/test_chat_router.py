"""Integration test cho /chat/messages.

Cần Postgres đang chạy (docker compose up -d). Nếu chưa có DB, cả file được skip.
ollama_client.chat được monkeypatch nên KHÔNG gọi model thật.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database import engine
from app.services import ollama_client


def _db_up() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _db_up(), reason="Postgres chưa chạy - bỏ qua (docker compose up -d để chạy)"
)

client = TestClient(app)


def _register(user_test) -> str:
    """Đăng ký user mới, trả về access token."""
    country_code = "VN"

    email = f"chat_{uuid.uuid4().hex[:10]}@example.com"
    payload = {
        "email": email,
        "password": "Nutri#Smart2026",
        "full_name": "Người Dùng Thử",
        "country_code": country_code,
        "consents": {"terms": True, "health_data": True, "cloud_ai": True},
        "profile": {
            "gender": "MALE", "birth_date": "1996-01-01",
            "height_cm": 175, "weight_kg": 82, "activity_level": 3,
            "goal": "LOSE_WEIGHT", "condition_ids": [], "allergen_ids": [],
        },
    }
    from app.security import create_pin_verified_token
    payload["pin_token"] = create_pin_verified_token(email)
    r = client.post("/api/v1/auth/register", json=payload)
    assert r.status_code == 201, r.text
    user_test.append(email)
    return r.json()["access_token"]


def test_send_message_persists_user_and_assistant(monkeypatch, user_test):
    monkeypatch.setattr(ollama_client, "chat",
                        lambda messages, **kw: "Câu trả lời thử nghiệm")
    headers = {"Authorization": f"Bearer {_register(user_test)}"}

    r = client.post("/api/v1/chat/messages",
                    json={"message": "Xin chào trợ lý"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["reply"] == "Câu trả lời thử nghiệm"

    history = client.get("/api/v1/chat/messages", headers=headers).json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "Xin chào trợ lý"


def test_ollama_failure_returns_503_but_keeps_user_message(monkeypatch, user_test):
    def boom(messages, **kw):
        raise ollama_client.OllamaError("server down")

    monkeypatch.setattr(ollama_client, "chat", boom)
    headers = {"Authorization": f"Bearer {_register(user_test)}"}

    # Câu phải đúng chủ đề, nếu không topic_guard trả lời từ chối trước khi tới LLM
    r = client.post("/api/v1/chat/messages",
                    json={"message": "Tối nay nên ăn gì khi AI lỗi?"}, headers=headers)
    assert r.status_code == 503

    history = client.get("/api/v1/chat/messages", headers=headers).json()
    assert [m["role"] for m in history] == ["user"]
    assert history[0]["content"] == "Tối nay nên ăn gì khi AI lỗi?"


def test_reply_kem_canh_bao_guardrail(monkeypatch, user_test):
    # Không có trích dẫn RAG → Warning Engine gắn cảnh báo NO_GROUNDING
    from app.services import retrieval
    monkeypatch.setattr(ollama_client, "chat", lambda messages, **kw: "Uống đủ nước nhé.")
    monkeypatch.setattr(retrieval, "search_chunks", lambda db, q, k=5: [])
    headers = {"Authorization": f"Bearer {_register(user_test)}"}

    r = client.post("/api/v1/chat/messages", json={"message": "Nên uống bao nhiêu nước?"},
                    headers=headers)
    assert r.status_code == 200, r.text
    assert [w["code"] for w in r.json()["warnings"]] == ["NO_GROUNDING"]


def test_stream_gui_canh_bao_di_ung_trong_su_kien_done(monkeypatch, user_test):
    # Stream: guardrail chạy trên toàn bộ câu trả lời rồi gửi kèm sự kiện `done`
    import json
    from app.services import retrieval
    monkeypatch.setattr(ollama_client, "chat_stream",
                        lambda messages, **kw: iter(["Bạn thử ", "gỏi cuốn chấm ", "tương đậu phộng nhé."]))
    monkeypatch.setattr(retrieval, "search_chunks", lambda db, q, k=5: [])
    from app.security import create_pin_verified_token
    email = f"chat_{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": "Nutri#Smart2026", "full_name": "Người Dùng Thử",
        "country_code": "VN",
        "pin_token": create_pin_verified_token(email),
        "consents": {"terms": True, "health_data": True, "cloud_ai": True},
        "profile": {
            "gender": "FEMALE", "birth_date": "1998-01-01",
            "height_cm": 160, "weight_kg": 55, "activity_level": 3,
            "goal": "MAINTAIN", "condition_ids": [], "allergen_ids": [],
            "custom_allergens": [{"name": "Đậu phộng", "severity": "SEVERE"}],
        },
    })
    assert r.status_code == 201, r.text
    user_test.append(email)
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = client.post("/api/v1/chat/stream", json={"message": "Gợi ý món ăn nhẹ"}, headers=headers)
    assert r.status_code == 200, r.text
    events = [json.loads(line[len("data: "):]) for line in r.text.splitlines() if line.startswith("data: ")]
    done = next(e for e in events if e.get("done"))
    codes = [w["code"] for w in done["warnings"]]
    assert "ALLERGEN" in codes
    assert "NO_GROUNDING" in codes


def test_stream_ollama_connect_error_khong_lo_errno_111(monkeypatch, user_test):
    import json
    import httpx
    from app.config import settings

    def fake_stream(*args, **kwargs):
        raise httpx.ConnectError("[Errno 111] Connection refused")

    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr("app.services.ollama_client.httpx.stream", fake_stream)
    headers = {"Authorization": f"Bearer {_register(user_test)}"}

    r = client.post("/api/v1/chat/stream", json={"message": "Tối nay nên ăn gì?"}, headers=headers)
    assert r.status_code == 200
    events = [json.loads(line[len("data: "):]) for line in r.text.splitlines() if line.startswith("data: ")]
    err_event = next(e for e in events if "error" in e)
    assert "Errno 111" not in err_event["error"]
    assert "Connection refused" not in err_event["error"]
    assert "tạm thời không phản hồi được" in err_event["error"]


def test_non_stream_gemini_loi_403_khong_lo_thong_tin_nhay_cam(monkeypatch, user_test):
    from app.config import settings
    from app.services import llm

    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_FALLBACK_LOCAL", False)
    monkeypatch.setattr(llm, "_audit_external_call", lambda **kw: None)

    def fake_gemini_chat(*args, **kwargs):
        raise llm.LLMError("Không gọi được Gemini: 403 PERMISSION_DENIED 'API key not valid' googleapis.com")

    monkeypatch.setattr(llm, "_gemini_chat", fake_gemini_chat)
    headers = {"Authorization": f"Bearer {_register(user_test)}"}

    r = client.post("/api/v1/chat/messages", json={"message": "Tối nay nên ăn gì?"}, headers=headers)
    assert r.status_code == 503
    detail = r.json()["detail"]
    for secret in ("403", "API key", "GEMINI_API_KEY", "googleapis", "PERMISSION_DENIED"):
        assert secret not in detail
    assert "tạm thời không phản hồi được" in detail


def test_stream_gemini_loi_403_khong_lo_thong_tin_nhay_cam(monkeypatch, user_test):
    import json
    from app.config import settings
    from app.services import llm

    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_FALLBACK_LOCAL", False)
    monkeypatch.setattr(llm, "_audit_external_call", lambda **kw: None)

    def fake_gemini_stream(*args, **kwargs):
        raise llm.LLMError("Không gọi được Gemini stream: 403 PERMISSION_DENIED 'API key not valid' googleapis.com")

    monkeypatch.setattr(llm, "_gemini_stream", fake_gemini_stream)
    headers = {"Authorization": f"Bearer {_register(user_test)}"}

    r = client.post("/api/v1/chat/stream", json={"message": "Tối nay nên ăn gì?"}, headers=headers)
    assert r.status_code == 200
    events = [json.loads(line[len("data: "):]) for line in r.text.splitlines() if line.startswith("data: ")]
    err_event = next(e for e in events if "error" in e)
    for secret in ("403", "API key", "GEMINI_API_KEY", "googleapis", "PERMISSION_DENIED"):
        assert secret not in err_event["error"]
    assert "tạm thời không phản hồi được" in err_event["error"]
