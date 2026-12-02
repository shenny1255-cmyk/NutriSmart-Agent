r"""Tạo hàng đợi duyệt y tế INITIAL một cách idempotent cho người dùng hiện có thuộc diện MEDICAL.

Chỉ chạy tạo bản ghi khi `MEDICAL_REVIEW_MODE` là `demo` hoặc `on`. Khi mode là `off`,
không tạo bất kỳ bản ghi nào. Dựa trên chỉ mục duy nhất `uq_medical_reviews_pending_user`
và kiểm tra lịch sử để chạy lại nhiều lần không tạo trùng.

Cách chạy trên DB cục bộ:
    Push-Location backend
    $env:PYTHONUTF8="1"
    $env:MEDICAL_REVIEW_MODE="on"
    .\.venv\Scripts\python.exe scripts/backfill_medical_reviews.py
    Pop-Location
"""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import SessionLocal
from app.models import MedicalReview, User
from app.services import consent, plan_access


def backfill_pending_initial_reviews(db: Session) -> dict:
    """Tạo review PENDING INITIAL cho người thuộc diện chưa từng có bản ghi nào (idempotent)."""
    mode = plan_access.medical_review_mode()
    if mode == "off":
        return {"mode": mode, "scanned": 0, "created": 0, "skipped": 0}

    users = db.query(User).all()
    created = 0
    skipped = 0
    for u in users:
        if not plan_access.needs_medical_review(u, db=db):
            continue
        if not plan_access.can_enter_medical_queue(u):
            skipped += 1
            continue
        if not consent.has_consent(db, u.id, "MEDICAL_REVIEW"):
            skipped += 1
            continue
        # Khóa user rồi kiểm tra lại để tránh trùng khi chạy song song
        locked = db.query(User).filter(User.id == u.id).with_for_update(of=User).first()  # type: ignore[arg-type]
        if locked is None:
            continue
        existing = (
            db.query(MedicalReview.id)
            .filter(MedicalReview.user_id == locked.id)  # type: ignore[arg-type]
            .first()
        )
        if existing is not None:
            skipped += 1
            continue
        row = plan_access.create_or_update_pending_review(
            db, locked, trigger_type="INITIAL", allow_replace_pending=False
        )
        if row is not None:
            created += 1
        else:
            skipped += 1
    db.commit()
    return {"mode": mode, "scanned": len(users), "created": created, "skipped": skipped}


def main() -> int:
    db = SessionLocal()
    try:
        res = backfill_pending_initial_reviews(db)
        print(f"MEDICAL_REVIEW_MODE : {res['mode']}")
        print(f"scanned             : {res['scanned']}")
        print(f"created             : {res['created']}")
        print(f"skipped             : {res['skipped']}")
        return 0
    finally:
        db.rollback()
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
