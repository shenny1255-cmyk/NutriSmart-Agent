"""Nạp kho nguồn y khoa đã đối chiếu vào bảng `documents`; chạy lại không tạo trùng.

Mặc định seed `status='APPROVED'` để kho tài liệu và nút "Xem nguồn" có dữ liệu ngay.
Có thể truyền `--pending-demo N` để chừa N tài liệu cuối ở trạng thái `PENDING` phục vụ demo Admin duyệt.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.services.source_library import seed_medical_sources


def seed(db, pending_demo: int = 0) -> int:
    return seed_medical_sources(db, pending_demo=pending_demo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pending-demo", type=int, default=0, help="Số tài liệu cuối giữ ở PENDING để demo duyệt")
    cli_args = parser.parse_args()
    with SessionLocal() as db:
        inserted = seed(db, pending_demo=cli_args.pending_demo)
        db.commit()
        print(f"Đã nạp {inserted} tài liệu y khoa chuẩn vào kho tài liệu (pending_demo={cli_args.pending_demo}).")
