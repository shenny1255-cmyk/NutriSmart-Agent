import logging
import re
import unicodedata
import hashlib
from types import SimpleNamespace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel, Field

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, File, Form, Query, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.deps import get_db, require_role
from app.models import (
    User, Document, DocChunk, CrawlSource, VisionFeedback, FewShotExample,
    ChatMessageFlag, ChatMessage, MedicalNutritionDirective, MedicalReview,
    NutritionPlan, PlanCheckin, MedicalAttachment, PlanCheckinSeries,
)
from app.schemas import (
    DocumentOut, DocumentCreateIn, DocumentReviewIn, DocumentCategoryUpdateIn, CrawlIn, CrawlOut, CrawlPresetIn,
    DocPreviewOut, CrawlSourceOut, CrawlSourceCreateIn, DocExtractOut, ImageUploadOut,
    VisionFeedbackReviewOut, VisionFeedbackReviewIn, FewShotExampleOut, FewShotExampleUpdateIn,
    ExpertChatFlagOut, ExpertChatFlagReviewIn, ExpertChatFlagResolveIn, ExpertChatFlagResolveOut,
    ExpertMedicalDecisionIn, ExpertMedicalDecisionOut,
    ExpertMedicalReviewDetailOut, ExpertMedicalReviewListOut,
    ExpertPlanReviewListOut, ExpertPlanReviewDetailOut, ExpertPlanReviewUpdateIn,
    ExpertPlanReviewApproveIn, ExpertPlanReviewRejectIn, ExpertPlanValidationOut,
)
from app.routers.articles import EXPERT_CORRECTION_SOURCE
from app.services import (
    body_metrics, consent, custom_plan_meal, few_shot, food_preferences, guardrails, medical_documents,
    plan_access, plan_checkin, plan_generator, portion, privacy,
)
from app.services.article_cleaner import noi_dung_hien_thi
from app.services.audit import write_audit
from app.services.doc_upload import (
    AnhKhongHopLe, LoaiFileKhongHoTro, KICH_THUOC_TOI_DA,
    anh_trong_bai, doc_file_bai_viet, la_anh_he_thong, loc_anh_ngoai, luu_anh_bai_viet,
    normalize_extracted_text,
)
from app.services.indexer import run_indexing_pipeline, split_text
from app.services import reviewed_health

DO_DAI_NOI_DUNG_TOI_THIEU = 100
CRAWL_DISABLED_MSG = "Chức năng cào web tự động đã được tắt. Hệ thống chỉ tiếp nhận bài viết tự soạn hoặc tải lên có nguồn gốc rõ ràng."

router = APIRouter(prefix="/expert", tags=["expert"])

expert_only = Depends(require_role("EXPERT"))
expert_reader = Depends(require_role("EXPERT", "ADMIN"))
moderator_only = Depends(require_role("ADMIN"))


@router.get("/vision-feedback", response_model=list[VisionFeedbackReviewOut])
def vision_feedback_queue(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), _: User = expert_only):
    """Ca người dùng đã sửa khẩu phần và đang chờ duyệt, cũ nhất trước."""
    return (
        db.query(VisionFeedback)
        .filter(VisionFeedback.status == "CORRECTED", VisionFeedback.review_status == "PENDING")  # type: ignore
        .order_by(VisionFeedback.created_at)
        .limit(limit)
        .all()
    )


@router.patch("/vision-feedback/{feedback_id}/review", response_model=VisionFeedbackReviewOut)
def review_vision_feedback(
    feedback_id: UUID, payload: VisionFeedbackReviewIn,
    db: Session = Depends(get_db), expert: User = expert_only,
):
    """Duyệt ca sửa vào kho few-shot hoặc từ chối. Mỗi ca chỉ được xử lý một lần."""
    row = db.query(VisionFeedback).filter(VisionFeedback.id == feedback_id).with_for_update().first()  # type: ignore
    if row is None or row.status != "CORRECTED":
        raise HTTPException(404, "Không tìm thấy ca sửa")
    if row.review_status != "PENDING":
        raise HTTPException(409, "Ca sửa này đã được duyệt")
    try:
        if payload.action == "APPROVE":
            items = [c.model_dump() for c in payload.components] if payload.components else None
            few_shot.approve(db, row, expert, items, payload.note)
        else:
            few_shot.reject(row, expert, payload.note)
    except ValueError as e:
        db.rollback()
        raise HTTPException(422, str(e))
    write_audit(db, expert.id, payload.action, "vision_feedback", str(row.id), after={"review_status": row.review_status})
    db.commit()
    db.refresh(row)
    return row


@router.get("/few-shot", response_model=list[FewShotExampleOut])
def few_shot_store(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: User = expert_only):
    return db.query(FewShotExample).order_by(FewShotExample.created_at.desc()).limit(limit).all()


@router.patch("/few-shot/{example_id}", response_model=FewShotExampleOut)
def update_few_shot(
    example_id: UUID, payload: FewShotExampleUpdateIn,
    db: Session = Depends(get_db), expert: User = expert_only,
):
    """Tắt hoặc bật lại một ví dụ; giữ bản ghi để truy vết các lần dự đoán đã dùng ví dụ này."""
    row = db.get(FewShotExample, example_id)
    if row is None:
        raise HTTPException(404, "Không tìm thấy ví dụ")
    row.is_active = payload.is_active
    write_audit(db, expert.id, "UPDATE", "few_shot_examples", str(row.id), after={"is_active": row.is_active})
    db.commit()
    db.refresh(row)
    return row


@router.get("/documents/pending", response_model=list[DocumentOut])
def pending_documents(status: str = Query("PENDING", pattern="^(DRAFT|PENDING|REJECTED|APPROVED|ALL)$"), db: Session = Depends(get_db), actor: User = expert_reader):
    """Tài liệu theo trạng thái (ALL = mọi trạng thái), mới nhất trước.

    Bản nháp (DRAFT) là phần việc của Expert, Admin chỉ thấy bài đã gửi duyệt.
    """
    is_expert = str(actor.role) == "EXPERT"
    if status == "DRAFT" and not is_expert:
        raise HTTPException(403, "Bản nháp chỉ dành cho Chuyên gia; Admin xem bài sau khi được gửi duyệt.")
    query = db.query(Document).filter(Document.deleted_at.is_(None))  # type: ignore
    if status != "ALL":
        query = query.filter(Document.status == status)  # type: ignore
    elif not is_expert:
        query = query.filter(Document.status != "DRAFT")  # type: ignore
    return query.order_by(Document.created_at.desc(), Document.id.desc()).all()


@router.get("/documents/{doc_id}/preview", response_model=DocPreviewOut)
def preview_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    actor: User = expert_reader,
):
    """Xem trước tiêu đề, nội dung bóc tách và các đoạn chunks dự kiến sẽ được index RAG."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.deleted_at.is_(None)).first()  # type: ignore
    if not doc or (str(doc.status) == "DRAFT" and str(actor.role) != "EXPERT"):
        raise HTTPException(404, "Không tìm thấy tài liệu")

    noi_dung = noi_dung_hien_thi(doc.raw_text, doc.source_url)  # cùng nội dung sẽ được index
    chunks = split_text(noi_dung, title=doc.title, source_name=doc.source_name)
    estimated_chunks = [
        {"chunk_index": i, "content": c, "token_count": len(c.split())}
        for i, c in enumerate(chunks)
    ]

    return {
        "id": doc.id,
        "title": doc.title,
        "source_name": doc.source_name,
        "source_url": doc.source_url,
        "category_id": doc.category_id,
        "status": doc.status,
        "raw_text": doc.raw_text or "",
        "content": noi_dung,
        "summary": doc.summary,
        "cover_image_url": doc.cover_image_url,
        "image_credit": doc.image_credit,
        "author_name": doc.author_name,
        "source_organization": doc.source_organization,
        "estimated_chunks": estimated_chunks,
    }


def _khoa_tai_lieu(db: Session, doc_id: UUID) -> Document:
    """Lấy tài liệu và khóa dòng để hai thao tác đổi trạng thái không đè lên nhau."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.deleted_at.is_(None)).with_for_update().first()  # type: ignore
    if not doc:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    return doc


@router.patch("/documents/{doc_id}/review", response_model=DocumentOut)
def review_document(
    doc_id: UUID, payload: DocumentReviewIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    actor: User = moderator_only,
):
    """Duyệt hoặc từ chối tài liệu. Duyệt xong mới đưa vào RAG (indexing)."""
    doc = _khoa_tai_lieu(db, doc_id)
    if str(doc.status) != "PENDING":
        raise HTTPException(409, "Chỉ duyệt được bài Chuyên gia đã gửi duyệt và chưa có quyết định.")

    before = {"status": doc.status, "category_id": doc.category_id}
    doc.status = payload.status  # type: ignore
    if payload.category_id is not None:
        doc.category_id = payload.category_id
    doc.approved_by = actor.id  # type: ignore
    doc.approved_at = datetime.now(timezone.utc)  # type: ignore
    doc.reject_reason = (payload.reason or "").strip() if payload.status == "REJECTED" else None  # type: ignore

    write_audit(db, actor.id, "APPROVE", "documents", str(doc_id),
                before=before, after={"status": payload.status, "category_id": doc.category_id,
                                      "reject_reason": doc.reject_reason})
    db.commit()
    db.refresh(doc)

    if payload.status == "APPROVED":
        background_tasks.add_task(run_indexing_pipeline, str(doc.id))

    return doc


@router.patch("/documents/{doc_id}/category", response_model=DocumentOut)
def update_document_category(
    doc_id: UUID,
    payload: DocumentCategoryUpdateIn,
    db: Session = Depends(get_db),
    actor: User = moderator_only,
):
    """Cập nhật hoặc gỡ danh mục cho tài liệu bất kỳ (kể cả đã duyệt)."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.deleted_at.is_(None)).first()  # type: ignore
    if not doc:
        raise HTTPException(404, "Không tìm thấy tài liệu")

    before = {"category_id": doc.category_id}
    doc.category_id = payload.category_id
    write_audit(
        db, actor.id, "UPDATE", "documents", str(doc_id),
        before=before, after={"category_id": payload.category_id},
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/documents/crawl", response_model=CrawlOut)
def crawl_documents(
    payload: CrawlIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.post("/documents/crawl-preset", response_model=CrawlOut)
def crawl_preset_documents(
    payload: CrawlPresetIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.get("/crawl-sources", response_model=list[CrawlSourceOut])
def list_crawl_sources(
    db: Session = Depends(get_db),
    _: User = expert_only,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.post("/crawl-sources", response_model=CrawlSourceOut, status_code=201)
def create_crawl_source(
    payload: CrawlSourceCreateIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.delete("/crawl-sources/{source_id}")
def delete_crawl_source(
    source_id: UUID,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


from urllib.parse import urlsplit

def _kiem_tra_bai(
    title: str, raw_text: str,
    category_id: int | None = None, source_name: str | None = None, source_url: str | None = None,
    summary: str | None = None, cover_image_url: str | None = None, image_credit: str | None = None,
) -> dict[str, Any]:
    """Kiểm tra và chuẩn hóa dữ liệu bài viết, trả về các cột sẽ lưu."""
    tieu_de = (title or "").strip()
    if len(tieu_de) < 2:
        raise HTTPException(400, "Tiêu đề bài viết phải có ít nhất 2 ký tự.")

    nguon = (source_name or "").strip()
    if len(nguon) < 2:
        raise HTTPException(400, "Vui lòng nhập tên nguồn phát hành (vd: Viện Dinh Dưỡng Quốc Gia, Bộ Y Tế).")

    # Chỉ giữ ảnh do hệ thống lưu; ảnh trỏ link ngoài bị bỏ (không lấy nội dung từ trang khác)
    noi_dung = normalize_extracted_text(loc_anh_ngoai(raw_text or ""), ext=".md")
    if len(noi_dung.strip()) < DO_DAI_NOI_DUNG_TOI_THIEU:
        raise HTTPException(
            400,
            f"Nội dung quá ngắn ({len(noi_dung)} ký tự). Tài liệu cần ít nhất "
            f"{DO_DAI_NOI_DUNG_TOI_THIEU} ký tự để chia đoạn cho RAG. "
            "Nếu là PDF ảnh scan thì phải OCR trước."
        )

    anh_bia = (cover_image_url or "").strip() or None
    if anh_bia and not la_anh_he_thong(anh_bia):
        raise HTTPException(400, "Ảnh bìa phải là ảnh tải lên từ máy hoặc tách từ file Word, không dùng link ngoài.")
    nguon_anh = (image_credit or "").strip() or None
    if (anh_bia or anh_trong_bai(noi_dung)) and not nguon_anh:
        raise HTTPException(400, "Bài có ảnh: vui lòng ghi nguồn ảnh (ảnh do ai chụp hoặc lấy từ đâu).")
    tom_tat = (summary or "").strip() or None
    if tom_tat and len(tom_tat) > 300:
        raise HTTPException(400, "Tóm tắt tối đa 300 ký tự.")

    source_url = (source_url or "").strip() or None
    if source_url:
        try:
            parsed = urlsplit(source_url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or len(source_url) > 2048 or any(c.isspace() for c in source_url):
                raise ValueError()
        except ValueError:
            raise HTTPException(400, "URL nguồn phải là địa chỉ HTTP/HTTPS hợp lệ.")

    return {
        "title": tieu_de,
        "category_id": category_id,
        "source_name": nguon[:150],
        "source_url": source_url,
        "raw_text": noi_dung,
        "summary": tom_tat,
        "cover_image_url": anh_bia,
        "image_credit": nguon_anh[:200] if nguon_anh else None,
    }


def luu_tai_lieu_upload(db: Session, actor: User, as_draft: bool = False, **bai) -> Document:
    """Tạo tài liệu: bản nháp (DRAFT) hoặc gửi duyệt luôn (PENDING). Admin duyệt xong mới vào RAG."""
    doc = Document(**_kiem_tra_bai(**bai), status="DRAFT" if as_draft else "PENDING", uploaded_by=actor.id)
    db.add(doc)
    db.flush()
    write_audit(db, actor.id, "CREATE", "documents", str(doc.id),
                after={"title": doc.title, "source_name": doc.source_name})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/documents", response_model=DocumentOut, status_code=201)
def create_manual_document(
    payload: DocumentCreateIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Tạo bài viết thủ công (JSON) với tiêu đề, nguồn gốc và nội dung."""
    return luu_tai_lieu_upload(
        db, actor,
        title=payload.title,
        raw_text=payload.content,
        category_id=payload.category_id,
        source_name=payload.source_name,
        source_url=payload.source_url,
        summary=payload.summary,
        cover_image_url=payload.cover_image_url,
        image_credit=payload.image_credit,
    )


def _doc_file_upload(file: UploadFile):
    # Các endpoint gọi hàm này khai báo `def` để việc tách PDF/Word chạy trong threadpool.
    du_lieu = file.file.read()
    if len(du_lieu) > KICH_THUOC_TOI_DA:
        raise HTTPException(413, f"File vượt quá {KICH_THUOC_TOI_DA // (1024 * 1024)} MB.")
    try:
        return doc_file_bai_viet(file.filename or "", du_lieu)
    except LoaiFileKhongHoTro as e:
        raise HTTPException(400, str(e))


@router.post("/documents/extract", response_model=DocExtractOut)
def extract_document(
    file: UploadFile = File(...),
    _: User = expert_only,
):
    """Tách chữ, tiêu đề mục và ảnh từ file PDF/Word/TXT/Markdown để Chuyên gia chỉnh trong trình soạn trước khi gửi."""
    ket_qua = _doc_file_upload(file)
    tieu_de = ket_qua.title or next(
        (dong[3:].strip() for dong in ket_qua.text.split("\n") if dong.startswith("## ")),
        (file.filename or "").rsplit(".", 1)[0].replace("-", " ").replace("_", " ").strip(),
    )
    return DocExtractOut(
        title_guess=tieu_de[:300],
        content=ket_qua.text,
        images=ket_qua.images,
        word_count=len(ket_qua.text.split()),
    )


@router.post("/documents/images", response_model=ImageUploadOut, status_code=201)
def upload_article_image(
    file: UploadFile = File(...),
    _: User = expert_only,
):
    """Tải ảnh bìa hoặc ảnh chèn trong bài (JPG/PNG/WEBP, tối đa 5 MB)."""
    try:
        return ImageUploadOut(url=luu_anh_bai_viet(file.file.read()))
    except AnhKhongHopLe as e:
        raise HTTPException(400, str(e))


@router.post("/documents/upload", response_model=DocumentOut, status_code=201)
def upload_document(
    title: str = Form(...),
    source_name: str = Form(...),
    source_url: str | None = Form(None),
    category_id: int | None = Form(None),
    raw_text: str | None = Form(None),
    summary: str | None = Form(None),
    cover_image_url: str | None = Form(None),
    image_credit: str | None = Form(None),
    file: UploadFile | None = File(None),
    as_draft: bool = Form(False),
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Đăng bài: tải file PDF/Word/TXT/Markdown hoặc tự viết nội dung; bắt buộc có tác giả/nguồn."""
    noi_dung = raw_text or ""
    if file and file.filename:
        noi_dung = _doc_file_upload(file).text

    return luu_tai_lieu_upload(
        db, actor, as_draft=as_draft, title=title, raw_text=noi_dung,
        category_id=category_id, source_name=source_name, source_url=source_url,
        summary=summary, cover_image_url=cover_image_url, image_credit=image_credit,
    )


@router.put("/documents/{doc_id}", response_model=DocumentOut)
def update_document(
    doc_id: UUID,
    payload: DocumentCreateIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Chuyên gia sửa bản nháp hoặc bài bị từ chối. Bài trở về nháp cho tới khi bấm Gửi duyệt."""
    doc = _khoa_tai_lieu(db, doc_id)
    if str(doc.status) not in ("DRAFT", "REJECTED"):
        raise HTTPException(409, "Chỉ sửa được bản nháp hoặc bài bị từ chối.")
    du_lieu = _kiem_tra_bai(
        title=payload.title, raw_text=payload.content, category_id=payload.category_id,
        source_name=payload.source_name, source_url=payload.source_url, summary=payload.summary,
        cover_image_url=payload.cover_image_url, image_credit=payload.image_credit,
    )
    before = {"status": doc.status, "title": doc.title}
    for cot, gia_tri in du_lieu.items():
        setattr(doc, cot, gia_tri)
    doc.status = "DRAFT"  # type: ignore
    write_audit(db, actor.id, "UPDATE", "documents", str(doc.id),
                before=before, after={"status": "DRAFT", "title": doc.title})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/documents/{doc_id}/submit", response_model=DocumentOut)
def submit_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Chuyên gia đã kiểm tra xong và gửi bài cho Admin duyệt."""
    doc = _khoa_tai_lieu(db, doc_id)
    if str(doc.status) not in ("DRAFT", "REJECTED"):
        raise HTTPException(409, "Bài này đã được gửi duyệt hoặc đã được duyệt.")
    before = {"status": doc.status}
    doc.status = "PENDING"  # type: ignore
    doc.reject_reason = None  # type: ignore
    doc.approved_by = None  # type: ignore
    doc.approved_at = None  # type: ignore
    write_audit(db, actor.id, "SUBMIT", "documents", str(doc.id), before=before, after={"status": "PENDING"})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/documents/reset")
def reset_demo_documents(
    db: Session = Depends(get_db),
    actor: User = Depends(require_role("ADMIN")),
):
    """Xóa vĩnh viễn toàn bộ tài liệu và vector chunks để demo cào và duyệt lại từ đầu.

    Chỉ Admin được dùng. Không đụng tới lịch sử chat của người dùng: tin nhắn không tham chiếu tài liệu.
    """
    chunks = db.query(DocChunk).delete()
    documents = db.query(Document).delete()
    # Ghi nhật ký trước khi commit để audit nằm cùng transaction với thao tác xóa.
    write_audit(db, actor.id, "DELETE", "documents", "ALL_RESET",
                after={"documents_deleted": documents, "chunks_deleted": chunks})
    db.commit()
    return {"message": f"Đã xóa {documents} tài liệu và {chunks} đoạn vector."}


# ---------- Kiểm duyệt phản hồi AI Chat (HITL Flag) ----------

_logger_expert = logging.getLogger(__name__)

# Từ đứng trước tên gọi. Tên một chữ chỉ bị che khi đứng sau các từ này và viết hoa,
# vì nhiều tên trùng từ thường gặp (Mật, Cam, An...).
_TRUOC_TEN = (
    r"(?i:chào|chao|bạn|ban|anh/chị|anh|chị|chi|em|cô|chú|bác|ông|bà|cảm\s+ơn|cam\s+on|"
    r"tên\s+tôi\s*:|ten\s+toi\s*:|tên|ten|"
    r"(?:tên|ten|tôi|toi|mình|minh|em)\s+(?:là|la))"
)
_GIOI_THIEU_TEN = (
    r"(?i:(?:tôi|toi|mình|minh|em)\s+(?:là|la)|tên\s+(?:tôi\s+)?(?:là|:)|ten\s+(?:toi\s+)?(?:la|:))"
)
_SAU_TEN = r"(?i:ơi|oi|thân\s+mến|than\s+men|nhé|nhe)"


def _bo_dau(text: str) -> str:
    tach = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in tach if not unicodedata.combining(c))


def _name_variants(full_name: str | None) -> tuple[list[str], list[str]]:
    ten = unicodedata.normalize("NFC", full_name or "").split()
    if not ten:
        return [], []
    ten = [t[:1].upper() + t[1:] for t in ten]
    khong_dau = [_bo_dau(t) for t in ten]
    return ten, khong_dau


def _mask_name(text: str, full_name: str | None) -> str:
    """Che họ tên trong hội thoại:
    - Họ tên >= 3 từ (hoặc đứng sau cụm giới thiệu): không phân biệt hoa/thường.
    - Họ tên 2 từ (Thanh Long, Kim Chi...): chỉ che khi viết hoa chữ cái đầu để giữ tên thực phẩm.
    - Tên cuối đứng sau từ xưng hô/cảm ơn/tên tôi: hoặc trước 'ơi'/'thân mến': che khi viết hoa chữ cái đầu.
    """
    ten, khong_dau = _name_variants(full_name)
    if not ten:
        return text
    text = unicodedata.normalize("NFC", text)

    for tu in (ten, khong_dau):
        # Sau cụm giới thiệu ("tôi là thanh long", "tên tôi: kim chi") -> che cả chữ thường
        if len(tu) >= 2:
            full_pat = r"\s+".join(re.escape(t) for t in tu)
            text = re.sub(
                rf"(?<!\w)({_GIOI_THIEU_TEN}\s+){full_pat}(?!\w)",
                lambda m: m.group(1) + privacy.NAME_PLACEHOLDER,
                text,
                flags=re.IGNORECASE,
            )
            # "Chào Nguyễn Mật" (họ + tên cuối)
            if len(tu) >= 3:
                ho_ten = rf"{re.escape(tu[0])}\s+{re.escape(tu[-1])}"
                text = re.sub(
                    rf"(?<!\w)((?i:chào|chao|cảm\s+ơn|cam\s+on)\s+){ho_ten}(?!\w)",
                    lambda m: m.group(1) + privacy.NAME_PLACEHOLDER,
                    text,
                )
        for dau in range(len(tu) - 1):
            mau = r"\s+".join(re.escape(t) for t in tu[dau:])
            co = re.IGNORECASE if (dau == 0 and len(tu) >= 3) else 0
            text = re.sub(rf"(?<!\w){mau}(?!\w)", privacy.NAME_PLACEHOLDER, text, flags=co)

    for goi in dict.fromkeys((ten[-1], ten[-1].upper(), khong_dau[-1], khong_dau[-1].upper())):
        text = re.sub(
            rf"(?<!\w)({_TRUOC_TEN}\s+){re.escape(goi)}(?!\w)",
            lambda m: m.group(1) + privacy.NAME_PLACEHOLDER,
            text,
        )
        text = re.sub(
            rf"(?<!\w){re.escape(goi)}(\s+{_SAU_TEN})(?!\w)",
            lambda m: privacy.NAME_PLACEHOLDER + m.group(1),
            text,
        )
    return text


def _contains_user_name(text: str, full_name: str | None) -> bool:
    """Kiểm tra văn bản chuyên gia viết có còn tên người dùng viết hoa hay xưng hô trực tiếp không."""
    ten, khong_dau = _name_variants(full_name)
    if not ten:
        return False
    norm = unicodedata.normalize("NFC", text)
    for tu in (ten, khong_dau):
        for dau in range(len(tu) - 1):
            mau = r"\s+".join(re.escape(t) for t in tu[dau:])
            if re.search(rf"(?<!\w){mau}(?!\w)", norm):
                return True
        if len(tu) >= 3:
            if re.search(rf"(?<!\w){re.escape(tu[0])}\s+{re.escape(tu[-1])}(?!\w)", norm):
                return True
    for goi in dict.fromkeys((ten[-1], ten[-1].upper(), khong_dau[-1], khong_dau[-1].upper())):
        if re.search(rf"(?<!\w){_TRUOC_TEN}\s+{re.escape(goi)}(?!\w)", norm):
            return True
        if re.search(rf"(?<!\w){re.escape(goi)}\s+{_SAU_TEN}(?!\w)", norm):
            return True
    return False


def _mask_contacts(text: str) -> str:
    """Chỉ che email và SĐT trong văn bản chuyên gia lưu RAG, tuyệt đối không đổi từ ngữ y khoa."""
    text = unicodedata.normalize("NFC", text)
    text = privacy._EMAIL.sub("[email]", text)
    return privacy._PHONE.sub("[số điện thoại]", text)


def _anonymize_text(text: str | None, full_name: str | None = None) -> str | None:
    """Ẩn danh nội dung hội thoại trước khi chuyên gia xem: tên, email, SĐT và tuổi cụ thể."""
    if text is None:
        return None
    masked = _mask_contacts(_mask_name(text, full_name))
    cleaned, _ = privacy.anonymize_messages([{"content": masked}])
    return str(cleaned[0]["content"])


def _owner_full_name(owner: User | None) -> str | None:
    if owner is None:
        return None
    prof_name = getattr(getattr(owner, "profile", None), "full_name", None)
    return getattr(owner, "full_name", None) or prof_name


def _anonymized_health_summary(user: User | None) -> dict:
    """Chỉ trả thông tin sức khỏe ẩn danh (mục tiêu, bệnh nền, dị ứng), tuyệt đối không lộ PII."""
    if user is None:
        return {"goal": None, "conditions": [], "allergies": []}
    gp = guardrails.profile_from_user(user)
    info = getattr(user, "profile", None)
    ten = _owner_full_name(user)
    return {
        "goal": getattr(info, "goal", None) if info is not None else None,
        # Ô tự khai báo là chữ tự do nên cũng có thể chứa thông tin định danh
        "conditions": [_anonymize_text(c, ten) for c in gp.conditions],
        "allergies": [_anonymize_text(a, ten) for a in gp.allergens],
    }


def _rag_ready(db: Session, doc_id: UUID) -> bool:
    """Tài liệu chỉ tìm được qua RAG khi có đoạn và mọi đoạn đều có embedding."""
    tong, co_vector = (
        db.query(func.count(DocChunk.id), func.count(DocChunk.embedding))
        .filter(DocChunk.document_id == doc_id)  # type: ignore[arg-type]
        .one()
    )
    return tong > 0 and tong == co_vector


def _preceding_user_question(db: Session, session_id, message_id: int) -> str | None:
    q = (
        db.query(ChatMessage.content)
        .filter(
            ChatMessage.session_id == session_id,
            ChatMessage.role == "user",  # type: ignore[arg-type]
            ChatMessage.id < message_id,  # type: ignore[arg-type]
        )
        .order_by(ChatMessage.id.desc())
        .first()
    )
    return str(q[0]) if q else None


@router.get("/chat-flags", response_model=list[ExpertChatFlagOut])
def list_chat_flags(
    status: str = Query("PENDING", pattern="^(PENDING|DRAFT|SUBMITTED|RETURNED|RESOLVED|DISMISSED|ALL)$"),
    db: Session = Depends(get_db),
    _: User = expert_reader,
):
    """Danh sách tin nhắn AI bị người dùng gắn cờ kèm ngữ cảnh hỏi-đáp đã ẩn danh PII."""
    from app.routers.chat import _citations_by_message

    q = db.query(ChatMessageFlag, ChatMessage).join(
        ChatMessage, ChatMessage.id == ChatMessageFlag.message_id
    )
    if status != "ALL":
        q = q.filter(ChatMessageFlag.status == status)  # type: ignore[arg-type]
    rows = q.order_by(ChatMessageFlag.created_at.desc()).limit(500).all()
    nguon_ids = {i for flag, _msg in rows for i in (flag.source_ids or [])}
    ten_nguon = (
        dict(db.query(Document.id, Document.title).filter(Document.id.in_(nguon_ids)).all())  # type: ignore[arg-type]
        if nguon_ids else {}
    )

    msg_ids = [int(msg.id) for _, msg in rows]  # type: ignore[arg-type]
    cites_map = _citations_by_message(db, msg_ids)

    user_ids = list({flag.user_id for flag, _ in rows})
    users_by_id = (
        {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}  # type: ignore[arg-type]
        if user_ids else {}
    )

    out: list[ExpertChatFlagOut] = []
    for flag, msg in rows:
        mid = int(msg.id)  # type: ignore[arg-type]
        owner = users_by_id.get(flag.user_id)
        owner_name = _owner_full_name(owner)
        raw_question = _preceding_user_question(db, flag.session_id, mid)
        out.append(
            ExpertChatFlagOut(
                id=flag.id,  # type: ignore[arg-type]
                message_id=mid,
                user_question=_anonymize_text(raw_question, owner_name),
                ai_answer=_anonymize_text(str(msg.content), owner_name) or "",
                citations=cites_map.get(mid, []),
                reason=str(flag.reason),
                user_note=_anonymize_text(flag.user_note, owner_name),  # type: ignore[arg-type]
                status=str(flag.status),
                hide_ai_answer=bool(flag.hide_ai_answer),
                # Admin chỉ đọc nội dung sau khi Chuyên gia gửi duyệt, không xem bản nháp
                expert_reply=None if _.role == "ADMIN" and flag.status == "DRAFT" else flag.expert_reply,  # type: ignore[arg-type]
                expert_note=flag.expert_note,  # type: ignore[arg-type]
                add_to_rag=bool(flag.add_to_rag),
                rag_question=flag.rag_question,  # type: ignore[arg-type]
                sources=[{"id": str(i), "title": ten_nguon[i]} for i in (flag.source_ids or []) if i in ten_nguon],
                reject_reason=flag.reject_reason,  # type: ignore[arg-type]
                return_reason=flag.return_reason,  # type: ignore[arg-type]
                document_id=flag.document_id,  # type: ignore[arg-type]
                submitted_at=flag.submitted_at,  # type: ignore[arg-type]
                user_health_summary={} if _.role == "ADMIN" else _anonymized_health_summary(owner),
                created_at=flag.created_at,  # type: ignore[arg-type]
                resolved_at=flag.resolved_at,  # type: ignore[arg-type]
            )
        )
    return out


def _khoa_bao_cao(db: Session, flag_id: UUID) -> ChatMessageFlag:
    """Lấy báo cáo và khóa dòng để hai người không đổi trạng thái đè lên nhau."""
    flag = db.query(ChatMessageFlag).filter(ChatMessageFlag.id == flag_id).with_for_update().first()  # type: ignore[arg-type]
    if not flag:
        raise HTTPException(404, "Không tìm thấy báo cáo phản hồi AI này.")
    return flag


def _ket_qua_xu_ly(flag: ChatMessageFlag, document_id: UUID | None = None) -> ExpertChatFlagResolveOut:
    return ExpertChatFlagResolveOut(
        id=flag.id,  # type: ignore[arg-type]
        status=str(flag.status),
        expert_reply=flag.expert_reply,  # type: ignore[arg-type]
        expert_note=flag.expert_note,  # type: ignore[arg-type]
        hide_ai_answer=bool(flag.hide_ai_answer),
        add_to_rag=bool(flag.add_to_rag),
        document_id=document_id,
        document_status="APPROVED" if document_id else None,
        rag_indexed=False if document_id else None,  # index chạy nền sau khi trả lời
        resolved_at=flag.resolved_at,  # type: ignore[arg-type]
    )


@router.patch("/chat-flags/{flag_id}/expert", response_model=ExpertChatFlagResolveOut)
def expert_review_chat_flag(
    flag_id: UUID,
    payload: ExpertChatFlagReviewIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Bước 1: Chuyên gia từ chối báo cáo (đóng luôn), hoặc sửa câu trả lời rồi gửi Admin duyệt."""
    flag = _khoa_bao_cao(db, flag_id)
    if str(flag.status) not in ("PENDING", "DRAFT", "RETURNED"):
        raise HTTPException(409, "Báo cáo này đã được gửi duyệt hoặc đã đóng.")

    now = datetime.now(timezone.utc)
    if payload.action == "REJECT":
        ly_do = (payload.reject_reason or "").strip()
        if not ly_do:
            raise HTTPException(400, "Vui lòng nhập lý do từ chối báo cáo.")
        flag.status = "DISMISSED"  # type: ignore
        flag.reject_reason = ly_do  # type: ignore
        flag.expert_reply = None  # type: ignore
        flag.add_to_rag = False  # type: ignore
        flag.resolved_by = actor.id  # type: ignore
        flag.resolved_at = now  # type: ignore
    else:
        reply = (payload.expert_reply or "").strip()
        rag_question = (payload.rag_question or "").strip()
        source_ids = list(dict.fromkeys(payload.source_ids))
        if payload.action == "SUBMIT":
            if not reply:
                raise HTTPException(400, "Vui lòng nhập câu trả lời đính chính chuyên môn.")
            da_duyet = (
                db.query(func.count(Document.id))
                .filter(Document.id.in_(source_ids), Document.status == "APPROVED",  # type: ignore[arg-type]
                        Document.deleted_at.is_(None))  # type: ignore
                .scalar()
            )
            if not source_ids or da_duyet != len(source_ids):
                raise HTTPException(400, "Vui lòng chọn ít nhất một nguồn đã duyệt trong Kho tài liệu.")
            if payload.add_to_rag:
                if not rag_question:
                    raise HTTPException(
                        400, "Vui lòng nhập câu hỏi tổng quát phi định danh (rag_question) để lưu vào kho tri thức RAG.")
                owner_name = _owner_full_name(db.query(User).filter(User.id == flag.user_id).first())  # type: ignore[arg-type]
                if _contains_user_name(rag_question, owner_name) or _contains_user_name(reply, owner_name):
                    raise HTTPException(
                        400, "Nội dung lưu kho tri thức vẫn còn chứa tên người dùng, vui lòng viết lại ở dạng tổng quát trước khi lưu.")
            flag.submitted_by = actor.id  # type: ignore
            flag.submitted_at = now  # type: ignore
            flag.return_reason = None  # type: ignore
        flag.status = "SUBMITTED" if payload.action == "SUBMIT" else "DRAFT"  # type: ignore
        flag.expert_reply = reply or None  # type: ignore
        flag.rag_question = rag_question or None  # type: ignore
        flag.source_ids = source_ids  # type: ignore
        flag.add_to_rag = bool(payload.add_to_rag)  # type: ignore

    write_audit(db, actor.id, "DISMISS" if payload.action == "REJECT" else "UPDATE",
                "chat_message_flags", str(flag.id), after={"status": flag.status})
    db.commit()
    db.refresh(flag)
    return _ket_qua_xu_ly(flag)


@router.patch("/chat-flags/{flag_id}/resolve", response_model=ExpertChatFlagResolveOut)
def resolve_chat_flag(
    flag_id: UUID,
    payload: ExpertChatFlagResolveIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    actor: User = moderator_only,
):
    """Bước 2: Admin duyệt cuối (gửi người dùng, lưu kho nếu được đề xuất) hoặc trả lại Chuyên gia."""
    flag = _khoa_bao_cao(db, flag_id)
    if str(flag.status) != "SUBMITTED":
        raise HTTPException(409, "Chỉ duyệt được đính chính Chuyên gia đã gửi và chưa có quyết định.")

    now = datetime.now(timezone.utc)
    doc_id = None
    if payload.action == "RETURN":
        ly_do = (payload.return_reason or "").strip()
        if not ly_do:
            raise HTTPException(400, "Vui lòng nhập lý do trả lại.")
        flag.status = "RETURNED"  # type: ignore
        flag.return_reason = ly_do  # type: ignore
    else:
        flag.status = "RESOLVED"  # type: ignore
        flag.hide_ai_answer = payload.hide_ai_answer
        flag.resolved_by = actor.id  # type: ignore
        flag.resolved_at = now  # type: ignore
        if flag.add_to_rag:
            safe_q = _mask_contacts(str(flag.rag_question))
            safe_a = _mask_contacts(str(flag.expert_reply))
            doc = Document(
                title=f"Đính chính chuyên môn: {safe_q[:120]}",
                source_name=EXPERT_CORRECTION_SOURCE,
                raw_text=f"## Câu hỏi tổng quát\n{safe_q}\n\n## Giải đáp chuẩn chuyên môn\n{safe_a}",
                status="APPROVED",
                uploaded_by=flag.submitted_by or actor.id,
                approved_by=actor.id,
                approved_at=now,
            )
            db.add(doc)
            db.flush()
            doc_id = doc.id
            flag.document_id = doc_id  # type: ignore

    write_audit(
        db, actor.id, "UPDATE" if payload.action == "RETURN" else "RESOLVE", "chat_message_flags", str(flag.id),
        after={"status": flag.status, "hide_ai_answer": bool(flag.hide_ai_answer),
               "return_reason": flag.return_reason, "document_id": str(doc_id) if doc_id else None},
    )
    db.commit()
    db.refresh(flag)
    if doc_id:
        background_tasks.add_task(run_indexing_pipeline, str(doc_id))
    return _ket_qua_xu_ly(flag, doc_id)


# ---------- Duyệt hồ sơ y tế Pha 1 (MEDICAL) ----------

def _age_range_from_birth(birth_date: date | None) -> str | None:
    if birth_date is None:
        return None
    today = date.today()
    age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
    if age < 18:
        return "<18 tuổi"
    if age <= 24:
        return "18-24 tuổi"
    if age <= 34:
        return "25-34 tuổi"
    if age <= 44:
        return "35-44 tuổi"
    if age <= 54:
        return "45-54 tuổi"
    if age <= 64:
        return "55-64 tuổi"
    return "65+ tuổi"


def _anonymize_submitted_dict(data: dict | None, full_name: str | None) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, str):
            out[k] = _anonymize_text(v, full_name)
        elif isinstance(v, list):
            out[k] = [_anonymize_text(str(item), full_name) for item in v]
        else:
            out[k] = v
    return out


@router.get("/medical-reviews", response_model=list[ExpertMedicalReviewListOut])
def list_medical_reviews(
    status: str = Query(
        "PENDING",
        pattern="^(PENDING|APPROVED|ADJUSTED|SEE_DOCTOR|NEED_MORE_INFO|CLEARED|SUPERSEDED|ALL)$",
    ),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = expert_only,
):
    """Hàng đợi hồ sơ cần duyệt y tế (đã che định danh, không trả submitted_hash)."""
    q = db.query(MedicalReview, User).join(User, User.id == MedicalReview.user_id)
    if status != "ALL":
        q = q.filter(MedicalReview.status == status)  # type: ignore[arg-type]
    rows = q.order_by(MedicalReview.created_at.desc(), MedicalReview.id.desc()).limit(limit).all()

    out: list[ExpertMedicalReviewListOut] = []
    for rev, owner in rows:
        has_med_consent = consent.has_consent(db, owner.id, "MEDICAL_REVIEW")
        owner_name = _owner_full_name(owner)
        out.append(
            ExpertMedicalReviewListOut(
                id=rev.id,  # type: ignore[arg-type]
                trigger_type=str(rev.trigger_type),
                pending_triggers=list(rev.pending_triggers or []),
                status=str(rev.status),
                has_medical_review_consent=has_med_consent,
                health_summary=_anonymized_health_summary(owner) if has_med_consent else {},
                user_submitted=_anonymize_submitted_dict(rev.user_submitted, owner_name) if has_med_consent else {},
                reviewer_note=rev.reviewer_note,  # type: ignore[arg-type]
                directive_id=rev.directive_id,  # type: ignore[arg-type]
                checkin_id=rev.checkin_id,  # type: ignore[arg-type]
                created_at=rev.created_at,  # type: ignore[arg-type]
                reviewed_at=rev.reviewed_at,  # type: ignore[arg-type]
                document_count=len(medical_documents.documents_for_review(db, rev)) if has_med_consent else 0,
            )
        )
    return out


class MedicalAssistanceIn(BaseModel):
    document_ids: list[UUID] = Field(min_length=1,max_length=3)
    language: str = Field(default='vi',pattern='^(vi|en|zh)$')


@router.post('/medical-reviews/{review_id}/ai-assistance')
def assist_medical_review(review_id: UUID, payload: MedicalAssistanceIn,
                          db: Session = Depends(get_db), actor: User = expert_only):
    from app.services import medical_review_ai
    review=db.get(MedicalReview,review_id)
    if not review: raise HTTPException(404,'Không tìm thấy hồ sơ duyệt.')
    if review.status not in ('PENDING','NEED_MORE_INFO'):
        raise HTTPException(409,'Hồ sơ đã có quyết định. Gợi ý AI chỉ hỗ trợ trong lúc kiểm duyệt.')
    if not consent.has_consent(db,review.user_id,'MEDICAL_REVIEW'):
        raise HTTPException(403,'Người dùng chưa cấp hoặc đã rút đồng ý duyệt hồ sơ.')
    available={d.id:d for d in medical_documents.documents_for_review(db,review)}
    ids=list(dict.fromkeys(payload.document_ids))
    if any(identity not in available for identity in ids):
        raise HTTPException(404,'Tệp không thuộc bộ tài liệu được phép xem của hồ sơ này.')
    if any(not available[identity].is_active for identity in ids):
        raise HTTPException(422, 'Tài liệu đã ngừng áp dụng; hãy chọn lại hồ sơ đang áp dụng.')
    selected=[SimpleNamespace(id=identity,mime_type=available[identity].mime_type,content=bytes(available[identity].content)) for identity in ids]
    fingerprints={str(d.id):hashlib.sha256(d.content).hexdigest() for d in selected}
    owner=db.get(User,review.user_id)
    summary=_anonymized_health_summary(owner)
    from app.services import medical_records
    summary['current_plan'] = medical_records.current_plan(db, owner)
    summary['existing_directive'] = getattr(plan_access.valid_active_directive(db, owner.id), 'guideline_notes', None)
    records_version = medical_records.version_token(db, owner)
    plan_version = (summary['current_plan'] or {}).get('version')
    original_status=review.status
    db.rollback()
    result=medical_review_ai.analyze(selected,summary,payload.language)
    db.expire_all()
    review=db.get(MedicalReview,review_id)
    if not review or review.status != original_status:
        raise HTTPException(409,'Hồ sơ vừa thay đổi. Hãy mở lại trước khi dùng gợi ý.')
    if not consent.has_consent(db,review.user_id,'MEDICAL_REVIEW'):
        raise HTTPException(403,'Người dùng đã rút đồng ý trong lúc AI xử lý; kết quả không được cung cấp.')
    latest={d.id:d for d in medical_documents.documents_for_review(db,review)}
    owner = db.get(User, review.user_id)
    if medical_records.version_token(db, owner) != records_version or (medical_records.current_plan(db, owner) or {}).get('version') != plan_version:
        raise HTTPException(409, 'Hồ sơ hoặc lộ trình vừa thay đổi. Hãy đọc và đối chiếu lại.')
    if any(identity not in latest or hashlib.sha256(bytes(latest[identity].content)).hexdigest()!=fingerprints[str(identity)] for identity in ids):
        raise HTTPException(409,'Tài liệu đã thay đổi. Cần đọc lại bản gốc mới nhất.')
    write_audit(db,actor.id,'AI_ASSIST_MEDICAL_REVIEW','medical_reviews',str(review.id),after={'document_count':len(ids)})
    db.commit()
    return result


class RecordConflictIn(BaseModel):
    item_id: str = Field(max_length=120)
    reason: str = Field(min_length=1, max_length=1000, pattern=r'\S')


class RecordAssessmentIn(BaseModel):
    clinical_profile: reviewed_health.ClinicalProfileIn | None = None
    document_ids: list[UUID] = Field(min_length=1, max_length=20)
    documents_verified: bool
    plan_version: str | None = None
    records_version: str = Field(min_length=64, max_length=64)
    suitability: Literal['NO_PLAN', 'FIT', 'ADJUST', 'CONFLICT']
    nutrition_notes: str = Field(min_length=1, max_length=2000, pattern=r'\S')
    exercise_notes: str = Field(min_length=1, max_length=2000, pattern=r'\S')
    conflicts: list[RecordConflictIn] = Field(default_factory=list, max_length=20)


@router.get('/medical-reviews/{review_id}/assessment-context')
def record_assessment_context(review_id: UUID, db: Session = Depends(get_db), actor: User = expert_only):
    from app.services import medical_records
    review = db.get(MedicalReview, review_id)
    if not review: raise HTTPException(404, 'Không tìm thấy hồ sơ.')
    if not consent.has_consent(db, review.user_id, 'MEDICAL_REVIEW'): raise HTTPException(403, 'Chưa có đồng ý xem hồ sơ.')
    owner = db.get(User, review.user_id)
    return {'current_plan': medical_records.current_plan(db, owner), 'assessment': review.document_assessment,
            'confirmed_profile': reviewed_health.current(db, owner),
            'records_version': medical_records.version_token(db, owner)}


@router.put('/medical-reviews/{review_id}/assessment')
def publish_record_assessment(review_id: UUID, payload: RecordAssessmentIn, db: Session = Depends(get_db), actor: User = expert_only):
    from app.services import medical_records
    meta = db.get(MedicalReview, review_id)
    if not meta: raise HTTPException(404, 'Không tìm thấy hồ sơ.')
    if meta.user_id == actor.id: raise HTTPException(403, 'Không tự xác nhận hồ sơ của mình.')
    owner = db.query(User).filter(User.id == meta.user_id).with_for_update(of=User).one()
    review = db.query(MedicalReview).filter(MedicalReview.id == review_id).with_for_update().one()
    if not consent.has_consent(db, owner.id, 'MEDICAL_REVIEW'): raise HTTPException(403, 'Người dùng đã rút đồng ý xem hồ sơ.')
    if review.status not in ('PENDING', 'NEED_MORE_INFO'): raise HTTPException(409, 'Hồ sơ đã được xử lý; hãy mở yêu cầu mới.')
    available = {d.id: d for d in medical_documents.documents_for_review(db, review)}
    if medical_records.version_token(db, owner) != payload.records_version or set(payload.document_ids) != {identity for identity, doc in available.items() if doc.is_active}:
        raise HTTPException(409, 'Bộ hồ sơ đã thay đổi. Hãy mở lại và đối chiếu đủ tài liệu đang áp dụng.')
    if any(identity not in available or not available[identity].is_active for identity in payload.document_ids):
        raise HTTPException(409, 'Tài liệu không thuộc hồ sơ hoặc đã ngừng áp dụng.')
    if not payload.documents_verified: raise HTTPException(422, 'Expert cần đối chiếu bản gốc trước khi công bố.')
    current = medical_records.current_plan(db, owner)
    if payload.plan_version != (current or {}).get('version'): raise HTTPException(409, 'Lộ trình vừa thay đổi; cần đánh giá lại.')
    if (current is None) != (payload.suitability == 'NO_PLAN'): raise HTTPException(422, 'Mức phù hợp không khớp trạng thái lộ trình.')
    inventory = {item['item_id']: item for item in (current or {}).get('items', [])}
    if any(item.item_id not in inventory for item in payload.conflicts): raise HTTPException(422, 'Món ăn hoặc bài tập không thuộc lộ trình hiện tại.')
    if payload.suitability == 'CONFLICT' and not payload.conflicts: raise HTTPException(422, 'Cần chỉ rõ món ăn hoặc bài tập mâu thuẫn.')
    if payload.suitability in ('FIT', 'NO_PLAN') and payload.conflicts: raise HTTPException(422, 'Mức phù hợp không khớp danh sách mâu thuẫn.')
    now = datetime.now(timezone.utc)
    review.document_assessment = {'document_ids': [str(identity) for identity in payload.document_ids],
        'nutrition_notes': payload.nutrition_notes.strip(), 'exercise_notes': payload.exercise_notes.strip(),
        'suitability': payload.suitability, 'plan_id': (current or {}).get('id'), 'plan_version': payload.plan_version,
        'conflicts': [{**inventory[item.item_id], 'reason': item.reason} for item in payload.conflicts],
        'published_at': now.isoformat()}
    if payload.clinical_profile:
        if plan_access.is_under_medical_control(db, owner):
            raise HTTPException(409, 'Hồ sơ thuộc diện y tế: cần dùng quyết định duyệt cấp 1 để công bố cùng chỉ định.')
        review.document_assessment = {**review.document_assessment, 'clinical_profile':
            reviewed_health.prepare(db, owner, actor, payload.clinical_profile, payload.document_ids)}
    if review.trigger_type == 'DOCUMENT_UPLOAD' and not plan_access.is_under_medical_control(db, owner):
        # Đánh giá tham khảo mục tiêu thường không phát hành/hủy chỉ định.
        review.status = 'CLEARED'; review.reviewed_by = actor.id; review.reviewed_at = now
    write_audit(db, actor.id, 'PUBLISH_MEDICAL_ASSESSMENT', 'medical_reviews', str(review.id), after={'document_count': len(payload.document_ids)})
    db.commit()
    return review.document_assessment


@router.get("/medical-reviews/{review_id}", response_model=ExpertMedicalReviewDetailOut)
def get_medical_review_detail(
    review_id: UUID,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Xem chi tiết hồ sơ ẩn danh để chuyên gia duyệt; bắt buộc còn đồng ý MEDICAL_REVIEW."""
    rev = db.query(MedicalReview).filter(MedicalReview.id == review_id).first()  # type: ignore[arg-type]
    if rev is None:
        raise HTTPException(404, "Không tìm thấy yêu cầu duyệt y tế.")

    if not consent.has_consent(db, rev.user_id, "MEDICAL_REVIEW"):
        raise HTTPException(
            403,
            "Người dùng chưa cấp hoặc đã rút đồng ý cho phép chuyên gia xem hồ sơ y tế (MEDICAL_REVIEW).",
        )

    owner = db.query(User).filter(User.id == rev.user_id).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy hồ sơ người dùng.")

    owner_name = _owner_full_name(owner)
    metric = body_metrics.latest_body_metric(db, owner.id)
    info = owner.profile

    checkin_summary = None
    if rev.checkin_id is not None:
        chk = db.query(PlanCheckin).filter(PlanCheckin.id == rev.checkin_id).first()  # type: ignore[arg-type]
        if chk is not None:
            checkin_summary = {
                "period_number": chk.period_number,
                "status": chk.status,
                "adherence_pct": chk.adherence_pct,
                "weight_change_kg": float(chk.weight_change_kg) if chk.weight_change_kg is not None else None,
                "recommendation": chk.recommendation,
                "notes": _anonymize_text(chk.notes, owner_name),
            }

    directive = None
    if rev.directive_id is not None:
        directive = (
            db.query(MedicalNutritionDirective)
            .filter(MedicalNutritionDirective.id == rev.directive_id)  # type: ignore[arg-type]
            .first()
        )
    if directive is None:
        directive = plan_access.active_directive(db, owner.id)

    # AuditLog TUYỆT ĐỐI không chứa nội dung y tế nhạy cảm
    write_audit(
        db,
        actor.id,
        "VIEW_MEDICAL_REVIEW",
        "medical_reviews",
        str(rev.id),
        after={"review_id": str(rev.id), "status": str(rev.status)},
    )
    db.commit()

    return ExpertMedicalReviewDetailOut(
        document_assessment=rev.document_assessment or {},
        id=rev.id,  # type: ignore[arg-type]
        trigger_type=str(rev.trigger_type),
        pending_triggers=list(rev.pending_triggers or []),
        status=str(rev.status),
        has_medical_review_consent=True,
        health_summary=_anonymized_health_summary(owner),
        user_submitted=_anonymize_submitted_dict(rev.user_submitted, owner_name),
        reviewer_note=rev.reviewer_note,  # type: ignore[arg-type]
        directive_id=rev.directive_id,  # type: ignore[arg-type]
        checkin_id=rev.checkin_id,  # type: ignore[arg-type]
        created_at=rev.created_at,  # type: ignore[arg-type]
        reviewed_at=rev.reviewed_at,  # type: ignore[arg-type]
        needs_medical_review=plan_access.needs_medical_review(owner, db=db),
        gender=getattr(info, "gender", None),
        age_range=_age_range_from_birth(getattr(info, "birth_date", None)),
        height_cm=float(metric.height_cm) if metric and metric.height_cm is not None else None,
        weight_kg=float(metric.weight_kg) if metric and metric.weight_kg is not None else None,
        checkin_summary=checkin_summary,
        active_directive=directive,  # type: ignore[arg-type]
    )


@router.patch("/medical-reviews/{review_id}/decide", response_model=ExpertMedicalDecisionOut)
def decide_medical_review(
    review_id: UUID,
    payload: ExpertMedicalDecisionIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """EXPERT xử lý yêu cầu duyệt (APPROVED|ADJUSTED|SEE_DOCTOR|CLEARED). Cấm tự duyệt chính mình."""
    meta = db.query(MedicalReview.id, MedicalReview.user_id).filter(MedicalReview.id == review_id).first()  # type: ignore[arg-type]
    if meta is None:
        raise HTTPException(404, "Không tìm thấy yêu cầu duyệt y tế.")
    target_user_id = meta[1]
    if str(target_user_id) == str(actor.id):
        raise HTTPException(403, "EXPERT không được tự duyệt hồ sơ của chính mình.")

    # Thứ tự khóa bắt buộc: users FOR UPDATE -> medical_reviews -> medical_nutrition_directives -> nutrition_plans
    owner = db.query(User).filter(User.id == target_user_id).with_for_update(of=User).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy chủ hồ sơ.")
    db.refresh(owner)

    review = (
        db.query(MedicalReview)
        .filter(MedicalReview.id == review_id)  # type: ignore[arg-type]
        .with_for_update(of=MedicalReview)
        .first()
    )
    if review is None:
        raise HTTPException(404, "Không tìm thấy yêu cầu duyệt y tế.")
    if str(review.status) != "PENDING":
        raise HTTPException(409, "Yêu cầu duyệt này đã được xử lý trước đó.")

    document_only_rejection = review.trigger_type == 'DOCUMENT_UPLOAD' and payload.decision == 'NEED_MORE_INFO'
    if payload.rejection_reason and payload.decision != 'NEED_MORE_INFO':
        raise HTTPException(422, 'Lý do tài liệu không hợp lệ chỉ áp dụng khi yêu cầu bổ sung hồ sơ.')
    if not plan_access.is_under_medical_control(db, owner) and not document_only_rejection:
        raise HTTPException(409, "Người dùng đã chuyển sang mục tiêu thường và không còn yêu cầu duyệt y tế. Vui lòng tải lại danh sách.")

    if not consent.has_consent(db, owner.id, "MEDICAL_REVIEW"):
        raise HTTPException(
            403,
            "Người dùng đã rút đồng ý MEDICAL_REVIEW nên chuyên gia không thể duyệt hồ sơ này.",
        )

    documents = medical_documents.documents_for_review(db, review)
    if payload.document_ids is not None and set(payload.document_ids) != {d.id for d in documents}:
        raise HTTPException(409, "Tài liệu của hồ sơ vừa thay đổi. Hãy mở lại hồ sơ để xem đủ tệp trước khi quyết định.")
    if payload.decision in ("APPROVED", "ADJUSTED"):
        medical_documents.require_verified_documents(owner, documents, payload.documents_verified)
        if payload.clinical_profile:
            from app.services import medical_records
            if payload.records_version != medical_records.version_token(db, owner):
                raise HTTPException(409, 'Bộ hồ sơ đã thay đổi. Hãy mở lại và đối chiếu tài liệu trước khi duyệt.')
            if payload.document_ids is None:
                raise HTTPException(422, 'Cần xác nhận danh sách tài liệu gốc.')
    now = datetime.now(timezone.utc)
    note_clean = (payload.reviewer_note or "").strip() or None
    decision = payload.decision
    new_directive: MedicalNutritionDirective | None = None

    if decision == "CLEARED":
        if plan_access.needs_medical_review(owner, db=db):
            raise HTTPException(
                422,
                "Hồ sơ hiện vẫn thuộc diện cần duyệt y tế (mục tiêu MEDICAL hoặc bệnh nền thuộc diện duyệt) nên không thể chọn CLEARED.",
            )
        old_actives = (
            db.query(MedicalNutritionDirective)
            .filter(
                MedicalNutritionDirective.user_id == owner.id,  # type: ignore[arg-type]
                MedicalNutritionDirective.status == "ACTIVE",  # type: ignore[arg-type]
            )
            .with_for_update()
            .all()
        )
        for old_dir in old_actives:
            old_dir.status = "SUPERSEDED"  # type: ignore[assignment]
        review.status = "CLEARED"  # type: ignore[assignment]
        review.reviewer_note = note_clean  # type: ignore[assignment]
        review.reviewed_by = actor.id  # type: ignore[assignment]
        review.reviewed_at = now  # type: ignore[assignment]
    elif decision == "SEE_DOCTOR":
        review.status = "SEE_DOCTOR"  # type: ignore[assignment]
        review.reviewer_note = note_clean  # type: ignore[assignment]
        review.reviewed_by = actor.id  # type: ignore[assignment]
        review.reviewed_at = now  # type: ignore[assignment]
    elif decision == "NEED_MORE_INFO":
        if payload.rejection_reason == 'INVALID_MEDICAL_DOCUMENT':
            prefix = 'Tài liệu tải lên không phải hồ sơ y tế hợp lệ'
            note_clean = note_clean if note_clean and note_clean.startswith(prefix) else prefix + (f'. {note_clean}' if note_clean else '')
            review.user_submitted = {**(review.user_submitted or {}), 'document_rejection_reason': payload.rejection_reason}
            # Không hủy nguồn đã duyệt từ các hồ sơ trước đó.
            for document in documents:
                if document.review_id is None or document.review_id == review.id:
                    document.is_active = False
        if not note_clean:
            raise HTTPException(
                422,
                "Vui lòng nhập nhận xét nêu rõ thông tin cần người dùng bổ sung.",
            )
        review.status = "NEED_MORE_INFO"  # type: ignore[assignment]
        review.reviewer_note = note_clean  # type: ignore[assignment]
        review.reviewed_by = actor.id  # type: ignore[assignment]
        review.reviewed_at = now  # type: ignore[assignment]
    else:
        # APPROVED hoặc ADJUSTED đều phát hành directive phiên bản mới (đóng bản ACTIVE cũ = SUPERSEDED)
        kcal = payload.approved_kcal_target
        if kcal is not None:
            gender = getattr(owner.profile, "gender", None) if owner.profile else None
            floor = guardrails.min_kcal_for(gender)
            if kcal < floor or kcal > 4000:
                raise HTTPException(
                    422,
                    f"Mức calo chỉ định ({kcal} kcal) phải nằm trong khoảng [{floor}, 4000] kcal.",
                )

        old_actives = (
            db.query(MedicalNutritionDirective)
            .filter(
                MedicalNutritionDirective.user_id == owner.id,  # type: ignore[arg-type]
                MedicalNutritionDirective.status == "ACTIVE",  # type: ignore[arg-type]
            )
            .with_for_update()
            .all()
        )
        for old_dir in old_actives:
            old_dir.status = "SUPERSEDED"  # type: ignore[assignment]
        db.flush()

        max_ver = (
            db.query(func.max(MedicalNutritionDirective.version))
            .filter(MedicalNutritionDirective.user_id == owner.id)  # type: ignore[arg-type]
            .scalar()
        )
        next_ver = int(max_ver or 0) + 1

        active_plan = (
            db.query(NutritionPlan)
            .filter(
                NutritionPlan.user_id == owner.id,  # type: ignore[arg-type]
                NutritionPlan.status == "ACTIVE",  # type: ignore[arg-type]
            )
            .order_by(NutritionPlan.version.desc())
            .with_for_update()
            .first()
        )

        keep_current = (
            decision == "APPROVED"
            and str(review.trigger_type) in ("CHECKIN", "MISSED_CHECKIN")
            and kcal is None
            and not payload.invalidate_current_plan
            and active_plan is not None
        )
        if keep_current and active_plan is not None and active_plan.created_at is not None:
            valid_from = min(now, active_plan.created_at)
        elif active_plan is not None and active_plan.created_at is not None:
            valid_from = max(now, active_plan.created_at + timedelta(microseconds=1))
        else:
            valid_from = now

        exp_days = payload.expires_days or settings.MEDICAL_DIRECTIVE_DEFAULT_DAYS
        new_directive = MedicalNutritionDirective(
            user_id=owner.id,
            version=next_ver,
            status="ACTIVE",
            user_submitted_snapshot=dict(review.user_submitted or {}),
            approved_kcal_target=kcal,
            guideline_notes=(payload.guideline_notes or "").strip() or None,
            macro_reference_notes=(payload.macro_reference_notes or "").strip() or None,
            source_reference=(payload.source_reference or "").strip() or None,
            is_doctor_ordered=bool(payload.is_doctor_ordered),
            plan_valid_from=valid_from,
            approved_by=actor.id,
            approved_at=now,
            expires_at=now + timedelta(days=exp_days),
        )
        db.add(new_directive)
        db.flush()

        if kcal is not None and owner.profile is not None:
            owner.profile.daily_calorie_target = kcal  # type: ignore[assignment]
            from app.services import training_energy
            training_energy.adopt_directive(db, owner, kcal)

        review.directive_id = new_directive.id  # type: ignore[assignment]
        review.status = decision  # type: ignore[assignment]
        review.reviewer_note = note_clean  # type: ignore[assignment]
        review.reviewed_by = actor.id  # type: ignore[assignment]
        review.reviewed_at = now  # type: ignore[assignment]

    if payload.clinical_profile and decision in ('APPROVED', 'ADJUSTED'):
        confirmed = reviewed_health.prepare(db, owner, actor, payload.clinical_profile,
            [d.id for d in documents if d.is_active])
        review.document_assessment = {**(review.document_assessment or {}), 'clinical_profile': confirmed,
            'document_ids': confirmed['document_ids'], 'nutrition_notes': confirmed['nutrition_notes'],
            'exercise_notes': confirmed['exercise_notes'], 'published_at': confirmed['published_at']}

    # Khóa các tệp chuyên viên đã xem vào đúng hồ sơ vừa quyết định.
    for document in documents:
        if document.review_id is None:
            document.review_id = review.id

    # AuditLog KHÔNG chứa nội dung y tế (không lưu ghi chú, kcal, chẩn đoán)
    write_audit(
        db,
        actor.id,
        "DECIDE_MEDICAL_REVIEW",
        "medical_reviews",
        str(review.id),
        after={
            "decision": decision,
            "review_id": str(review.id),
            "directive_id": str(review.directive_id) if review.directive_id else None,
        },
    )
    db.commit()
    db.refresh(review)
    if new_directive is not None:
        db.refresh(new_directive)

    if documents and decision in ("APPROVED", "ADJUSTED"):
        background_tasks.add_task(medical_documents.enqueue_after_review, owner.id, review.id)
    return ExpertMedicalDecisionOut(
        id=review.id,  # type: ignore[arg-type]
        status=str(review.status),
        reviewer_note=review.reviewer_note,  # type: ignore[arg-type]
        directive_id=review.directive_id,  # type: ignore[arg-type]
        directive=new_directive,  # type: ignore[arg-type]
        reviewed_at=review.reviewed_at,  # type: ignore[arg-type]
    )


# ---------- Quy trình duyệt lộ trình AI cấp 2 (HITL) ----------

def _validate_draft_plan(
    db: Session,
    owner: User,
    content: dict[str, Any] | None,
    target_kcal: int,
) -> dict[str, Any]:
    """Kiểm tra lại toàn bộ kcal, dị ứng, nhóm không ăn và ràng buộc y tế cho lộ trình dự thảo."""
    from dataclasses import replace

    gp = replace(guardrails.profile_from_user(owner), daily_kcal_target=int(target_kcal))
    metric = body_metrics.latest_body_metric(db, owner.id)
    weight_kg = float(metric.weight_kg) if metric and metric.weight_kg is not None else None
    exercises_catalog = plan_generator.load_exercises_catalog(db)

    ok, reasons, _ = guardrails.validate_plan_for_activation(
        content,
        gp,
        target_kcal=int(target_kcal),
        exercises_catalog=exercises_catalog,
        weight_kg=weight_kg,
        check_deviation=True,
        allow_exercise_fallback=False,
    )
    reasons_list = list(reasons or [])
    directive = plan_access.valid_active_directive(db, owner.id)
    if directive and directive.approved_kcal_target is not None and int(target_kcal) != int(directive.approved_kcal_target):
        reasons_list.append({"level": "DANGER", "code": "DIRECTIVE_KCAL_MISMATCH",
                             "message": "Mức năng lượng khác chỉ định cấp 1; cần cập nhật chỉ định trước.", "context": "Chỉ định y tế"})

    info = getattr(owner, "profile", None)
    dislikes = food_preferences.normalize_valid_codes(food_preferences.with_items(
        getattr(info, "food_dislikes", None), getattr(info, "food_dislike_items", None)))
    days = (content or {}).get("days") if isinstance(content, dict) else []
    if dislikes and isinstance(days, list):
        for day_idx, day in enumerate(days, start=1):
            for _meal_idx, meal_name, matched_codes in food_preferences.check_day_dislike_violations(day, dislikes):
                labels = ", ".join(food_preferences.label_of(c) for c in matched_codes)
                reasons_list.append({
                    "level": "DANGER",
                    "code": "FOOD_DISLIKE_VIOLATION",
                    "message": f"Ngày {day_idx}: món '{meal_name}' thuộc nhóm Không ăn ({labels}).",
                    "context": f"Ngày {day_idx}",
                })

    warnings = guardrails.check_plan(content or {}, gp)
    return {
        "ok": bool(ok) and len(reasons_list) == 0,
        "reasons": reasons_list,
        "warnings": warnings,
    }


def _merge_exercise_edit(old_day: Any, edited: dict[str, Any], day_number: int) -> dict[str, Any]:
    """Không đổi gì thì giữ nguyên chi tiết hoạt động/ngày nghỉ; có đổi thì dùng giá trị chuyên viên nhập."""
    old = old_day.get("exercise") if isinstance(old_day, dict) else None
    if isinstance(old, dict) and all(old.get(k) == edited[k] for k in ("name", "duration_min", "calories_kcal")):
        return old
    if edited["duration_min"] < 1 or edited["calories_kcal"] < 1:
        raise HTTPException(422, f"Ngày {day_number}: bài tập đã sửa phải có số phút và kcal lớn hơn 0.")
    return edited


def _recompute_edited_meta(owner: User, content: dict[str, Any]) -> dict[str, Any]:
    """Cập nhật lại metadata 30% sở thích / đa dạng 7 ngày sau khi chuyên viên sửa lộ trình."""
    info = getattr(owner, "profile", None)
    gp = guardrails.profile_from_user(owner)
    raw_dislikes = food_preferences.normalize_valid_codes(food_preferences.with_items(
        getattr(info, "food_dislikes", None), getattr(info, "food_dislike_items", None)))
    raw_prefs = food_preferences.normalize_valid_codes(getattr(info, "food_preferences", None))
    active_prefs, pref_reasons = food_preferences.filter_conflicting_preferences(
        raw_prefs, gp.allergens, raw_dislikes,
    )
    ex_prefs = list(getattr(info, "exercise_preferences", None) or []) + list(
        getattr(info, "custom_exercise_preferences", None) or []
    )
    old_meta = content.get("meta") if isinstance(content.get("meta"), dict) else {}
    return food_preferences.compute_plan_meta(
        list(content.get("days") or []),
        active_food_prefs=active_prefs,
        exercise_prefs=ex_prefs,
        dislike_violations_fixed=int(old_meta.get("dislike_violations_fixed") or 0),
        fallback_used=bool(old_meta.get("fallback_used", False)),
        reasons=pref_reasons,
    )


def _build_plan_review_detail(db: Session, plan: NutritionPlan, owner: User) -> ExpertPlanReviewDetailOut:
    metric = body_metrics.latest_body_metric(db, owner.id)
    info = owner.profile
    content = dict(plan.content or {}) if isinstance(plan.content, dict) else {}
    days = content.get("days") if isinstance(content.get("days"), list) else []
    directive = plan_access.active_directive(db, owner.id)
    validation = _validate_draft_plan(db, owner, content, int(plan.daily_kcal_target))

    return ExpertPlanReviewDetailOut(
        id=plan.id,  # type: ignore[arg-type]
        version=int(plan.version),
        status=str(plan.status),
        goal=str(plan.goal),
        daily_kcal_target=int(plan.daily_kcal_target),
        days_count=len(days) if days else 7,
        has_medical_review_consent=True,
        health_summary=_anonymized_health_summary(owner),
        expert_edited=bool(getattr(plan, "expert_edited", False)),
        expert_review_note=getattr(plan, "expert_review_note", None),
        created_at=plan.created_at,  # type: ignore[arg-type]
        reviewed_at=getattr(plan, "reviewed_at", None),
        gender=getattr(info, "gender", None),
        age_range=_age_range_from_birth(getattr(info, "birth_date", None)),
        height_cm=float(metric.height_cm) if metric and metric.height_cm is not None else None,
        weight_kg=float(metric.weight_kg) if metric and metric.weight_kg is not None else None,
        content=content,
        meta=content.get("meta") if isinstance(content.get("meta"), dict) else None,
        active_directive=directive,  # type: ignore[arg-type]
        validation=ExpertPlanValidationOut(**validation),
    )


@router.get("/plan-reviews", response_model=list[ExpertPlanReviewListOut])
def list_expert_plan_reviews(
    status: str = Query(
        "PENDING_EXPERT_REVIEW",
        pattern="^(PENDING_EXPERT_REVIEW|ACTIVE|CANCELLED|ALL)$",
    ),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = expert_only,
):
    """Hàng đợi lộ trình AI do người dùng thuộc diện kiểm soát y tế tạo (ẩn danh hoàn toàn PII)."""
    q = (
        db.query(NutritionPlan, User)
        .join(User, User.id == NutritionPlan.user_id)
        .filter(
            (NutritionPlan.status == "PENDING_EXPERT_REVIEW")  # type: ignore[arg-type]
            | (NutritionPlan.reviewed_by.isnot(None))  # type: ignore[union-attr]
        )
    )
    if status != "ALL":
        q = q.filter(NutritionPlan.status == status)  # type: ignore[arg-type]
    rows = q.order_by(NutritionPlan.created_at.desc(), NutritionPlan.version.desc()).limit(limit).all()

    out: list[ExpertPlanReviewListOut] = []
    for plan, owner in rows:
        has_med_consent = not plan_access.is_under_medical_control(db, owner) or consent.has_consent(db, owner.id, "MEDICAL_REVIEW")
        content = plan.content if isinstance(plan.content, dict) else {}
        days = content.get("days") if isinstance(content.get("days"), list) else []
        out.append(
            ExpertPlanReviewListOut(
                id=plan.id,  # type: ignore[arg-type]
                version=int(plan.version),
                status=str(plan.status),
                goal=str(plan.goal),
                daily_kcal_target=int(plan.daily_kcal_target),
                days_count=len(days) if days else 7,
                has_medical_review_consent=has_med_consent,
                health_summary=_anonymized_health_summary(owner) if has_med_consent else {},
                expert_edited=bool(getattr(plan, "expert_edited", False)),
                expert_review_note=getattr(plan, "expert_review_note", None),
                created_at=plan.created_at,  # type: ignore[arg-type]
                reviewed_at=getattr(plan, "reviewed_at", None),
            )
        )
    return out


@router.get("/plan-reviews/{plan_id}", response_model=ExpertPlanReviewDetailOut)
def get_expert_plan_review_detail(
    plan_id: UUID,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Xem chi tiết lộ trình AI nháp kèm kết quả kiểm tra an toàn từ Backend."""
    plan = db.query(NutritionPlan).filter(NutritionPlan.id == plan_id).first()  # type: ignore[arg-type]
    if plan is None:
        raise HTTPException(404, "Không tìm thấy lộ trình cần duyệt.")
    if plan.content.get("medical_directive_id") and not consent.has_consent(db, plan.user_id, "MEDICAL_REVIEW"):
        raise HTTPException(
            403,
            "Người dùng chưa cấp hoặc đã rút đồng ý cho phép chuyên gia xem hồ sơ y tế (MEDICAL_REVIEW).",
        )
    owner = db.query(User).filter(User.id == plan.user_id).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy chủ sở hữu lộ trình.")

    write_audit(
        db,
        actor.id,
        "VIEW_EXPERT_PLAN_REVIEW",
        "nutrition_plans",
        str(plan.id),
        after={"plan_id": str(plan.id), "status": str(plan.status)},
    )
    db.commit()
    return _build_plan_review_detail(db, plan, owner)


class ExpertMealLookupIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.post("/plan-reviews/{plan_id}/meal-lookup")
def expert_meal_lookup(
    plan_id: UUID,
    payload: ExpertMealLookupIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Chuyên viên gõ tên món khi sửa lộ trình → tra kho dữ liệu lấy sẵn kcal và
    cảnh báo dị ứng (ĐỎ) / bệnh nền (CAM) theo hồ sơ người dùng, trước khi điền tay."""
    plan = db.query(NutritionPlan).filter(NutritionPlan.id == plan_id).first()  # type: ignore[arg-type]
    if plan is None:
        raise HTTPException(404, "Không tìm thấy lộ trình cần duyệt.")
    owner = db.query(User).filter(User.id == plan.user_id).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy chủ sở hữu lộ trình.")
    name = payload.name.strip()
    items, source, matched = custom_plan_meal._store_components(db, owner, name)
    ai_error = None
    if items is None:
        # Không có trong kho → để AI ước tính thông tin dinh dưỡng liên quan.
        try:
            items = custom_plan_meal._components_from_ai(owner, name)
            source = "AI ước tính"
        except Exception as exc:  # AI/Ollama lỗi hoặc không phải món ăn
            items = None
            ai_error = str(exc)
    kcal = portion.totals(items)["energy_kcal"] if items else None
    warnings = guardrails.check_food_text(name, guardrails.profile_from_user(owner))
    return {"name": name, "found": items is not None, "source": source,
            "matched_name": matched, "kcal": kcal, "warnings": warnings,
            "ai_error": ai_error}


@router.put("/plan-reviews/{plan_id}", response_model=ExpertPlanReviewDetailOut)
def update_expert_plan_review(
    plan_id: UUID,
    payload: ExpertPlanReviewUpdateIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Chuyên viên chỉnh sửa món ăn / kcal / bài tập của lộ trình nháp rồi chạy kiểm tra lại an toàn."""
    meta = db.query(NutritionPlan.id, NutritionPlan.user_id).filter(NutritionPlan.id == plan_id).first()  # type: ignore[arg-type]
    if meta is None:
        raise HTTPException(404, "Không tìm thấy lộ trình cần chỉnh sửa.")
    if str(meta[1]) == str(actor.id):
        raise HTTPException(403, "EXPERT không được tự chỉnh sửa/duyệt lộ trình của chính mình.")

    owner = db.query(User).filter(User.id == meta[1]).with_for_update(of=User).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy chủ sở hữu lộ trình.")
    db.refresh(owner)

    plan = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.id == plan_id)  # type: ignore[arg-type]
        .with_for_update(of=NutritionPlan)
        .first()
    )
    if plan is None:
        raise HTTPException(404, "Không tìm thấy lộ trình.")
    if str(plan.status) != "PENDING_EXPERT_REVIEW":
        raise HTTPException(409, "Chỉ có thể chỉnh sửa lộ trình đang chờ duyệt cấp 2.")
    if plan_access.is_under_medical_control(db, owner) and not consent.has_consent(db, owner.id, "MEDICAL_REVIEW"):
        raise HTTPException(403, "Người dùng đã rút đồng ý MEDICAL_REVIEW.")

    content = dict(plan.content or {}) if isinstance(plan.content, dict) else {}
    existing_days = content.get("days") if isinstance(content.get("days"), list) else []
    if len(payload.days) != len(existing_days):
        raise HTTPException(
            422,
            f"Số ngày chỉnh sửa ({len(payload.days)}) phải khớp số ngày hiện có ({len(existing_days)}).",
        )

    next_target = int(payload.daily_kcal_target) if payload.daily_kcal_target is not None else int(plan.daily_kcal_target)
    gender = getattr(owner.profile, "gender", None) if owner.profile else None
    floor = guardrails.min_kcal_for(gender)
    if next_target < floor or next_target > 4000:
        raise HTTPException(422, f"Mức calo mục tiêu ({next_target} kcal) phải nằm trong khoảng [{floor}, 4000] kcal.")

    normalized_days = []
    for idx, d in enumerate(payload.days, start=1):
        day_dict = d.model_dump()
        day_dict["day"] = idx
        day_dict["exercise"] = _merge_exercise_edit(existing_days[idx - 1], day_dict["exercise"], idx)
        normalized_days.append(day_dict)
    content["days"] = normalized_days
    content["meta"] = _recompute_edited_meta(owner, content)

    plan.content = content  # type: ignore[assignment]
    plan.daily_kcal_target = next_target  # type: ignore[assignment]
    plan.expert_edited = True  # type: ignore[assignment]
    if payload.expert_review_note is not None:
        plan.expert_review_note = payload.expert_review_note.strip() or None  # type: ignore[assignment]

    val = _validate_draft_plan(db, owner, content, next_target)
    write_audit(
        db,
        actor.id,
        "EDIT_EXPERT_PLAN_REVIEW",
        "nutrition_plans",
        str(plan.id),
        after={"plan_id": str(plan.id), "validation_ok": val["ok"]},
    )
    db.commit()
    db.refresh(plan)
    return _build_plan_review_detail(db, plan, owner)


@router.post("/plan-reviews/{plan_id}/approve", response_model=ExpertPlanReviewDetailOut)
def approve_expert_plan_review(
    plan_id: UUID,
    payload: ExpertPlanReviewApproveIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Chuyên viên phê duyệt cuối: kiểm tra an toàn lần cuối, kích hoạt ACTIVE và mở đợt check-in."""
    meta = db.query(NutritionPlan.id, NutritionPlan.user_id).filter(NutritionPlan.id == plan_id).first()  # type: ignore[arg-type]
    if meta is None:
        raise HTTPException(404, "Không tìm thấy lộ trình cần phê duyệt.")
    if str(meta[1]) == str(actor.id):
        raise HTTPException(403, "EXPERT không được tự duyệt lộ trình của chính mình.")

    owner = db.query(User).filter(User.id == meta[1]).with_for_update(of=User).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy chủ sở hữu lộ trình.")
    db.refresh(owner)

    plan = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.id == plan_id)  # type: ignore[arg-type]
        .with_for_update(of=NutritionPlan)
        .first()
    )
    if plan is None:
        raise HTTPException(404, "Không tìm thấy lộ trình.")
    if str(plan.status) != "PENDING_EXPERT_REVIEW":
        raise HTTPException(409, "Lộ trình này đã được xử lý trước đó.")

    access = plan_access.get_plan_access(db, owner)
    if not access["can_generate"]:
        raise HTTPException(
            403,
            access["message"] or "Hồ sơ không còn đủ điều kiện phê duyệt y tế để kích hoạt lộ trình.",
        )

    directive = plan_access.valid_active_directive(db, owner.id)
    if plan_access.is_under_medical_control(db, owner) and not medical_documents.matches_directive(plan.content, directive):
        raise HTTPException(409, "Lộ trình không khớp phiên bản chỉ định đã duyệt. Cần tạo lại bản nháp.")
    val = _validate_draft_plan(db, owner, plan.content, int(plan.daily_kcal_target))
    if not val["ok"]:
        msg = "; ".join(r["message"] for r in val["reasons"][:4]) or "Lộ trình chưa đạt kiểm tra an toàn."
        raise HTTPException(422, f"Lộ trình chưa đạt kiểm tra an toàn: {msg}")

    cfg = (plan.content or {}).get('program_config') or {}
    from app.services import medical_records
    if cfg.get('medical_records_version') and cfg['medical_records_version'] != medical_records.version_token(db, owner):
        raise HTTPException(409, 'Hồ sơ tham khảo vừa thay đổi. Cần tạo lại bản nháp trước khi duyệt.')
    active = db.query(NutritionPlan).filter(NutritionPlan.user_id == owner.id, NutritionPlan.status == 'ACTIVE').first()
    if 'expected_active_plan_id' in cfg and str(active.id if active else None) != str(cfg['expected_active_plan_id']):
        raise HTTPException(409, 'Lộ trình đang chạy đã thay đổi. Cần tạo lại bản nháp.')
    adjustment = None
    if cfg.get('adjustment_checkin_id'):
        adjustment = db.query(PlanCheckin).filter(PlanCheckin.id == UUID(cfg['adjustment_checkin_id']), PlanCheckin.user_id == owner.id).with_for_update().first()
        if not adjustment or adjustment.status != 'COMPLETED' or adjustment.decision is not None or adjustment.recommendation != cfg.get('expected_recommendation') or adjustment.proposed_kcal_target != cfg.get('expected_proposed_kcal'):
            raise HTTPException(409, 'Kỳ check-in đã thay đổi. Cần tạo lại bản nháp điều chỉnh.')
        series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == adjustment.series_id).with_for_update().one()
        if series.status != 'ACTIVE' or adjustment.period_number >= len(plan_checkin.period_lengths(series)):
            raise HTTPException(409, 'Chương trình đã kết thúc hoặc đến kỳ cuối.')

    today = date.today()
    now = datetime.now(timezone.utc)
    old_actives = (
        db.query(NutritionPlan)
        .filter(
            NutritionPlan.user_id == owner.id,  # type: ignore[arg-type]
            NutritionPlan.status == "ACTIVE",  # type: ignore[arg-type]
            NutritionPlan.id != plan.id,  # type: ignore[arg-type]
        )
        .with_for_update()
        .all()
    )
    for old_p in old_actives:
        old_p.status = "REVISED"  # type: ignore[assignment]
        old_p.end_date = max(old_p.start_date, today - timedelta(days=1))  # type: ignore[assignment]
    # Gỡ ACTIVE cũ trước: PostgreSQL kiểm tra unique index ngay trong từng UPDATE.
    db.flush()

    span_days = max(6, (plan.end_date - plan.start_date).days) if (plan.start_date and plan.end_date) else 29
    plan.status = "ACTIVE"  # type: ignore[assignment]
    plan.start_date = today  # type: ignore[assignment]
    plan.end_date = today + timedelta(days=span_days)  # type: ignore[assignment]
    plan.reviewed_by = actor.id  # type: ignore[assignment]
    plan.reviewed_at = now  # type: ignore[assignment]
    if payload.expert_review_note is not None:
        plan.expert_review_note = payload.expert_review_note.strip() or None  # type: ignore[assignment]
    if owner.profile is not None:
        owner.profile.daily_calorie_target = int(plan.daily_kcal_target)  # type: ignore[assignment]
    from app.services import training_energy
    training_energy.adopt_approved_plan(db, owner, plan)

    db.flush()
    cfg = (plan.content or {}).get("program_config") if isinstance(plan.content, dict) else None
    cfg = cfg if isinstance(cfg, dict) else {}
    if adjustment is not None:
        plan.start_date = plan_checkin.period_start(series, adjustment.period_number + 1) if series.period_days else today
        plan.end_date = series.planned_end_date
        adjustment.adjusted_plan_id = plan.id
        adjustment.adjustment_applied_at = now
        adjustment.decision = 'APPLY_ADJUSTMENT'
        adjustment.decision_at = now
        plan_checkin.create_next_period(db, owner, adjustment, plan, today=today)
    else:
        plan_checkin.start_new_series(
            db,
            owner,
            plan,
            today=today,
            duration_months=int(cfg.get("duration_months") or 3),
            checkin_count=cfg.get("checkin_count"),
            baseline_weight_kg=cfg.get("baseline_weight_kg"),
            target_weight_kg=cfg.get("target_weight_kg"),
            goal_weeks=cfg.get("goal_weeks"),
            goal_risk_level=cfg.get("goal_risk_level"),
            risk_accepted=bool(cfg.get("risk_accepted")),
        )
    write_audit(
        db,
        actor.id,
        "APPROVE_EXPERT_PLAN_REVIEW",
        "nutrition_plans",
        str(plan.id),
        after={"plan_id": str(plan.id), "expert_edited": bool(plan.expert_edited)},
    )
    db.commit()
    db.refresh(plan)
    return _build_plan_review_detail(db, plan, owner)


@router.post("/plan-reviews/{plan_id}/reject", response_model=ExpertPlanReviewDetailOut)
def reject_expert_plan_review(
    plan_id: UUID,
    payload: ExpertPlanReviewRejectIn,
    db: Session = Depends(get_db),
    actor: User = expert_only,
):
    """Chuyên viên từ chối lộ trình nháp để yêu cầu AI/người dùng tạo lại bản khác."""
    meta = db.query(NutritionPlan.id, NutritionPlan.user_id).filter(NutritionPlan.id == plan_id).first()  # type: ignore[arg-type]
    if meta is None:
        raise HTTPException(404, "Không tìm thấy lộ trình cần từ chối.")
    if str(meta[1]) == str(actor.id):
        raise HTTPException(403, "EXPERT không được tự xử lý lộ trình của chính mình.")

    owner = db.query(User).filter(User.id == meta[1]).with_for_update(of=User).first()  # type: ignore[arg-type]
    if owner is None:
        raise HTTPException(404, "Không tìm thấy chủ sở hữu lộ trình.")
    db.refresh(owner)

    plan = (
        db.query(NutritionPlan)
        .filter(NutritionPlan.id == plan_id)  # type: ignore[arg-type]
        .with_for_update(of=NutritionPlan)
        .first()
    )
    if plan is None:
        raise HTTPException(404, "Không tìm thấy lộ trình.")
    if str(plan.status) != "PENDING_EXPERT_REVIEW":
        raise HTTPException(409, "Lộ trình này đã được xử lý trước đó.")

    now = datetime.now(timezone.utc)
    plan.status = "CANCELLED"  # type: ignore[assignment]
    plan.expert_review_note = payload.expert_review_note.strip()  # type: ignore[assignment]
    plan.reviewed_by = actor.id  # type: ignore[assignment]
    plan.reviewed_at = now  # type: ignore[assignment]
    write_audit(
        db,
        actor.id,
        "REJECT_EXPERT_PLAN_REVIEW",
        "nutrition_plans",
        str(plan.id),
        after={"plan_id": str(plan.id), "status": "CANCELLED"},
    )
    db.commit()
    db.refresh(plan)
    return _build_plan_review_detail(db, plan, owner)



@router.get("/documents/{doc_id}/title-translation")
def translate_pending_document_title(
    doc_id: UUID,
    language: str = Query(..., pattern="^(en|zh)$"),
    db: Session = Depends(get_db),
    _: User = expert_only,
):
    """Local machine translation of pending titles for authorized reviewers. Original retained."""
    from app.services.article_translation import translate_article
    doc = db.query(Document).filter(Document.id == doc_id, Document.status == status, Document.deleted_at.is_(None)).first()
    if doc is None:
        raise HTTPException(404, "Document not found")
    title = doc.title
    db.rollback()
    try:
        fields = translate_article({"title": title}, language)
    except Exception as exc:
        raise HTTPException(503, "Translation unavailable") from exc
    return {"language": language, "machine_translated": True, "reviewed": False, **fields}


# ---------- Duyệt yêu cầu đổi thời gian lộ trình ----------
class DurationReviewIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


@router.get("/duration-requests")
def list_duration_requests(
    db: Session = Depends(get_db),
    _: User = expert_only,
):
    """Yêu cầu đổi thời gian đang chờ duyệt (ẩn danh, chỉ số liệu cần thiết để duyệt)."""
    rows = (
        db.query(PlanCheckinSeries)
        .filter(PlanCheckinSeries.change_status == "PENDING")  # type: ignore
        .order_by(PlanCheckinSeries.requested_at.asc())  # type: ignore
        .limit(100)
        .all()
    )
    from app.services import plan_remaining

    def kcal(row):
        current = db.query(PlanCheckin).filter(PlanCheckin.series_id == row.id).order_by(PlanCheckin.period_number.desc()).first()
        plan = db.get(NutritionPlan, current.plan_id) if current else None
        if plan is None:
            return None, None
        user = db.get(User, row.user_id)
        proposed = int(plan.daily_kcal_target) if str(row.goal) == "MEDICAL" else plan_remaining.proposed_target(db, user, row, plan)
        return int(plan.daily_kcal_target), proposed

    return [
        {
            **dict(zip(("current_kcal_target", "proposed_kcal_target"), kcal(row))),
            "series_id": row.id,
            "goal": row.goal,
            "start_weight_kg": float(row.start_weight_kg) if row.start_weight_kg is not None else None,
            "target_weight_kg": float(row.target_weight_kg) if row.target_weight_kg is not None else None,
            "current_weight_kg": float(row.requested_weight_kg) if row.requested_weight_kg is not None else None,
            "old_goal_weeks": row.goal_weeks,
            "requested_remaining_weeks": row.requested_weeks,
            "risk_level": row.requested_risk_level,
            "requested_at": row.requested_at,
        }
        for row in rows
    ]


def _pending_series_or_404(db: Session, series_id: UUID) -> PlanCheckinSeries:
    meta = db.query(PlanCheckinSeries.user_id).filter(PlanCheckinSeries.id == series_id).first()
    if meta is not None:
        db.query(User.id).filter(User.id == meta[0]).with_for_update().one()
    series = db.query(PlanCheckinSeries).filter(PlanCheckinSeries.id == series_id).with_for_update().first()  # type: ignore
    if series is None:
        raise HTTPException(404, "Không tìm thấy yêu cầu.")
    return series


@router.post("/duration-requests/{series_id}/approve")
def approve_duration_request(
    series_id: UUID, payload: DurationReviewIn, background_tasks: BackgroundTasks,
    db: Session = Depends(get_db), actor: User = expert_only,
):
    from app.services import plan_change, plan_progress, plan_remaining
    series = _pending_series_or_404(db, series_id)
    if series.user_id == actor.id:
        raise HTTPException(403, 'EXPERT không được tự xử lý yêu cầu đổi thời gian của mình.')
    try:
        plan_change.approve(series, actor.id, payload.note, today=plan_progress.today_vn(), db=db)
    except plan_change.ChangeError as exc:
        raise HTTPException(409, str(exc)) from exc
    write_audit(db, actor.id, "APPROVE_DURATION_CHANGE", "plan_checkin_series", str(series.id),
                after={"goal_weeks": series.goal_weeks})
    db.commit()
    # Sinh lại thực đơn phần còn lại ở nền để Expert không phải chờ AI
    background_tasks.add_task(plan_remaining.regenerate, series.id)
    return {"change_status": series.change_status}


@router.post("/duration-requests/{series_id}/reject")
def reject_duration_request(
    series_id: UUID, payload: DurationReviewIn,
    db: Session = Depends(get_db), actor: User = expert_only,
):
    from app.services import plan_change
    series = _pending_series_or_404(db, series_id)
    if series.user_id == actor.id:
        raise HTTPException(403, 'EXPERT không được tự xử lý yêu cầu đổi thời gian của mình.')
    try:
        plan_change.reject(series, actor.id, payload.note or "")
    except plan_change.ChangeError as exc:
        raise HTTPException(422 if "lý do" in str(exc) else 409, str(exc)) from exc
    write_audit(db, actor.id, "REJECT_DURATION_CHANGE", "plan_checkin_series", str(series.id),
                after={"note": series.change_review_note})
    db.commit()
    return {"change_status": series.change_status}

