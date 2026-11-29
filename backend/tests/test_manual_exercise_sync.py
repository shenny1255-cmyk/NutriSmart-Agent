"""Buổi tập tự ghi trong Nhật ký phải đồng bộ sang mục vận động của Lộ trình (giống bữa ăn).

Quy tắc: chỉ tick khi tổng kcal buổi tập trong ngày đủ kcal bài tập lộ trình; tick nhờ Nhật ký thì
liên kết chính các buổi tập đó (không tạo thêm log PLAN gây cộng trùng kcal); xóa bớt mà không còn
đủ thì bỏ tick; mục người dùng tự tick tay trong Lộ trình không bị đụng tới.
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.database import SessionLocal

from tests.test_plan_progress import _create_program, _progress_schema_up

VN = timezone(timedelta(hours=7))
pytestmark = pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL đã áp dụng migration 27")


def _bai_tap_manh(db):
    from app.models import Exercise
    # MET cao để vài chục phút đã vượt 180 kcal của bài tập mặc định trong lộ trình test
    return db.query(Exercise).order_by(Exercise.met_value.desc()).first()  # type: ignore


def _ghi(db, user, exercise_id, phut):
    from app.routers.tracking import them_van_dong
    from app.schemas import ManualActivityIn
    return them_van_dong(db, user, ManualActivityIn(
        exercise_id=exercise_id, duration_min=phut, started_at=datetime.now(VN)))


def _hom_nay(db, user, checkin):
    from app.services.plan_progress import list_progress
    return next((r for r in list_progress(db, user, checkin) if r["progress_date"] == date.today()), None)


def _xoa(db, user):
    db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(user.id)})
    db.commit()
    db.close()


def test_chua_du_kcal_thi_chua_tick_va_bao_con_thieu():
    db = SessionLocal()
    user, _, checkin = _create_program(db)
    try:
        ex = _bai_tap_manh(db)
        res = _ghi(db, user, ex.id, 5)
        assert res.plan_synced is False
        assert res.plan_remaining_kcal is not None and res.plan_remaining_kcal > 0
        row = _hom_nay(db, user, checkin)
        assert row is None or "exercise" not in row["checked_items"]
    finally:
        _xoa(db, user)


def test_du_kcal_thi_tu_tick_va_khong_cong_trung_kcal():
    from app.models import ActivityLog

    db = SessionLocal()
    user, _, checkin = _create_program(db)
    try:
        ex = _bai_tap_manh(db)
        _ghi(db, user, ex.id, 10)            # chưa đủ 180 kcal
        res = _ghi(db, user, ex.id, 10)      # cộng dồn trong ngày → đủ
        assert res.plan_synced is True
        assert res.plan_remaining_kcal == 0

        row = _hom_nay(db, user, checkin)
        assert "exercise" in row["checked_items"]
        assert "exercise" in row["diary_items"]      # Lộ trình biết mục này tick nhờ Nhật ký

        # Không sinh log PLAN bù kcal: kcal đốt trong ngày chỉ là các buổi tự ghi
        assert db.query(ActivityLog).filter(
            ActivityLog.user_id == user.id, ActivityLog.source_type == "PLAN",  # type: ignore[arg-type]
        ).count() == 0
        linked = db.query(ActivityLog).filter(
            ActivityLog.user_id == user.id, ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
        ).count()
        assert linked == 2
    finally:
        _xoa(db, user)


def test_xoa_buoi_tap_khong_con_du_thi_bo_tick_va_go_lien_ket():
    from app.models import ActivityLog
    from app.routers.tracking import xoa_van_dong

    db = SessionLocal()
    user, _, checkin = _create_program(db)
    try:
        ex = _bai_tap_manh(db)
        first = _ghi(db, user, ex.id, 10)
        _ghi(db, user, ex.id, 10)
        assert "exercise" in _hom_nay(db, user, checkin)["checked_items"]

        xoa_van_dong(db, user, first.id)
        row = _hom_nay(db, user, checkin)
        assert "exercise" not in row["checked_items"]
        assert db.query(ActivityLog).filter(
            ActivityLog.user_id == user.id, ActivityLog.source_item_key == "exercise",  # type: ignore[arg-type]
        ).count() == 0
    finally:
        _xoa(db, user)


def test_xoa_mot_buoi_ma_cac_buoi_con_lai_van_du_thi_giu_tick():
    from app.routers.tracking import xoa_van_dong

    db = SessionLocal()
    user, _, checkin = _create_program(db)
    try:
        ex = _bai_tap_manh(db)
        short = _ghi(db, user, ex.id, 5)
        _ghi(db, user, ex.id, 30)            # riêng buổi này đã đủ
        xoa_van_dong(db, user, short.id)
        assert "exercise" in _hom_nay(db, user, checkin)["checked_items"]
    finally:
        _xoa(db, user)


def test_tick_tay_trong_lo_trinh_khong_bi_buoi_tap_ngan_go_mat():
    from app.services.plan_progress import save_progress

    db = SessionLocal()
    user, plan, checkin = _create_program(db)
    try:
        save_progress(db, user, plan.id, date.today(), ["exercise"], today=date.today())
        db.commit()
        ex = _bai_tap_manh(db)
        res = _ghi(db, user, ex.id, 5)       # buổi ngắn, không đủ kcal
        assert res.plan_synced is True        # mục vận động vẫn đang tick (do người dùng tick tay)
        assert "exercise" in _hom_nay(db, user, checkin)["checked_items"]
    finally:
        _xoa(db, user)


def test_khong_co_lo_trinh_thi_ghi_binh_thuong():
    from app.models import BodyMetricHistory, User, UserProfile
    import uuid

    db = SessionLocal()
    user = User(email=f"nolan-{uuid.uuid4().hex[:8]}@test.local", password_hash="x", role="USER")
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, full_name="Không lộ trình", gender="MALE",
                       birth_date=date(2000, 1, 1), activity_level=3, goal="MAINTAIN"))
    db.add(BodyMetricHistory(user_id=user.id, height_cm=170, weight_kg=70))
    db.commit()
    try:
        res = _ghi(db, user, _bai_tap_manh(db).id, 20)
        assert res.plan_synced is False and res.plan_remaining_kcal is None
    finally:
        _xoa(db, user)
