"""Hồ sơ đính kèm chỉ định y tế: chỉ chủ hồ sơ và EXPERT có đồng ý được đọc."""
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, defer
from app.deps import get_db, get_current_user, require_role
from app.models import MedicalAttachment, MedicalReview, User
from app.services import consent, medical_documents, plan_access
from app.services.audit import write_audit

router = APIRouter(tags=['medical-documents'])
user_only = Depends(require_role('USER'))
expert_only = Depends(require_role('EXPERT'))


def _consent(db, user_id):
    if not consent.has_consent(db, user_id, 'MEDICAL_REVIEW'):
        raise HTTPException(403, 'Cần đồng ý MEDICAL_REVIEW để xử lý tài liệu.')


def _owned(db, doc_id, user):
    doc = db.query(MedicalAttachment).filter(MedicalAttachment.id == doc_id).first()
    if doc is None:
        raise HTTPException(404, 'Không tìm thấy tài liệu.')
    if user.role == 'USER' and doc.user_id == user.id:
        return doc
    if user.role == 'EXPERT' and doc.review_id is not None:
        _consent(db, doc.user_id)
        return doc
    raise HTTPException(404, 'Không tìm thấy tài liệu.')


def _out(doc):
    return dict(id=str(doc.id), review_id=str(doc.review_id) if doc.review_id else None,
                mime_type=doc.mime_type, size_bytes=doc.size_bytes,
                extraction_status=doc.extraction_status, pages=doc.extraction or [],
                created_at=doc.created_at)


@router.get('/medical/documents')
def list_documents(db: Session = Depends(get_db), user: User = user_only):
    rows = db.query(MedicalAttachment).options(defer(MedicalAttachment.content)).filter(
        MedicalAttachment.user_id == user.id,
    ).order_by(MedicalAttachment.created_at.desc()).all()
    return [_out(r) for r in rows]


@router.post('/medical/documents', status_code=201)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = user_only):
    _consent(db, user.id)
    if not plan_access.can_enter_medical_queue(user):
        raise HTTPException(403, 'Hàng đợi duyệt y tế chưa được bật cho tài khoản này.')
    # Khóa tài khoản để hai lần tải song song không vượt giới hạn lưu trữ.
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    if db.query(MedicalAttachment).filter(MedicalAttachment.user_id == user.id).count() >= 20:
        raise HTTPException(409, 'Tối đa 20 tài liệu trong hồ sơ. Xóa tệp nháp không còn dùng trước khi tải thêm.')
    data = await file.read(medical_documents.MAX_BYTES + 1)
    mime = medical_documents.validate_file(file.filename or '', data)
    row = MedicalAttachment(user_id=user.id, mime_type=mime, size_bytes=len(data), content=data,
                            extraction_status='UPLOADED', extraction=[])
    db.add(row)
    db.flush()
    write_audit(db, user.id, 'UPLOAD_MEDICAL_ATTACHMENT', 'medical_attachments', str(row.id), after={'size_bytes': len(data)})
    db.commit()
    db.refresh(row)
    return _out(row)


@router.get('/medical/documents/{doc_id}/content')
def read_document(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = _owned(db, doc_id, user)
    extension = {'application/pdf': 'pdf', 'image/jpeg': 'jpg', 'image/png': 'png'}[doc.mime_type]
    write_audit(db, user.id, 'VIEW_MEDICAL_ATTACHMENT', 'medical_attachments', str(doc.id))
    db.commit()
    return Response(content=doc.content, media_type=doc.mime_type, headers={
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        'Content-Disposition': f'attachment; filename="medical-{doc.id}.{extension}"',
    })


@router.post('/medical/documents/{doc_id}/extract')
def extract_document(doc_id: UUID, db: Session = Depends(get_db), user: User = user_only):
    _consent(db, user.id)
    doc = _owned(db, doc_id, user)
    if doc.review_id is not None:
        raise HTTPException(409, 'Tài liệu đã gửi duyệt không được thay đổi. Hãy tải bản bổ sung mới.')
    # Đọc ngoài transaction dài, sau đó khóa lại để chống thay đổi trong lúc AI chạy.
    mime, raw = doc.mime_type, bytes(doc.content)
    db.rollback()
    try:
        result = medical_documents.extract_local(mime, raw)
        state = 'EXTRACTED'
    except Exception:
        result, state = [], 'MANUAL_REQUIRED'
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    doc = db.query(MedicalAttachment).filter(MedicalAttachment.id == doc_id).with_for_update().first()
    if doc is None or doc.user_id != user.id or doc.review_id is not None:
        raise HTTPException(409, 'Tài liệu vừa thay đổi; vui lòng tải lại danh sách.')
    _consent(db, user.id)
    doc.extraction, doc.extraction_status = result, state
    db.commit()
    return _out(doc)


@router.delete('/medical/documents/{doc_id}', status_code=204)
def delete_draft(doc_id: UUID, db: Session = Depends(get_db), user: User = user_only):
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    doc = _owned(db, doc_id, user)
    if doc.review_id is not None:
        raise HTTPException(409, 'Chỉ xóa được tệp nháp chưa gửi duyệt.')
    db.delete(doc)
    db.commit()


class SubmitIn(BaseModel):
    document_ids: list[UUID] = Field(min_length=1, max_length=8)
    confirmed: bool
    note: str = Field(default='', max_length=1000)


@router.post('/medical/submit')
def submit(payload: SubmitIn, db: Session = Depends(get_db), user: User = user_only):
    _consent(db, user.id)
    if not payload.confirmed:
        raise HTTPException(422, 'Bạn cần kiểm tra tài liệu và xác nhận trước khi gửi.')
    if not plan_access.can_enter_medical_queue(user):
        raise HTTPException(403, 'Hàng đợi duyệt y tế chưa được bật cho tài khoản này.')
    user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    if not plan_access.needs_medical_review(user, db=db):
        raise HTTPException(422, 'Chọn mục tiêu Theo chỉ định y tế trong Hồ sơ trước khi gửi.')
    ids = set(payload.document_ids)
    docs = db.query(MedicalAttachment).options(defer(MedicalAttachment.content)).filter(
        MedicalAttachment.id.in_(ids), MedicalAttachment.user_id == user.id,
        MedicalAttachment.review_id.is_(None),
    ).with_for_update().all()
    if len(docs) != len(ids):
        raise HTTPException(409, 'Tài liệu không thuộc tài khoản hoặc đã gửi duyệt.')
    previous = plan_access.latest_medical_review(db, user.id)
    row = plan_access.create_or_update_pending_review(
        db, user, trigger_type='RESUBMIT' if previous and previous.status != 'PENDING' else 'INITIAL',
        user_submitted={'note': payload.note, 'documents_confirmed': True}, allow_replace_pending=False,
    )
    if row is None:
        raise HTTPException(409, 'Không tạo được hồ sơ chờ duyệt.')
    for doc in docs:
        doc.review_id = row.id
    write_audit(db, user.id, 'SUBMIT_MEDICAL_DOCUMENTS', 'medical_reviews', str(row.id), after={'document_count': len(docs)})
    db.commit()
    return {'review_id': row.id, 'status': row.status}


@router.get('/expert/medical-reviews/{review_id}/documents')
def expert_documents(review_id: UUID, db: Session = Depends(get_db), user: User = expert_only):
    review = db.get(MedicalReview, review_id)
    if review is None:
        raise HTTPException(404, 'Không tìm thấy hồ sơ.')
    _consent(db, review.user_id)
    docs = db.query(MedicalAttachment).options(defer(MedicalAttachment.content)).filter(MedicalAttachment.review_id == review_id).all()
    return [_out(doc) for doc in docs]


@router.post('/expert/medical-reviews/{review_id}/generate', status_code=202)
def retry_generation(review_id: UUID, tasks: BackgroundTasks, db: Session = Depends(get_db), user: User = expert_only):
    review = db.get(MedicalReview, review_id)
    if not review or review.status not in ('APPROVED', 'ADJUSTED'):
        raise HTTPException(409, 'Cần hồ sơ đã duyệt cấp 1 trước khi tạo nháp.')
    if review.user_id == user.id:
        raise HTTPException(403, 'Không được tự xử lý hồ sơ của mình.')
    _consent(db, review.user_id)
    latest = plan_access.latest_medical_review(db, review.user_id)
    owner = db.get(User, review.user_id)
    if latest is None or latest.id != review.id or owner is None:
        raise HTTPException(409, 'Hồ sơ này đã được thay thế; hãy mở hồ sơ mới nhất.')
    access = plan_access.get_plan_access(db, owner)
    if not access['can_generate']:
        raise HTTPException(409, access['message'] or 'Hồ sơ chưa đủ điều kiện tạo nháp.')
    tasks.add_task(medical_documents.enqueue_after_review, review.user_id, review.id)
    return {'status': 'QUEUED'}
