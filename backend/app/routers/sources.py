"""Kho tài liệu nội bộ cho nút "Xem nguồn" (không cào web ngoài)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import Document, User
from app.services import source_library

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
def list_sources(_: User = Depends(get_current_user)):
    return source_library.list_sources()


@router.get("/{source_id}")
def get_source(
    source_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    source = source_library.get_source(source_id)
    if source is None:
        raise HTTPException(404, "Không tìm thấy nguồn tài liệu")
    doc_key = source.get("doc_id") or source["id"]
    markers = [
        f"Kho nguồn nội bộ HealthyRoute [{doc_key}]",
        f"Kho nguồn nội bộ NutriSmart [{source['id']}]",
    ]
    doc = (
        db.query(Document.id)
        .filter(
            Document.source_name.in_(markers),
            Document.status == "APPROVED",
            Document.deleted_at.is_(None),
        )
        .first()
    )
    return {**source_library.with_attribution(source), "article_id": str(doc.id) if doc else None}


@router.get('/{source_id}/original')
def download_original(source_id: str, _: User = Depends(get_current_user)):
    from fastapi.responses import FileResponse
    from app.services.scientific_evidence import ROOT
    source = source_library.get_source(source_id)
    if not source or not source.get('original_filename'):
        raise HTTPException(404, 'Chưa có bản gốc lưu nội bộ')
    path = (ROOT / source['original_filename']).resolve()
    if path.parent != ROOT.resolve() or not path.is_file():
        raise HTTPException(404, 'Không tìm thấy bản gốc')
    return FileResponse(path, media_type='application/pdf' if path.suffix == '.pdf' else 'application/octet-stream', filename=path.name, headers={'Content-Security-Policy': "sandbox; default-src 'none'", 'X-Content-Type-Options': 'nosniff'})
