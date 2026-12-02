"""Màn hình toàn bộ lộ trình: API trả đủ tiến độ mọi Đợt và các Đợt đã chốt của chương trình."""
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.database import SessionLocal

from tests.test_plan_progress import _create_program, _progress_schema_up

pytestmark = pytest.mark.skipif(not _progress_schema_up(), reason="Cần PostgreSQL đã áp dụng migration 27")


def _xoa(db, user):
    db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(user.id)})
    db.commit()
    db.close()


def test_tien_do_ca_chuong_trinh_gom_moi_dot_trong_series():
    from app.models import PlanCheckin, PlanDailyProgress
    from app.services.plan_progress import program_days, save_progress

    db = SessionLocal()
    start = date.today() - timedelta(days=16)
    user, plan, checkin = _create_program(db, started_at=start)
    try:
        # Ngày thuộc Đợt 1 ghi trực tiếp (đợt cũ đã khóa nên không qua save_progress)
        db.add(PlanDailyProgress(
            user_id=user.id, series_id=checkin.series_id, checkin_id=checkin.id, plan_id=plan.id,
            progress_date=start, template_day_index=0,
            checked_items=["meal:0", "meal:1", "meal:2", "exercise"], status="COMPLETED",
        ))
        db.commit()

        days = program_days(db, user, checkin.series_id)
        assert days[0]["progress_date"] == start
        assert days[0]["count"] == 4 and days[0]["status"] == "COMPLETED"

        # Không lẫn tiến độ của người khác hay chương trình khác
        other, _, other_checkin = _create_program(db)
        try:
            assert program_days(db, user, other_checkin.series_id) == []
        finally:
            db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": str(other.id)})
            db.commit()
    finally:
        _xoa(db, user)


def test_api_lo_trinh_tra_ve_tong_quan_chuong_trinh():
    from fastapi.testclient import TestClient
    from app.deps import get_current_user
    from app.main import app

    db = SessionLocal()
    user, plan, checkin = _create_program(db)
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        res = TestClient(app).get("/api/v1/plans/active")
        assert res.status_code == 200
        body = res.json()
        assert body["program_days"] == []
        assert [c["period_number"] for c in body["program_checkins"]] == [1]
        assert body["program"]["total_periods"] == 2
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        _xoa(db, user)
