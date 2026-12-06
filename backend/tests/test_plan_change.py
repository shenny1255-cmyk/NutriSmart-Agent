from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.services import plan_change as pc


def series(**kw):
    base = dict(status="ACTIVE", change_status=None, target_weight_kg=65, goal="LOSE_WEIGHT",
                started_at=date.today() - timedelta(days=14), goal_weeks=12, planned_end_date=None,
                goal_risk_level="GREEN")
    base.update(kw)
    return SimpleNamespace(**base)


def test_doi_thoi_gian_hop_le_va_duyet():
    s = series()
    risk = pc.evaluate_request(s, 68, 8, False)       # 3 kg / 8 tuần
    assert risk["level"] == "GREEN"
    pc.submit_request(s, 68, 8, risk)
    assert s.change_status == "PENDING"
    with pytest.raises(pc.ChangeError):               # đang chờ duyệt -> không gửi thêm
        pc.evaluate_request(s, 68, 8, False)
    pc.approve(s, "expert", "ok", today=date.today())
    assert s.change_status == "APPROVED" and s.goal_weeks == 2 + 8
    assert s.planned_end_date == date.today() + timedelta(weeks=8) - timedelta(days=1)


def test_muc_do_va_do_bi_chan():
    with pytest.raises(pc.ChangeError, match="Mức đỏ"):
        pc.evaluate_request(series(), 75, 3, True)    # 10 kg / 3 tuần
    with pytest.raises(pc.ChangeError, match="chấp nhận rủi ro"):
        pc.evaluate_request(series(), 70, 8, False)   # 0,625 kg/tuần = vàng


def test_da_dat_muc_tieu_hoac_khong_co_muc_tieu():
    with pytest.raises(pc.ChangeError, match="đã đạt"):
        pc.evaluate_request(series(), 64.5, 8, False)
    with pytest.raises(pc.ChangeError, match="không có cân nặng mục tiêu"):
        pc.evaluate_request(series(target_weight_kg=None), 68, 8, False)


def test_tu_choi_bat_buoc_ly_do():
    s = series(change_status="PENDING")
    with pytest.raises(pc.ChangeError):
        pc.reject(s, "expert", "  ")
    pc.reject(s, "expert", "Thời gian quá ngắn")
    assert s.change_status == "REJECTED"
