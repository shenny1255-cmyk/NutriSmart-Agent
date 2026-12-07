"""Cân nặng mong muốn trong hồ sơ: lưu được, xóa khi đổi mục tiêu, chặn mức đỏ (kiểm thử trên DB riêng)."""
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.database import SessionLocal
from app.models import User
from app.security import create_access_token

pytestmark = pytest.mark.skipif(os.getenv('MEDICAL_TEST_ISOLATED') != '1', reason='Cần DB kiểm thử riêng')
client = TestClient(app)


@pytest.fixture
def user_headers():
    with SessionLocal() as db:
        user = User(email=f'target-{uuid.uuid4().hex}@example.com', password_hash='x', role='USER')
        db.add(user)
        db.commit()
        uid = user.id
        headers = {'Authorization': f'Bearer {create_access_token(str(uid))}'}
    try:
        yield headers
    finally:
        with SessionLocal() as db:
            db.execute(text('DELETE FROM audit_logs WHERE actor_id=:uid'), {'uid': uid})
            db.query(User).filter(User.id == uid).delete(synchronize_session=False)
            db.commit()


BASE = {'goal': 'LOSE_WEIGHT', 'height_cm': 175, 'weight_kg': 80}


def test_muc_do_do_bi_chan_khong_luu(user_headers):
    res = client.put('/api/v1/auth/me', headers=user_headers, json={**BASE, 'target_weight_kg': 60, 'goal_weeks': 4})
    assert res.status_code == 422
    assert 'mức đỏ' in res.json()['detail']


def test_luu_muc_tieu_hop_ly_va_xoa_khi_doi_sang_giu_can(user_headers):
    res = client.put('/api/v1/auth/me', headers=user_headers, json={**BASE, 'target_weight_kg': 74, 'goal_weeks': 12})
    assert res.status_code == 200, res.text
    me = client.get('/api/v1/auth/me', headers=user_headers).json()
    assert me['profile']['target_weight_kg'] == 74 and me['profile']['goal_weeks'] == 12
    res = client.put('/api/v1/auth/me', headers=user_headers, json={'goal': 'MAINTAIN'})
    assert res.status_code == 200, res.text
    me = client.get('/api/v1/auth/me', headers=user_headers).json()
    assert me['profile']['target_weight_kg'] is None and me['profile']['goal_weeks'] is None


def test_goal_risk_dung_muc_tieu_dang_chon_chua_luu(user_headers):
    body = {'current_weight_kg': 55, 'target_weight_kg': 70, 'goal_weeks': 4, 'goal': 'GAIN_WEIGHT'}
    res = client.post('/api/v1/plans/goal-risk', headers=user_headers, json=body)
    assert res.status_code == 200, res.text
    assert res.json()['goal'] == 'GAIN_WEIGHT' and res.json()['level'] in ('YELLOW', 'RED')
