"""Không để một request chậm làm nghẽn các request khác.

1. Endpoint đọc ảnh/file không được chạy việc đồng bộ trên event loop.
2. Tìm nguồn y khoa không giữ khóa chung trong lúc gọi mạng.
3. Chat trả kết nối database về pool trong lúc chờ AI (cần Postgres, không gọi model thật).
"""
import asyncio
import inspect
import threading
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import engine
from app.deps import get_current_user
from app.main import app
from app.routers import expert, medical, vision
from app.services import llm, medical_sources, ollama_client
from tests.test_chat_router import _db_up, _register

client = TestClient(app)
needs_db = pytest.mark.skipif(not _db_up(), reason="Postgres chưa chạy")


def _on_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


@pytest.fixture
def fake_user():
    user = SimpleNamespace(id=uuid.uuid4(), role="EXPERT", profile=None, email="expert@example.com")
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


# ---------- 1. Event loop ----------

def test_phan_tich_anh_khong_chay_tren_event_loop(monkeypatch, fake_user):
    seen = []

    def fake_analyze(*_args, **_kwargs):
        seen.append(_on_event_loop())
        raise RuntimeError("dừng sau khi ghi nhận")

    monkeypatch.setattr(vision, "analyze_food_image", fake_analyze)
    monkeypatch.setattr(vision, "_audit_vision", lambda *a, **k: None)
    response = client.post("/api/v1/vision/analyze-meal", files={"file": ("a.jpg", b"123", "image/jpeg")})
    assert response.status_code == 503
    assert seen == [False]


def test_tach_noi_dung_file_khong_chay_tren_event_loop(monkeypatch, fake_user):
    seen = []

    def fake_read(*_args):
        seen.append(_on_event_loop())
        raise expert.LoaiFileKhongHoTro("không hỗ trợ")

    monkeypatch.setattr(expert, "doc_file_bai_viet", fake_read)
    response = client.post("/api/v1/expert/documents/extract", files={"file": ("a.txt", b"abc", "text/plain")})
    assert response.status_code == 400, response.text
    assert seen == [False]


def test_cac_endpoint_tai_file_la_ham_dong_bo():
    for endpoint in (vision.analyze_meal_image, expert.extract_document, expert.upload_article_image,
                     expert.upload_document, medical.upload_document):
        assert not inspect.iscoroutinefunction(endpoint), endpoint.__name__


# ---------- 2. Khóa tìm nguồn y khoa ----------

def test_tim_nguon_cham_khong_chan_cau_hoi_khac(monkeypatch):
    monkeypatch.setattr(medical_sources.settings, "MEDICAL_WEB_SEARCH_ENABLED", True)
    medical_sources._cache.clear()
    release, slow_started, fast_done = threading.Event(), threading.Event(), threading.Event()

    def fake_google(query):
        if query.startswith("diabetes"):
            slow_started.set()
            release.wait(5)
        return [medical_sources.citation(query, "https://www.who.int/x")]

    monkeypatch.setattr(medical_sources, "google_search", fake_google)
    user = SimpleNamespace(profile=SimpleNamespace(ai_local_only=False))
    slow = threading.Thread(target=medical_sources.search_external, args=("diabetes", [], user))
    fast = threading.Thread(target=lambda: (medical_sources.search_external("asthma", [], user), fast_done.set()))
    slow.start()
    assert slow_started.wait(2)
    fast.start()
    try:
        assert fast_done.wait(2), "câu hỏi thứ hai bị chặn bởi câu hỏi đang gọi mạng"
    finally:
        release.set()
        slow.join()
        fast.join()
        medical_sources._cache.clear()


# ---------- 3. Chat không giữ kết nối database khi chờ AI ----------

QUESTION = "Bữa sáng nên ăn gì để giảm cân?"


def _ask(token: str, path: str, message: str = QUESTION):
    return client.post(f"/api/v1/chat/{path}", json={"message": message},
                       headers={"Authorization": f"Bearer {token}"})


@needs_db
def test_chat_tra_ket_noi_truoc_khi_goi_ai(monkeypatch, user_test):
    token = _register(user_test)
    held = []
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(ollama_client, "chat", lambda *a, **k: held.append(engine.pool.checkedout()) or "Yến mạch.")
    response = _ask(token, "messages")
    assert response.status_code == 200, response.text
    assert held == [0]
    history = client.get("/api/v1/chat/messages", headers={"Authorization": f"Bearer {token}"}).json()
    assert [m["role"] for m in history][-2:] == ["user", "assistant"]


@needs_db
def test_chat_stream_tra_ket_noi_truoc_khi_goi_ai(monkeypatch, user_test):
    token = _register(user_test)
    held = []

    def fake_stream(*_args, **_kwargs):
        held.append(engine.pool.checkedout())
        yield "Yến mạch."

    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(ollama_client, "chat_stream", fake_stream)
    response = _ask(token, "stream")
    assert response.status_code == 200, response.text
    assert '"done": true' in response.text and "error" not in response.text
    assert held == [0]
    history = client.get("/api/v1/chat/messages", headers={"Authorization": f"Bearer {token}"}).json()
    assert history[-1]["content"] == "Yến mạch."


@needs_db
def test_chat_ai_dam_may_va_tim_nguon_cung_khong_giu_ket_noi(monkeypatch, user_test):
    token = _register(user_test)
    held = []
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(medical_sources.settings, "MEDICAL_WEB_SEARCH_ENABLED", True)
    medical_sources._cache.clear()
    monkeypatch.setattr(medical_sources, "google_search",
                        lambda q: held.append(("search", engine.pool.checkedout())) or [])
    monkeypatch.setattr(medical_sources, "pubmed_search", lambda q: [])
    monkeypatch.setattr(llm, "_gemini_chat",
                        lambda *a, **k: (held.append(("ai", engine.pool.checkedout())) or ("Nên hỏi bác sĩ.", {})))
    monkeypatch.setattr(llm, "_audit_external_call", lambda **k: None)
    response = _ask(token, "messages", "Người tiểu đường nên ăn gì?")
    assert response.status_code == 200, response.text
    assert held == [("search", 0), ("ai", 0)]
