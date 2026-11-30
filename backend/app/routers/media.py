"""Phục vụ ảnh bài viết (ảnh bìa, ảnh trong bài) công khai để thẻ <img> tải được không cần token.

Chỉ trả file đúng mẫu tên do hệ thống sinh (uuid hex + đuôi ảnh) nên không thể đọc file khác.
"""
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.doc_upload import thu_muc_anh

router = APIRouter(prefix="/media", tags=["media"])

_TEN_HOP_LE = re.compile(r"[0-9a-f]{32}\.(jpg|png|webp)")
_LOAI = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


@router.get("/articles/{ten_file}", include_in_schema=False)
def anh_bai_viet(ten_file: str):
    m = _TEN_HOP_LE.fullmatch(ten_file)
    duong_dan = thu_muc_anh() / ten_file
    if not m or not duong_dan.is_file():
        raise HTTPException(404, "Không tìm thấy ảnh")
    return FileResponse(
        duong_dan, media_type=_LOAI[m.group(1)],
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
