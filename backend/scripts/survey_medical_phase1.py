r"""Khảo sát CHỈ ĐỌC Pha 1 — Đếm số người thuộc diện duyệt y tế và số lộ trình ACTIVE bị chặn theo reason_code.

Chỉ mở giao dịch PostgreSQL READ ONLY (`SET TRANSACTION READ ONLY`), TUYỆT ĐỐI không ghi DB
và TUYỆT ĐỐI không in dữ liệu cá nhân (PII: email, tên, user_id...).

Hướng dẫn chạy trên Production (Neon) TRƯỚC KHI DEPLOY:
    Push-Location backend
    $env:PYTHONUTF8="1"
    $env:DATABASE_URL="postgresql://<readonly_or_prod_uri_sslmode_require>"
    .\.venv\Scripts\python.exe scripts/survey_medical_phase1.py
    Remove-Item Env:\DATABASE_URL
    Pop-Location

Hướng dẫn chạy trên DB cục bộ (dùng `DATABASE_URL` trong `backend/.env`):
    Push-Location backend
    $env:PYTHONUTF8="1"
    .\.venv\Scripts\python.exe scripts/survey_medical_phase1.py
    Pop-Location
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings
from app.database import SessionLocal
from app.models import NutritionPlan, User
from app.services import plan_access


def run_read_only_survey() -> dict:
    """Chạy khảo sát Pha 1 trong transaction PostgreSQL READ ONLY, không in PII."""
    db = SessionLocal()
    try:
        db.rollback()
        db.execute(text("SET TRANSACTION READ ONLY"))
        ro = db.execute(text("SHOW transaction_read_only")).scalar()
        if ro != "on":
            raise RuntimeError(f"Không bật được chế độ READ ONLY (transaction_read_only={ro!r})")

        users = db.query(User).all()
        needs_review_count = 0
        sticky_control_count = 0
        for u in users:
            if plan_access.needs_medical_review(u, db=db):
                needs_review_count += 1
            if plan_access.is_under_medical_control(db, u):
                sticky_control_count += 1

        active_plans = db.query(NutritionPlan).filter(NutritionPlan.status == "ACTIVE").all()  # type: ignore[arg-type]
        blocked_count = 0
        reason_counts: Counter[str] = Counter()
        for plan in active_plans:
            owner = db.query(User).filter(User.id == plan.user_id).one()  # type: ignore[arg-type]
            acc = plan_access.get_plan_access(db, owner, plan=plan)
            if not acc["can_use_current_plan"] or not acc["can_generate"]:
                blocked_count += 1
                reason_counts[str(acc["reason_code"] or "UNKNOWN")] += 1

        db.rollback()
        parsed = urlparse(settings.DATABASE_URL)
        return {
            "target": f"{parsed.hostname}:{parsed.port or 5432}{parsed.path}",
            "transaction_read_only": ro,
            "total_users": len(users),
            "needs_medical_review_users": needs_review_count,
            "under_medical_control_users": sticky_control_count,
            "total_active_plans": len(active_plans),
            "blocked_active_plans": blocked_count,
            "allowed_active_plans": len(active_plans) - blocked_count,
            "blocked_by_reason_code": dict(sorted(reason_counts.items())),
        }
    finally:
        db.rollback()
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Khảo sát CHỈ ĐỌC Pha 1: đếm người thuộc diện duyệt y tế và số lộ trình ACTIVE "
            "bị chặn theo reason_code (không ghi DB, không in PII)."
        ),
    )
    parser.parse_args()

    s = run_read_only_survey()
    print(f"DB target (no credentials)  : {s['target']}")
    print(f"transaction_read_only       : {s['transaction_read_only']}")
    print(f"total_users                 : {s['total_users']}")
    print(f"needs_medical_review_users  : {s['needs_medical_review_users']}")
    print(f"under_medical_control_users : {s['under_medical_control_users']}")
    print(f"total_active_plans          : {s['total_active_plans']}")
    print(f"allowed_active_plans        : {s['allowed_active_plans']}")
    print(f"blocked_active_plans        : {s['blocked_active_plans']}")
    print(f"blocked_by_reason_code      : {s['blocked_by_reason_code']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
