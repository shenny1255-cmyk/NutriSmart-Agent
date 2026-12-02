r"""Khảo sát CHỈ ĐỌC số lộ trình ACTIVE bị chặn theo quy tắc an toàn Pha 0.

Chỉ mở giao dịch READ ONLY (`SET TRANSACTION READ ONLY`), kiểm tra từng lộ trình
`NutritionPlan` có `status == 'ACTIVE'` qua `guardrails.active_plan_safety_status()`
và chỉ in số liệu tổng hợp theo `reason_code` — TUYỆT ĐỐI không in dữ liệu cá nhân (PII).

Cách chạy trên DB dev cục bộ (dùng `DATABASE_URL` trong `backend/.env`):
    Push-Location backend
    $env:PYTHONUTF8="1"
    .\.venv\Scripts\python.exe scripts/audit_active_plans_safety.py
    Pop-Location

Cách chạy trên Neon Production (CHỈ ĐỌC, tuyệt đối không chạy `run_migrations.py`):
    Push-Location backend
    $env:PYTHONUTF8="1"
    $env:DATABASE_URL="postgresql://<readonly_or_prod_uri_sslmode_require>"
    .\.venv\Scripts\python.exe scripts/audit_active_plans_safety.py
    Remove-Item Env:\DATABASE_URL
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
from app.services import guardrails


def run_read_only_audit() -> dict:
    """Đếm số lộ trình ACTIVE bị chặn trong giao dịch PostgreSQL READ ONLY."""
    db = SessionLocal()
    try:
        # Kết thúc transaction ngầm nếu có rồi mở giao dịch READ ONLY tường minh
        db.rollback()
        db.execute(text("SET TRANSACTION READ ONLY"))
        ro = db.execute(text("SHOW transaction_read_only")).scalar()
        if ro != "on":
            raise RuntimeError(f"Không bật được chế độ READ ONLY (transaction_read_only={ro!r})")

        plans = db.query(NutritionPlan).filter(NutritionPlan.status == "ACTIVE").all()  # type: ignore
        blocked = 0
        primary_counts: Counter[str] = Counter()
        all_code_counts: Counter[str] = Counter()

        for plan in plans:
            owner = db.query(User).filter(User.id == plan.user_id).one()  # type: ignore
            status = guardrails.active_plan_safety_status(db, owner, plan)
            if not status["allowed"]:
                blocked += 1
                primary_counts[status["reason_code"] or "UNKNOWN"] += 1
                for item in status.get("reasons") or []:
                    all_code_counts[item.get("code") or "UNKNOWN"] += 1

        db.rollback()
        parsed = urlparse(settings.DATABASE_URL)
        return {
            "target": f"{parsed.hostname}:{parsed.port or 5432}{parsed.path}",
            "transaction_read_only": ro,
            "total_active": len(plans),
            "allowed": len(plans) - blocked,
            "blocked": blocked,
            "by_primary_reason_code": dict(sorted(primary_counts.items())),
            "by_all_reason_codes": dict(sorted(all_code_counts.items())),
        }
    finally:
        db.rollback()
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Khảo sát CHỈ ĐỌC số lượng lộ trình ACTIVE bị chặn theo quy tắc an toàn Pha 0 "
            "(không ghi DB, không in PII)."
        ),
        epilog=(
            "Ví dụ chạy trên Production: đặt biến môi trường DATABASE_URL trỏ tới Neon "
            "rồi chạy `python scripts/audit_active_plans_safety.py`."
        ),
    )
    parser.parse_args()

    summary = run_read_only_audit()
    print(f"DB target (no credentials): {summary['target']}")
    print(f"transaction_read_only     : {summary['transaction_read_only']}")
    print(f"total_active              : {summary['total_active']}")
    print(f"allowed                   : {summary['allowed']}")
    print(f"blocked                   : {summary['blocked']}")
    print(f"by_primary_reason_code    : {summary['by_primary_reason_code']}")
    print(f"by_all_reason_codes       : {summary['by_all_reason_codes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
