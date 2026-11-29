from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.deps import get_db, require_role
from app.models import User, Document, DocChunk, CrawlSource, VisionFeedback, FewShotExample
from app.schemas import (
    DocumentOut, DocumentCreateIn, DocumentReviewIn, DocumentCategoryUpdateIn, CrawlIn, CrawlOut, CrawlPresetIn,
    DocPreviewOut, CrawlSourceOut, CrawlSourceCreateIn,
    VisionFeedbackReviewOut, VisionFeedbackReviewIn, FewShotExampleOut, FewShotExampleUpdateIn,
)
from app.services import few_shot
from app.services.audit import write_audit
from app.services.doc_upload import (
    doc_text_tu_file, LoaiFileKhongHoTro, DUOI_FILE_HO_TRO, KICH_THUOC_TOI_DA,
)
from app.services.indexer import run_indexing_pipeline, split_text

DO_DAI_NOI_DUNG_TOI_THIEU = 100
CRAWL_DISABLED_MSG = "Chức năng cào web tự động đã được tắt. Hệ thống chỉ tiếp nhận bài viết tự soạn hoặc tải lên có nguồn gốc rõ ràng."

router = APIRouter(prefix="/expert", tags=["expert"])

expert_or_admin = Depends(require_role("EXPERT", "ADMIN"))


@router.get("/vision-feedback", response_model=list[VisionFeedbackReviewOut])
def vision_feedback_queue(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), _: User = expert_or_admin):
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
    db: Session = Depends(get_db), expert: User = expert_or_admin,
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
def few_shot_store(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db), _: User = expert_or_admin):
    return db.query(FewShotExample).order_by(FewShotExample.created_at.desc()).limit(limit).all()


@router.patch("/few-shot/{example_id}", response_model=FewShotExampleOut)
def update_few_shot(
    example_id: UUID, payload: FewShotExampleUpdateIn,
    db: Session = Depends(get_db), expert: User = expert_or_admin,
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
def pending_documents(db: Session = Depends(get_db), _: User = expert_or_admin):
    """Tài liệu đang chờ duyệt."""
    return (
        db.query(Document)
        .filter(Document.status == "PENDING", Document.deleted_at.is_(None))  # type: ignore
        .order_by(Document.created_at)
        .all()
    )


@router.get("/documents/{doc_id}/preview", response_model=DocPreviewOut)
def preview_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    _: User = expert_or_admin,
):
    """Xem trước tiêu đề, nội dung bóc tách và các đoạn chunks dự kiến sẽ được index RAG."""
    doc = db.query(Document).filter(Document.id == doc_id, Document.deleted_at.is_(None)).first()  # type: ignore
    if not doc:
        raise HTTPException(404, "Không tìm thấy tài liệu")

    chunks = split_text(doc.raw_text or "", title=doc.title, source_name=doc.source_name)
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
        "estimated_chunks": estimated_chunks,
    }


@router.patch("/documents/{doc_id}/review", response_model=DocumentOut)
def review_document(
    doc_id: UUID, payload: DocumentReviewIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    actor: User = expert_or_admin,
):
    """Duyệt hoặc từ chối tài liệu. Duyệt xong mới đưa vào RAG (indexing)."""
    doc = db.query(Document).filter(Document.id == doc_id).first()  # type: ignore
    if not doc:
        raise HTTPException(404, "Không tìm thấy tài liệu")

    before = {"status": doc.status, "category_id": doc.category_id}
    doc.status = payload.status  # type: ignore
    if payload.category_id is not None:
        doc.category_id = payload.category_id
    doc.approved_by = actor.id  # type: ignore
    doc.approved_at = datetime.now(timezone.utc)  # type: ignore

    write_audit(db, actor.id, "APPROVE", "documents", str(doc_id),
                before=before, after={"status": payload.status, "category_id": doc.category_id})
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
    actor: User = expert_or_admin,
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
    actor: User = expert_or_admin,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.post("/documents/crawl-preset", response_model=CrawlOut)
def crawl_preset_documents(
    payload: CrawlPresetIn,
    db: Session = Depends(get_db),
    actor: User = expert_or_admin,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.get("/crawl-sources", response_model=list[CrawlSourceOut])
def list_crawl_sources(
    db: Session = Depends(get_db),
    _: User = expert_or_admin,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.post("/crawl-sources", response_model=CrawlSourceOut, status_code=201)
def create_crawl_source(
    payload: CrawlSourceCreateIn,
    db: Session = Depends(get_db),
    actor: User = expert_or_admin,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


@router.delete("/crawl-sources/{source_id}")
def delete_crawl_source(
    source_id: UUID,
    db: Session = Depends(get_db),
    actor: User = expert_or_admin,
):
    """Đã tắt cào web tự động."""
    raise HTTPException(410, CRAWL_DISABLED_MSG)


def luu_tai_lieu_upload(
    db: Session, actor: User, title: str, raw_text: str,
    category_id: int | None = None, source_name: str | None = None,
) -> Document:
    """Tạo tài liệu PENDING từ nội dung tải lên. Vẫn phải qua duyệt mới vào RAG."""
    tieu_de = (title or "").strip()
    if len(tieu_de) < 2:
        raise HTTPException(400, "Tiêu đề bài viết phải có ít nhất 2 ký tự.")

    nguon = (source_name or "").strip()
    if len(nguon) < 2:
        raise HTTPException(400, "Vui lòng nhập tên nguồn phát hành (vd: Viện Dinh Dưỡng Quốc Gia, Bộ Y Tế).")

    noi_dung = (raw_text or "").strip()
    if len(noi_dung) < DO_DAI_NOI_DUNG_TOI_THIEU:
        raise HTTPException(
            400,
            f"Nội dung quá ngắn ({len(noi_dung)} ký tự). Tài liệu cần ít nhất "
            f"{DO_DAI_NOI_DUNG_TOI_THIEU} ký tự để chia đoạn cho RAG. "
            "Nếu là PDF ảnh scan thì phải OCR trước."
        )

    doc = Document(
        title=tieu_de,
        category_id=category_id,
        source_name=nguon[:150],
        raw_text=noi_dung,
        status="PENDING",
        uploaded_by=actor.id,
    )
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
    actor: User = expert_or_admin,
):
    """Tạo bài viết thủ công (JSON) với tiêu đề, nguồn gốc và nội dung."""
    return luu_tai_lieu_upload(
        db, actor,
        title=payload.title,
        raw_text=payload.content,
        category_id=payload.category_id,
        source_name=payload.source_name,
    )


@router.post("/documents/upload", response_model=DocumentOut, status_code=201)
async def upload_document(
    title: str = Form(...),
    source_name: str = Form(...),
    category_id: int | None = Form(None),
    raw_text: str | None = Form(None),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    actor: User = expert_or_admin,
):
    """Tải tài liệu lên: chọn file (.txt/.md/.pdf) hoặc tự soạn nội dung, bắt buộc có nguồn."""
    noi_dung = (raw_text or "").strip()

    if file and file.filename:
        du_lieu = await file.read()
        if len(du_lieu) > KICH_THUOC_TOI_DA:
            raise HTTPException(
                413, f"File vượt quá {KICH_THUOC_TOI_DA // (1024 * 1024)} MB."
            )
        try:
            noi_dung = doc_text_tu_file(file.filename, du_lieu)
        except LoaiFileKhongHoTro as e:
            raise HTTPException(400, str(e))

    return luu_tai_lieu_upload(
        db, actor, title=title, raw_text=noi_dung,
        category_id=category_id, source_name=source_name,
    )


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
