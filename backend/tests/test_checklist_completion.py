"""Hồi quy cho lịch duyệt và phân quyền kiểm duyệt."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.deps import enforce_admin_scope
from app.services import plan_change


def test_admin_duoc_duyet_noi_dung_nhung_khong_duyet_lo_trinh():
    enforce_admin_scope('ADMIN', 'PATCH', '/api/v1/expert/documents/abc/review')
    enforce_admin_scope('ADMIN', 'PATCH', '/api/v1/expert/chat-flags/abc/resolve')
    enforce_admin_scope('ADMIN', 'DELETE', '/api/v1/admin/users/abc')
    with pytest.raises(HTTPException):
        enforce_admin_scope('ADMIN', 'POST', '/api/v1/expert/plan-reviews/abc/approve')


def test_chia_lai_lich_giu_nguyen_ky_da_chot():
    from app.services.program_schedule import resize_remaining_periods
    lengths = resize_remaining_periods([14, 14, 14, 14], 1, 20, 35)
    assert lengths[0] == 14
    assert sum(lengths) == 55
    assert lengths[1] >= 7
    assert all(7 <= n <= 30 for n in lengths[2:])


def test_khong_duyet_doi_thoi_gian_chuong_trinh_da_ket_thuc():
    series = SimpleNamespace(change_status='PENDING', status='COMPLETED')
    with pytest.raises(plan_change.ChangeError):
        plan_change.approve(series, 'expert', None)


def test_nguyen_lieu_tinh_lai_tu_nguon_khong_nhan_so_client():
    from app.services.diary_ingredients import calculate
    rows, totals = calculate([{'name': 'cơm trắng', 'grams': 100}, {'name': 'trứng gà', 'grams': 50}])
    assert totals['energy_kcal'] > 130
    assert totals['protein_g'] > 0
    assert len(rows) == 2
    _, half = calculate([{'name': 'cơm trắng', 'grams': 50}])
    _, full = calculate([{'name': 'cơm trắng', 'grams': 100}])
    assert half['energy_kcal'] == pytest.approx(full['energy_kcal'] / 2, abs=.01)
    with pytest.raises(ValueError):
        calculate([{'name': 'nguyên liệu không biết', 'grams': 100}])


def test_nguon_phu_het_danh_muc_benh_va_muc_tieu():
    from app.services.source_library import SOURCES
    covered = {topic for row in SOURCES.values() for topic in row['topics']}
    assert set(['MAINTAIN', 'MEDICAL', 'GAIN_WEIGHT', 'GAIN_MUSCLE', 'LOSE_WEIGHT',
                'Đái tháo đường típ 2', 'Tăng huyết áp', 'Rối loạn lipid máu', 'Hen phế quản',
                'Bệnh gout', 'Trào ngược dạ dày thực quản', 'Gan nhiễm mỡ', 'Suy giáp', 'Cường giáp',
                'Bệnh thận mạn', 'Bệnh phổi tắc nghẽn mạn tính', 'Bệnh mạch vành', 'Thiếu máu',
                'Béo phì', 'Rối loạn lo âu']) <= covered
