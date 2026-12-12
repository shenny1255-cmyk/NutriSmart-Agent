"""Kiểm thử seeder tài khoản demo đa tình huống (Nhóm 4 góp ý 12/12)."""
import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import engine, SessionLocal
from app.main import app
from app.models import MedicalAttachment, MedicalReview, NutritionPlan, PlanDailyProgress, User
from app.services.demo_scenarios import DEMO_ACCOUNTS, DEMO_PASSWORD, build_sample_pdf_bytes

client = TestClient(app)


def _db_up() -> bool:
    if os.getenv("MEDICAL_TEST_ISOLATED") == "1":
        return True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def test_demo_accounts_catalog_covers_all_scenarios_with_shared_password():
    emails = {a["email"] for a in DEMO_ACCOUNTS}
    assert emails == {
        "demo@nutrismart.vn",
        "expert1@nutrismart.vn",
        "user1@nutrismart.vn",
        "user2@nutrismart.vn",
        "pending@nutrismart.vn",
        "newuser@nutrismart.vn",
    }
    assert all(a["password"] == DEMO_PASSWORD == "demo1234" for a in DEMO_ACCOUNTS)


def test_sample_pdf_bytes_has_valid_header_and_eof():
    raw = build_sample_pdf_bytes("TEST TITLE", "Glucose 6.4 mmol/L")
    assert raw.startswith(b"%PDF-1.4")
    assert b"%%EOF" in raw


@pytest.mark.skipif(not _db_up(), reason="Cần PostgreSQL cục bộ để kiểm thử /api/v1/demo/seed")
def test_demo_seed_creates_all_scenarios_idempotently():
    r1 = client.post("/api/v1/demo/seed")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["email"] == "demo@nutrismart.vn"
    assert len(body1["accounts"]) == 6

    # Chạy lần 2 phải hoàn toàn idempotent, không lỗi FK
    r2 = client.post("/api/v1/demo/seed")
    assert r2.status_code == 200

    with SessionLocal() as db:
        u1 = db.query(User).filter(User.email == "user1@nutrismart.vn").first()
        u2 = db.query(User).filter(User.email == "user2@nutrismart.vn").first()
        up = db.query(User).filter(User.email == "pending@nutrismart.vn").first()
        un = db.query(User).filter(User.email == "newuser@nutrismart.vn").first()
        assert u1 and u2 and up and un

        u1_plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == u1.id).all()
        assert {p.status for p in u1_plans} == {"COMPLETED", "ACTIVE"}
        u1_prog = db.query(PlanDailyProgress).filter(PlanDailyProgress.user_id == u1.id).all()
        assert len(u1_prog) == 3

        u2_docs = db.query(MedicalAttachment).filter(MedicalAttachment.user_id == u2.id).all()
        assert {d.is_active for d in u2_docs} == {True, False}
        u2_rev = db.query(MedicalReview).filter(MedicalReview.user_id == u2.id).first()
        assert u2_rev and (u2_rev.document_assessment or {}).get("published_at")

        up_plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == up.id).all()
        assert [p.status for p in up_plans] == ["PENDING_EXPERT_REVIEW"]

        un_plans = db.query(NutritionPlan).filter(NutritionPlan.user_id == un.id).all()
        assert un_plans == []
