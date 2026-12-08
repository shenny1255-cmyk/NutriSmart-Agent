"""Cắt đoạn và tạo embedding cho tài liệu đã duyệt còn thiếu, để trợ lý AI đọc được.

Bài nạp tự động vào kho không đi qua nút Duyệt nên chưa được index. Chạy từ backend/
khi Ollama đang bật (cần model embedding, mặc định bge-m3):
    PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/index_documents.py
Chạy lại không làm gì thêm với bài đã đủ embedding.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import and_, or_

from app.database import SessionLocal
from app.models import DocChunk, Document
from app.services.indexer import run_indexing_pipeline


def pending_ids(db) -> list:
    """Tài liệu đã duyệt chưa có đoạn nào, hoặc có đoạn thiếu embedding."""
    chunks = db.query(DocChunk.id).filter(DocChunk.document_id == Document.id)
    rows = db.query(Document.id).filter(
        and_(Document.status == "APPROVED", Document.deleted_at.is_(None)),
        or_(~chunks.exists(), chunks.filter(DocChunk.embedding.is_(None)).exists()),
    ).all()
    return [row[0] for row in rows]


def main() -> int:
    with SessionLocal() as db:
        ids = pending_ids(db)
    print(f"Cần index {len(ids)} tài liệu.", flush=True)
    for number, doc_id in enumerate(ids, 1):
        run_indexing_pipeline(doc_id)
        if number % 10 == 0 or number == len(ids):
            print(f"  {number}/{len(ids)}", flush=True)
    with SessionLocal() as db:
        left = len(pending_ids(db))
    print(f"Xong. Còn {left} tài liệu chưa index được." if left else "Xong. Mọi tài liệu đã duyệt đều có embedding.")
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
