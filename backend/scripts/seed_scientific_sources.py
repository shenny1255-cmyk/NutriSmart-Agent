"""Nạp kho nguồn y khoa đã đối chiếu vào bảng `documents`; chạy lại không tạo trùng.

Mặc định seed `status='APPROVED'` để kho tài liệu và nút "Xem nguồn" có dữ liệu ngay.
Có thể truyền `--pending-demo N` để chừa N tài liệu cuối ở trạng thái `PENDING` phục vụ demo Admin duyệt.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.models import Document
from app.services.source_library import SOURCES


def _unique_medical_sources() -> list[dict]:
    seen: set[str] = set()
    rows: list[dict] = []
    for source in SOURCES.values():
        if source.get("review_status") != "DOI_CHIEU_NGUON_GOC":
            continue
        key = source.get("doc_id") or source["id"]
        if key in seen:
            continue
        seen.add(key)
        rows.append(source)
    return rows


def seed(db, pending_demo: int = 0) -> int:
    sources = _unique_medical_sources()
    pending_cutoff = max(0, len(sources) - max(0, pending_demo))
    now = datetime.now(timezone.utc)
    count = 0

    for idx, source in enumerate(sources):
        doc_key = source.get("doc_id") or source["id"]
        marker = f"Kho nguồn nội bộ HealthyRoute [{doc_key}]"
        legacy_marker = f"Kho nguồn nội bộ NutriSmart [{source['id']}]"
        existing = (
            db.query(Document)
            .filter(
                Document.source_name.in_([marker, legacy_marker]),
                Document.deleted_at.is_(None),
            )
            .first()
        )
        if existing is not None:
            continue

        status = "PENDING" if idx >= pending_cutoff else "APPROVED"
        approved_at = now if status == "APPROVED" else None
        year_part = f" ({source['year']})" if source.get("year") else ""
        rule_part = f"\nMã quy tắc: {source['rule_code']}" if source.get("rule_code") else ""
        raw_text = (
            f"{source['content']}\n\n"
            f"Nguồn: {source['publisher']}{year_part}{rule_part}\n"
            f"Tham khảo: {source['reference']}\n"
            f"Đối chiếu: {source['checked_at']}"
        )
        db.add(
            Document(
                title=source["title"],
                source_name=marker,
                source_url=source.get("reference") or "",
                status=status,
                approved_at=approved_at,
                raw_text=raw_text,
            )
        )
        count += 1

    db.flush()
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pending-demo", type=int, default=0, help="Số tài liệu cuối giữ ở PENDING để demo duyệt")
    cli_args = parser.parse_args()
    with SessionLocal() as db:
        inserted = seed(db, pending_demo=cli_args.pending_demo)
        db.commit()
        print(f"Đã nạp {inserted} tài liệu y khoa chuẩn vào kho tài liệu (pending_demo={cli_args.pending_demo}).")
