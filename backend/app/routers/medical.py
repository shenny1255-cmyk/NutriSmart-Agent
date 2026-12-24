"""Hồ sơ đính kèm chỉ định y tế: chỉ chủ hồ sơ và EXPERT có đồng ý được đọc."""
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, defer
from app.deps import get_db, get_current_user, require_role
from app.models import MedicalAttachment, MedicalReview, User
from app.services import consent, medical_documents, medical_records, plan_access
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
    if user.role == 'EXPERT' and (doc.review_id is not None or _has_pending_review(db, doc.user_id)):
        _consent(db, doc.user_id)
        return doc
    raise HTTPException(404, 'Không tìm thấy tài liệu.')


def _has_pending_review(db, user_id):
    latest = plan_access.latest_medical_review(db, user_id)
    return latest is not None and latest.status == 'PENDING'


def _out(doc, review_status=None):
    # Bản gốc chuyển cho Expert; không trả chữ OCR hay nhận định AI cho người dùng.
    return dict(id=str(doc.id), review_id=str(doc.review_id) if doc.review_id else None,
                mime_type=doc.mime_type, size_bytes=doc.size_bytes,
                extraction_status='EXPERT_REVIEW', pages=[], created_at=doc.created_at, is_active=doc.is_active,
                review_status=review_status or ('PENDING' if doc.review_id else None))


@router.get('/medical/documents')
def list_documents(db: Session = Depends(get_db), user: User = user_only):
    rows = db.query(MedicalAttachment).options(defer(MedicalAttachment.content)).filter(
        MedicalAttachment.user_id == user.id,
    ).order_by(MedicalAttachment.created_at.desc()).all()
    statuses = dict(db.query(MedicalReview.id, MedicalReview.status).filter(MedicalReview.user_id == user.id).all())
    return [_out(r, statuses.get(r.review_id)) for r in rows]


def _check_can_upload(db, user):
    _consent(db, user.id)
    # Khóa tài khoản để hai lần tải song song không vượt giới hạn lưu trữ.
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()


def _store(db, user, file):
    if db.query(MedicalAttachment).filter(MedicalAttachment.user_id == user.id).count() >= 20:
        raise HTTPException(409, 'Tối đa 20 tài liệu trong hồ sơ. Xóa tệp nháp không còn dùng trước khi tải thêm.')
    data = file.file.read(medical_documents.MAX_BYTES + 1)
    mime = medical_documents.validate_file(file.filename or '', data)
    review = medical_records.queue_upload(db, user)
    row = MedicalAttachment(user_id=user.id, review_id=review.id, mime_type=mime, size_bytes=len(data), content=data,
                            extraction_status='UPLOADED', extraction=[])
    db.add(row)
    db.flush()
    write_audit(db, user.id, 'UPLOAD_MEDICAL_ATTACHMENT', 'medical_attachments', str(row.id), after={'size_bytes': len(data)})
    return row


@router.post('/medical/documents', status_code=201)
def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = user_only):
    _check_can_upload(db, user)
    row = _store(db, user, file)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.post('/medical/documents/batch', status_code=201)
def upload_documents(files: list[UploadFile] = File(...), db: Session = Depends(get_db), user: User = user_only):
    """Tải nhiều tệp một lần: tệp đạt được lưu, tệp không đạt trả về kèm lý do."""
    if len(files) > medical_documents.MAX_BATCH:
        raise HTTPException(422, f'Mỗi lần chỉ tải tối đa {medical_documents.MAX_BATCH} tệp.')
    _check_can_upload(db, user)
    rows, rejected = [], []
    for file in files:
        try:
            rows.append(_store(db, user, file))
        except HTTPException as exc:
            rejected.append({'filename': file.filename or '', 'reason': exc.detail})
    if not rows:
        raise HTTPException(422, ' '.join(f"{r['filename']}: {r['reason']}" for r in rejected))
    db.commit()
    for row in rows:
        db.refresh(row)
    return {'accepted': [_out(r) for r in rows], 'rejected': rejected}


@router.get('/medical/findings')
def read_findings(db: Session = Depends(get_db), user: User = user_only):
    """Bệnh nền / dị ứng đọc được từ hồ sơ, dùng để loại trừ khi tạo lộ trình."""
    from app.services import medical_findings
    return {**medical_findings.for_user(user), 'unread_count':0, 'review_mode':'EXPERT_DIRECT'}


@router.get('/medical/documents/{doc_id}/content')
def read_document(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = _owned(db, doc_id, user)
    extension = medical_documents.EXTENSIONS[doc.mime_type]
    write_audit(db, user.id, 'VIEW_MEDICAL_ATTACHMENT', 'medical_attachments', str(doc.id))
    db.commit()
    return Response(content=doc.content, media_type=doc.mime_type, headers={
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        'Content-Disposition': f'attachment; filename="medical-{doc.id}.{extension}"',
    })


@router.post('/medical/documents/{doc_id}/extract')
def extract_document(doc_id: UUID, db: Session = Depends(get_db), user: User = user_only):
    _owned(db,doc_id,user)
    raise HTTPException(410,'Tài liệu được gửi nguyên bản cho Expert. AI chỉ hỗ trợ trong khu vực chuyên viên.')


@router.patch('/medical/documents/{doc_id}/corrections')
def correct_document(doc_id: UUID, db: Session = Depends(get_db), user: User = user_only):
    _owned(db,doc_id,user)
    raise HTTPException(410,'Không chỉnh chữ hồ sơ bằng AI. Expert đối chiếu bản gốc khi duyệt.')


@router.delete('/medical/documents/{doc_id}', status_code=204)
def delete_draft(doc_id: UUID, db: Session = Depends(get_db), user: User = user_only):
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    doc = _owned(db, doc_id, user)
    if doc.review_id is not None:
        raise HTTPException(409, 'Chỉ xóa được tệp nháp chưa gửi duyệt.')
    db.delete(doc)
    db.commit()


class SubmitIn(BaseModel):
    document_ids: list[UUID] = Field(min_length=1, max_length=20)
    confirmed: bool
    note: str = Field(default='', max_length=1000)


@router.post('/medical/submit')
def submit(payload: SubmitIn, db: Session = Depends(get_db), user: User = user_only):
    _consent(db, user.id)
    if not payload.confirmed:
        raise HTTPException(422, 'Bạn cần kiểm tra tài liệu và xác nhận trước khi gửi.')
    user = db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    ids = set(payload.document_ids)
    docs = db.query(MedicalAttachment).options(defer(MedicalAttachment.content)).filter(
        MedicalAttachment.id.in_(ids), MedicalAttachment.user_id == user.id,
    ).with_for_update().all()
    if len(docs) != len(ids):
        raise HTTPException(409, 'Tài liệu không thuộc tài khoản hoặc đã gửi duyệt.')
    row = medical_records.queue_upload(db, user)
    row.user_submitted = plan_access.sanitize_user_submitted({'note': payload.note, 'documents_confirmed': True}, full_name=getattr(user.profile, 'full_name', None))
    if row is None:
        raise HTTPException(409, 'Không tạo được hồ sơ chờ duyệt.')
    for doc in docs:
        if doc.review_id is None:
            doc.review_id = row.id
    write_audit(db, user.id, 'SUBMIT_MEDICAL_DOCUMENTS', 'medical_reviews', str(row.id), after={'document_count': len(docs)})
    db.commit()
    return {'review_id': row.id, 'status': row.status}


class DocumentStateIn(BaseModel):
    is_active: bool


@router.patch('/medical/documents/{doc_id}')
def update_document_state(doc_id: UUID, payload: DocumentStateIn, db: Session = Depends(get_db), user: User = user_only):
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    doc = _owned(db, doc_id, user)
    doc.is_active = payload.is_active
    write_audit(db, user.id, 'SET_MEDICAL_ATTACHMENT_ACTIVE', 'medical_attachments', str(doc.id), after={'is_active': payload.is_active})
    db.commit()
    return _out(doc)


@router.get('/medical/assessments')
def assessments(db: Session = Depends(get_db), user: User = user_only):
    return medical_records.published_assessments(db, user)


@router.get('/medical/profile')
def reviewed_profile(db: Session = Depends(get_db), user: User = user_only):
    from app.services import reviewed_health
    rows = reviewed_health.history(db, user.id)
    latest = plan_access.latest_medical_review(db, user.id)
    pending = latest if latest and latest.status in ('PENDING', 'NEED_MORE_INFO', 'SEE_DOCTOR') else None
    return {'current': rows[0] if rows else None, 'history': rows,
            'pending_request': {'id': str(pending.id), 'status': pending.status,
                'note': (pending.user_submitted or {}).get('note'), 'reviewer_note': pending.reviewer_note,
                'created_at': pending.created_at} if pending else None,
            'consent_active': consent.has_consent(db, user.id, 'MEDICAL_REVIEW')}


class MedicalUpdateRequestIn(BaseModel):
    request_type: str = Field(pattern='^(ADD|CORRECT|GUIDANCE)$')
    note: str = Field(min_length=1, max_length=1000, pattern=r'\S')
    confirmed: bool
    document_ids: list[UUID] = Field(default_factory=list, max_length=20)


@router.post('/medical/requests', status_code=201)
def request_update(payload: MedicalUpdateRequestIn, db: Session = Depends(get_db), user: User = user_only):
    _consent(db, user.id)
    if not payload.confirmed:
        raise HTTPException(422, 'Cần xác nhận đồng ý gửi yêu cầu cho chuyên viên.')
    if payload.request_type == 'ADD' and not payload.document_ids:
        raise HTTPException(422, 'Cần đính kèm tài liệu khi bổ sung hồ sơ mới.')
    db.query(User).filter(User.id == user.id).with_for_update(of=User).one()
    docs = db.query(MedicalAttachment).filter(MedicalAttachment.user_id == user.id,
        MedicalAttachment.id.in_(payload.document_ids)).all() if payload.document_ids else []
    if {d.id for d in docs} != set(payload.document_ids):
        raise HTTPException(404, 'Tài liệu không thuộc tài khoản.')
    row = medical_records.queue_upload(db, user)
    if (row.user_submitted or {}).get('request_type'):
        raise HTTPException(409, 'Đã có yêu cầu cập nhật đang chờ duyệt. Hãy chờ chuyên viên xử lý.')
    row.user_submitted = {**(row.user_submitted or {}), **plan_access.sanitize_user_submitted(
        {'request_type': payload.request_type, 'note': payload.note}, full_name=getattr(user.profile, 'full_name', None))}
    for doc in docs:
        if doc.review_id is None:
            doc.review_id = row.id
    write_audit(db, user.id, 'REQUEST_MEDICAL_UPDATE', 'medical_reviews', str(row.id), after={'request_type': payload.request_type})
    db.commit()
    return {'review_id': str(row.id), 'status': row.status}


@router.post('/medical/requests/upload', status_code=201)
def upload_update_request(request_type: str = Form(...), note: str = Form(...), confirmed: bool = Form(...),
                          files: list[UploadFile] = File(...), db: Session = Depends(get_db), user: User = user_only):
    """Lưu tệp và nội dung yêu cầu cùng giao dịch; lỗi không để lại tệp gửi dở."""
    from pydantic import ValidationError
    if len(files) > medical_documents.MAX_BATCH:
        raise HTTPException(422, 'Mỗi lần chỉ tải tối đa 10 tệp.')
    _check_can_upload(db, user)
    try:
        payload = MedicalUpdateRequestIn(request_type=request_type, note=note, confirmed=confirmed,
                                         document_ids=[d.id for d in [_store(db, user, f) for f in files]])
    except ValidationError:
        raise HTTPException(422, 'Nội dung yêu cầu không hợp lệ.')
    return request_update(payload, db=db, user=user)


@router.get('/expert/medical-reviews/{review_id}/documents')
def expert_documents(review_id: UUID, db: Session = Depends(get_db), user: User = expert_only):
    review = db.get(MedicalReview, review_id)
    if review is None:
        raise HTTPException(404, 'Không tìm thấy hồ sơ.')
    _consent(db, review.user_id)
    statuses = dict(db.query(MedicalReview.id, MedicalReview.status).filter(MedicalReview.user_id == review.user_id).all())
    return [_out(doc, statuses.get(doc.review_id)) for doc in medical_documents.documents_for_review(db, review)]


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
