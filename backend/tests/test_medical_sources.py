"""Unit tests: no live network or database required."""
from types import SimpleNamespace
from app.services import medical_sources as m


def test_public_queries_are_fixed_and_multilingual():
    assert m.public_query("Tôi Nguyễn Văn A, 123456, bị tiểu đường nên ăn gì?") == "diabetes nutrition diet"
    assert m.public_query("What diet is good for diabetes?") == "diabetes nutrition diet"
    assert m.public_query("糖尿病饮食") == "diabetes nutrition diet"
    assert m.public_query("bệnh hiếm không rõ") is None


def test_allowlist():
    assert m.safe_url("https://www.who.int/news-room/fact-sheets/detail/diabetes", official=True)
    assert not m.safe_url("https://who.int.evil.test/diabetes", official=True)
    assert not m.safe_url("https://who.int@evil.test/diabetes", official=True)
    assert not m.safe_url("javascript:alert(1)", official=True)
    assert not m.related("Treatment of asthma", "diabetes nutrition diet")


def test_internal_preferred_and_privacy(monkeypatch):
    monkeypatch.setattr(m.settings, "MEDICAL_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(m, "google_search", lambda q: (_ for _ in ()).throw(AssertionError("unexpected external call")))
    user = SimpleNamespace(profile=SimpleNamespace(ai_local_only=False))
    assert m.search_external("diabetes", [SimpleNamespace(source_url="https://www.who.int/diabetes")], user) == []
    user.profile.ai_local_only = True
    assert m.search_external("diabetes", [], user) == []


def test_google_fallback(monkeypatch):
    monkeypatch.setattr(m.settings, "MEDICAL_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(m.settings, "MEDICAL_PUBMED_FALLBACK", True)
    m._cache.clear()
    called = []
    monkeypatch.setattr(m, "google_search", lambda q: called.append(("google", q)) or [])
    monkeypatch.setattr(m, "pubmed_search", lambda q: called.append(("pubmed", q)) or [m.citation("Diabetes review", "https://pubmed.ncbi.nlm.nih.gov/123/")])
    user = SimpleNamespace(profile=SimpleNamespace(ai_local_only=False))
    result = m.search_external("diabetes diet", [], user)
    assert called == [("google", "diabetes nutrition diet"), ("pubmed", "diabetes nutrition diet")]
    assert result[0]["source_type"] == "EXTERNAL"
    m._cache.clear()
