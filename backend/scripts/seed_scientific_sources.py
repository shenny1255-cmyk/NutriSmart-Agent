"""Nạp nguồn đã đối chiếu vào hàng chờ Admin; chạy lại không tạo trùng, không tự duyệt RAG."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal
from app.models import Document
from app.services.source_library import SOURCES


def seed(db):
    count = 0
    for sid, source in SOURCES.items():
        if source.get('review_status') != 'DOI_CHIEU_NGUON_GOC':
            continue
        marker = f'Kho nguồn nội bộ NutriSmart [{sid}]'
        existing = db.query(Document).filter(Document.source_name == marker, Document.deleted_at.is_(None)).first()
        if existing is not None:
            continue
        db.add(Document(title=source['title'], source_name=marker,
                        source_url=source['reference'], status='PENDING',
                        raw_text=f"{source['content']}\n\nNguồn: {source['publisher']}\n{source['reference']}\nĐối chiếu: {source['checked_at']}"))
        count += 1
    db.flush()
    return count


if __name__ == '__main__':
    with SessionLocal() as db:
        count = seed(db)
        db.commit()
        print(f'Đã nạp {count} tài liệu vào hàng chờ Admin duyệt trước khi index RAG.')
