"""Kho tài liệu nội bộ cho nút "Xem nguồn" (không cào web ngoài)."""
from fastapi import APIRouter, Depends, HTTPException

from app.deps import get_current_user
from app.models import User
from app.services import source_library

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
def list_sources(_: User = Depends(get_current_user)):
    return source_library.list_sources()


@router.get("/{source_id}")
def get_source(source_id: str, _: User = Depends(get_current_user)):
    source = source_library.get_source(source_id)
    if source is None:
        raise HTTPException(404, "Không tìm thấy nguồn tài liệu")
    return source
