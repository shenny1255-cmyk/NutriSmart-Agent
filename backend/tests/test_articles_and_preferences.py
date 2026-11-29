"""Đọc bài viết trong app + sở thích luyện tập lúc đăng ký."""
import uuid
from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.schemas import ProfileIn, UserProfileUpdateIn
from app.services.plan_generator import build_prompt


def _db_up() -> bool:
    try:
        with engine.connect() as c:
            return bool(c.execute(text("SELECT to_regclass('documents')")).scalar())
    except Exception:
        return False


# ---------- Sở thích luyện tập ----------

def _profile(**extra):
    return dict(gender="MALE", birth_date="1996-01-01", height_cm=175, weight_kg=72,
                activity_level=3, goal="MAINTAIN", **extra)


def test_so_thich_luyen_tap_mac_dinh_rong_va_bo_trung():
    assert ProfileIn(**_profile()).exercise_preferences == []
    p = ProfileIn(**_profile(exercise_preferences=["YOGA", "SWIMMING", "YOGA"]))
    assert p.exercise_preferences == ["YOGA", "SWIMMING"]


def test_so_thich_luyen_tap_tu_choi_ma_la():
    with pytest.raises(ValidationError):
        ProfileIn(**_profile(exercise_preferences=["BUNGEE"]))


def test_cap_nhat_ho_so_khong_gui_so_thich_thi_giu_nguyen():
    assert UserProfileUpdateIn().exercise_preferences is None
    assert UserProfileUpdateIn(exercise_preferences=[]).exercise_preferences == []


def test_prompt_lo_trinh_uu_tien_mon_nguoi_dung_thich():
    prompt = build_prompt({"conditions": [], "allergens": [],
                           "exercise_preferences": ["Bơi lội", "Yoga, giãn cơ"]}, 2000)
    assert "Sở thích luyện tập: Bơi lội, Yoga, giãn cơ" in prompt
    assert "ƯU TIÊN các môn người dùng thích" in prompt


def test_prompt_khong_co_so_thich_thi_khong_ep_mon():
    prompt = build_prompt({"conditions": [], "allergens": []}, 2000)
    assert "Sở thích luyện tập: chưa chọn" in prompt
    assert "ƯU TIÊN các môn" not in prompt


@pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")
def test_so_thich_luu_vao_ho_so_va_toi_duoc_ngu_canh_ai():
    from app.models import User, UserProfile
    from app.services.nutrition_context import gather_context

    db = SessionLocal()
    user = User(email=f"pref-{uuid.uuid4().hex[:8]}@test.local", password_hash="x", role="USER")
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, full_name="An", gender="MALE", birth_date=date(2000, 1, 1),
                       activity_level=3, goal="MAINTAIN", exercise_preferences=["RUNNING", "GYM"]))
    db.commit()
    try:
        db.refresh(user)
        ctx = gather_context(db, user)
        assert ctx["profile"]["exercise_preferences"] == ["Chạy bộ", "Gym, tập tạ"]
    finally:
        db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(user.id)})
        db.commit()
        db.close()


# ---------- Đọc bài viết ----------

@pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")
def test_route_chi_tiet_khong_nuot_mat_route_danh_muc():
    # Đặt "/{article_id}" trước "/categories" thì "categories" bị hiểu là id và trả 422
    from fastapi.testclient import TestClient
    from app.deps import get_current_user
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: object()
    try:
        client = TestClient(app)
        assert client.get("/api/v1/articles/categories").status_code == 200
        assert client.get(f"/api/v1/articles/{uuid.uuid4()}").status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL")
def test_doc_duoc_bai_da_duyet_ke_ca_tai_lieu_upload_khong_co_link():
    from app.models import Document
    from app.routers.articles import article_detail

    db = SessionLocal()
    approved = Document(id=uuid.uuid4(), title="Ăn gì khi bị tiểu đường", source_name="Tài liệu upload",
                        raw_text="## Nguyên tắc\n\nHạn chế đường.\n\n- Ăn nhiều rau", status="APPROVED",
                        approved_at=datetime.now(timezone.utc))
    pending = Document(id=uuid.uuid4(), title="Bản nháp",
                       raw_text="Chưa duyệt", status="PENDING")
    db.add_all([approved, pending])
    db.commit()
    try:
        out = article_detail(approved.id, db, None)  # type: ignore[arg-type]
        assert out.title == "Ăn gì khi bị tiểu đường"
        assert out.content.startswith("## Nguyên tắc") and "Ăn nhiều rau" in out.content
        assert out.source_url is None

        with pytest.raises(HTTPException) as err:
            article_detail(pending.id, db, None)  # type: ignore[arg-type]
        assert err.value.status_code == 404
    finally:
        db.execute(text("DELETE FROM documents WHERE id IN (:a, :b)"),
                   {"a": str(approved.id), "b": str(pending.id)})
        db.commit()
        db.close()


def test_doan_gioi_thieu_bo_ky_hieu_markdown():
    from app.routers.articles import make_excerpt
    raw = "## Vì sao cần giảm muối\n\nĂn mặn làm **huyết áp tăng**.\n\n- Rau xanh\n1. Cá"
    assert make_excerpt(raw) == "Vì sao cần giảm muối Ăn mặn làm huyết áp tăng. Rau xanh Cá"
