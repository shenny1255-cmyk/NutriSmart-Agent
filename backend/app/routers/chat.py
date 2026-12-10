import json
import logging
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.deps import get_db, get_current_user
from app.models import User, ChatSession, ChatMessage, ChatMessageFlag, Document
from app.routers.articles import EXPERT_CORRECTION_SOURCES
from app.schemas import ChatIn, ChatMessageOut, ChatReplyOut, CitationOut, ChatFlagIn, ChatFlagSummaryOut
from app.services import llm
from app.services import retrieval
from app.services import guardrails
from app.services import topic_guard
from app.services import medical_sources
from app.services.chat_locale import refusal_for, language_instruction, service_error, localized_chat_warnings
from app.services.nutrition_context import gather_context, render_system_prompt

router = APIRouter(prefix="/chat", tags=["chat"])
log = logging.getLogger("nutrismart.chat")

HISTORY_LIMIT = 10   # số lượt gần nhất đưa lại cho model
TOP_K = 3            # số đoạn tài liệu đưa vào ngữ cảnh (rút gọn để tăng tốc)


def _chat(messages: list[dict], user: User) -> str:
    """Chat qua AI Provider Adapter (Ollama nội bộ hoặc cloud, xem services/llm.py)."""
    return llm.chat(messages, user=user, purpose="chat", ollama_model=settings.OLLAMA_CHAT_MODEL)


def _chat_stream(messages: list[dict], user: User):
    """Chat streaming qua cùng adapter với endpoint thường."""
    return llm.chat_stream(messages, user=user, purpose="chat", ollama_model=settings.OLLAMA_CHAT_MODEL)


def _in_scope(db: Session, session: ChatSession, message: str, hits: list) -> bool:
    """Chặn câu ngoài phạm vi trước khi gọi LLM (services/topic_guard.py)."""
    in_conversation = db.query(ChatMessage.id).filter(
        ChatMessage.session_id == session.id, ChatMessage.role == "assistant",  # type: ignore
    ).first() is not None
    return medical_sources.is_medical(message) or topic_guard.is_in_scope(message, has_rag_hits=bool(hits), in_conversation=in_conversation)


def _get_or_create_session(db: Session, user: User) -> ChatSession:
    """Mỗi người dùng có một phiên trò chuyện cuốn chiếu duy nhất."""
    session = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.created_at.asc())
        .first()
    )
    if session is None:
        session = ChatSession(user_id=user.id, title="Trợ lý AI")
        db.add(session)
        db.commit()
        db.refresh(session)
    return session


def _release_connection(db: Session, user: User):
    """Trả kết nối về pool trước khi chờ mạng/AI (có thể vài chục giây), tránh cạn pool.

    Nạp sẵn hồ sơ vì sau khi đóng, `user` tách khỏi session và không tải lười được nữa.
    `db` vẫn dùng tiếp được: truy vấn sau đó sẽ tự mượn kết nối mới.
    """
    guard_profile = guardrails.profile_from_user(user)  # nạp profile, bệnh nền, dị ứng
    _ = user.id
    db.close()
    return guard_profile


def _citations_by_message(db: Session, message_ids: list[int]) -> dict[int, list[CitationOut]]:
    """Nạp nguồn trích dẫn cho nhiều tin nhắn một lượt (tránh N+1)."""
    if not message_ids:
        return {}
    rows = db.execute(text("""
        SELECT mc.message_id,
               -- Bài đã gỡ/xóa hoặc bản đính chính (không có trang đọc) thì không trả id
               -- để UI khỏi mở trang 404
               CASE WHEN d.status = 'APPROVED' AND d.deleted_at IS NULL
                     AND (d.source_name IS NULL OR d.source_name <> ALL(:correction_sources))
                    THEN d.id END AS document_id,
               d.title, d.source_url, c.content
        FROM message_citations mc
        JOIN doc_chunks c ON c.id = mc.chunk_id
        JOIN documents  d ON d.id = c.document_id
        WHERE mc.message_id = ANY(:ids)
        ORDER BY mc.message_id, mc.rank
    """), {
        "ids": message_ids,
        "correction_sources": list(EXPERT_CORRECTION_SOURCES),
    }).mappings().all()

    out: dict[int, list[CitationOut]] = {}
    for r in rows:
        snippet = (r["content"] or "").strip()
        if len(snippet) > retrieval.SNIPPET_CHARS:
            snippet = snippet[:retrieval.SNIPPET_CHARS].rstrip() + "…"
        out.setdefault(r["message_id"], []).append(
            CitationOut(document_id=r["document_id"], title=r["title"], url=r["source_url"], snippet=snippet)
        )
    external_rows = db.execute(text("""
        SELECT message_id, title, url FROM chat_external_citations
        WHERE message_id = ANY(:ids) ORDER BY message_id, rank
    """), {"ids": message_ids}).mappings().all()
    for r in external_rows:
        out.setdefault(r["message_id"], []).append(CitationOut(
            title=r["title"], url=r["url"], source_type="EXTERNAL"))
    return out


def _save_external_citations(db, message_id, external):
    for rank, c in enumerate(external, 1):
        db.execute(text("""
            INSERT INTO chat_external_citations (message_id, rank, title, url)
            VALUES (:mid, :rank, :title, :url) ON CONFLICT DO NOTHING
        """), {"mid": message_id, "rank": rank, "title": c["title"], "url": c["url"]})


def _citations_for_hits(db: Session, hits: list) -> list[dict]:
    """Trích dẫn trả ngay sau khi chat; bỏ id của bản đính chính vì không có trang đọc."""
    cites = [retrieval.to_citation(h) for h in hits]
    ids = [h.document_id for h in hits if h.document_id]
    if not ids:
        return cites
    an = {
        str(row[0])
        for row in db.query(Document.id).filter(
            Document.id.in_(ids),  # type: ignore[attr-defined]
            Document.source_name.in_(EXPERT_CORRECTION_SOURCES),  # type: ignore[union-attr]
        )
    }
    return [{**c, "document_id": None} if c["document_id"] in an else c for c in cites]


def _flags_by_message(db: Session, message_ids: list[int]) -> dict[int, ChatFlagSummaryOut]:
    """Nạp trạng thái flag mới nhất cho các tin nhắn trong lịch sử chat."""
    if not message_ids:
        return {}
    rows = (
        db.query(ChatMessageFlag)
        .filter(ChatMessageFlag.message_id.in_(message_ids))  # type: ignore[arg-type]
        .order_by(ChatMessageFlag.created_at.desc())
        .all()
    )
    out: dict[int, ChatFlagSummaryOut] = {}
    for f in rows:
        mid = int(f.message_id)  # type: ignore[arg-type]
        if mid not in out:
            out[mid] = ChatFlagSummaryOut(
                id=f.id,  # type: ignore[arg-type]
                status=str(f.status),
                reason=str(f.reason),
                user_note=f.user_note,  # type: ignore[arg-type]
                hide_ai_answer=bool(f.hide_ai_answer),
                # Bản nháp / bản chờ duyệt không được lộ cho người dùng
                expert_reply=f.expert_reply if f.status == "RESOLVED" else None,  # type: ignore[arg-type]
                reject_reason=f.reject_reason if f.status == "DISMISSED" else None,  # type: ignore[arg-type]
                created_at=f.created_at,  # type: ignore[arg-type]
                resolved_at=f.resolved_at,  # type: ignore[arg-type]
            )
    return out


@router.get("/messages", response_model=list[ChatMessageOut])
def history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)  # type: ignore
        .order_by(ChatSession.created_at.asc())
        .first()
    )
    if session is None:
        return []

    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id, ChatMessage.role != "system")  # type: ignore
        .order_by(ChatMessage.id.asc())
        .all()
    )
    msg_ids = [int(m.id) for m in msgs]  # type: ignore
    # Trả kèm nguồn trích dẫn và trạng thái đính chính của chuyên gia (nếu có)
    cites = _citations_by_message(db, msg_ids)
    flags = _flags_by_message(db, msg_ids)
    return [
        ChatMessageOut(
            id=int(m.id), role=str(m.role), content="Câu trả lời AI này đã được Admin ẩn sau kiểm duyệt." if flags.get(int(m.id)) and flags[int(m.id)].hide_ai_answer else str(m.content), created_at=m.created_at,  # type: ignore
            citations=[] if flags.get(int(m.id)) and flags[int(m.id)].hide_ai_answer else cites.get(int(m.id), []),  # type: ignore
            flag=flags.get(int(m.id)),  # type: ignore
        )
        for m in msgs
    ]


@router.post("/messages/{message_id}/flag", response_model=ChatFlagSummaryOut, status_code=201)
def flag_message(
    message_id: int,
    payload: ChatFlagIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Người dùng gắn cờ câu trả lời AI chưa chuẩn để chuyên gia kiểm duyệt (HITL)."""
    row = (
        db.query(ChatMessage, ChatSession)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .filter(ChatMessage.id == message_id, ChatSession.user_id == user.id)  # type: ignore[arg-type]
        .first()
    )
    if not row:
        raise HTTPException(404, "Không tìm thấy tin nhắn trong phiên trò chuyện của bạn.")
    msg, session = row
    if str(msg.role) != "assistant":
        raise HTTPException(400, "Chỉ có thể báo cáo câu trả lời của Trợ lý AI.")

    existing = (
        db.query(ChatMessageFlag)
        .filter(
            ChatMessageFlag.message_id == message_id,  # type: ignore[arg-type]
            ChatMessageFlag.status != "DISMISSED",  # type: ignore[arg-type]
        )
        .first()
    )
    if existing:
        raise HTTPException(409, "Câu trả lời này đã được gửi chuyên gia kiểm tra hoặc đã đính chính.")

    note = (payload.user_note or "").strip() or None
    flag = ChatMessageFlag(
        message_id=int(msg.id),  # type: ignore[arg-type]
        session_id=session.id,
        user_id=user.id,
        reason=payload.reason,
        user_note=note,
        status="PENDING",
    )
    msg.flagged = True  # type: ignore
    db.add(flag)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Câu trả lời này đã được gửi chuyên gia kiểm tra hoặc đã đính chính.")
    db.refresh(flag)
    return ChatFlagSummaryOut(
        id=flag.id,  # type: ignore[arg-type]
        status=str(flag.status),
        reason=str(flag.reason),
        user_note=flag.user_note,  # type: ignore[arg-type]
        expert_reply=flag.expert_reply,  # type: ignore[arg-type]
        created_at=flag.created_at,  # type: ignore[arg-type]
        resolved_at=flag.resolved_at,  # type: ignore[arg-type]
    )


@router.post("/messages", response_model=ChatReplyOut)
def send_message(
    payload: ChatIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = _get_or_create_session(db, user)
    session_id = session.id

    # Lưu tin nhắn người dùng NGAY (kể cả khi AI lỗi vẫn còn trong lịch sử)
    db.add(ChatMessage(session_id=session.id, role="user", content=payload.message))
    db.commit()

    # Truy hồi tri thức (RAG). Không có tài liệu liên quan → hits rỗng, vẫn trả lời
    # dựa trên hồ sơ người dùng như trước.
    ctx = gather_context(db, user)
    hits = retrieval.search_chunks(db, payload.message, k=TOP_K)

    if not _in_scope(db, session, payload.message, hits):
        db.add(ChatMessage(session_id=session.id, role="assistant", content=refusal_for(payload.language)))
        db.commit()
        return ChatReplyOut(reply=refusal_for(payload.language), citations=[], warnings=[])

    recent = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id, ChatMessage.role != "system")  # type: ignore
        .order_by(ChatMessage.id.desc())
        .limit(HISTORY_LIMIT)
        .all()
    )
    recent.reverse()   # cũ -> mới

    moderation = _flags_by_message(db, [int(m.id) for m in recent])
    history_messages = [{"role": m.role, "content": m.content} for m in recent
                        if not (moderation.get(int(m.id)) and moderation[int(m.id)].hide_ai_answer)]
    guard_profile = _release_connection(db, user)

    external = medical_sources.search_external(payload.message, hits, user)
    rag_block = retrieval.render_context_block(hits)
    rag_block += medical_sources.source_instruction(payload.message, hits, external)
    # Chỉ thị dược phẩm chỉ chèn khi câu hỏi về thuốc - nó ra lệnh ghi đè lên RAG nên
    # gắn vô điều kiện sẽ làm trợ lý từ chối trả lời câu hỏi dinh dưỡng.
    system_prompt = render_system_prompt(ctx, payload.language) + rag_block + "\n" + language_instruction(payload.language)
    messages = [{"role": "system", "content": system_prompt}, *history_messages]
    # Reinforce selected language on the current turn without changing stored user text.
    if messages[-1]["role"] == "user":
        messages[-1] = {**messages[-1], "content": messages[-1]["content"] + "\n\n" + language_instruction(payload.language)}

    try:
        reply = _chat(messages, user)
    except llm.LLMError as e:
        log.warning("Chat provider failed: %s", e)
        raise HTTPException(
            503,
            service_error(payload.language),
        )

    answer = ChatMessage(session_id=session_id, role="assistant", content=reply)
    db.add(answer)
    db.flush()   # lấy answer.id để gắn trích dẫn

    for rank, hit in enumerate(hits, start=1):
        db.execute(text("""
            INSERT INTO message_citations (message_id, chunk_id, score, rank)
            VALUES (:mid, :cid, :score, :rank)
            ON CONFLICT DO NOTHING
        """), {"mid": answer.id, "cid": hit.chunk_id,
               "score": round(hit.score, 4), "rank": rank})

    _save_external_citations(db, answer.id, external)
    db.commit()

    # Guardrail chạy SAU LLM: dị nguyên trong câu trả lời, thiếu trích dẫn đã duyệt
    warnings = localized_chat_warnings(reply, guard_profile, len(hits), payload.language)

    warnings += medical_sources.missing_source_warning(payload.message, hits, external, payload.language)
    return ChatReplyOut(
        reply=reply,
        citations=[CitationOut(**c) for c in (_citations_for_hits(db, hits) + external)],
        warnings=warnings,
    )


@router.post("/stream")
def stream_message(
    payload: ChatIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Stream token phản hồi từ AI qua Server-Sent Events (SSE)."""
    session = _get_or_create_session(db, user)
    session_id = session.id

    # 1. Lưu tin nhắn người dùng
    db.add(ChatMessage(session_id=session.id, role="user", content=payload.message))
    db.commit()

    # 2. Truy hồi RAG & xây dựng System Prompt
    ctx = gather_context(db, user)
    hits = retrieval.search_chunks(db, payload.message, k=TOP_K)

    if not _in_scope(db, session, payload.message, hits):
        refusal_msg = ChatMessage(session_id=session.id, role="assistant", content=refusal_for(payload.language))
        db.add(refusal_msg)
        db.commit()
        db.refresh(refusal_msg)
        refusal_id = int(refusal_msg.id)  # type: ignore[arg-type]

        def refusal_events():
            yield f"data: {json.dumps({'token': refusal_for(payload.language)}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'done': True, 'message_id': refusal_id, 'citations': [], 'warnings': []}, ensure_ascii=False)}\n\n"
        return StreamingResponse(refusal_events(), media_type="text/event-stream")

    cites = _citations_for_hits(db, hits)
    recent = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id, ChatMessage.role != "system")  # type: ignore
        .order_by(ChatMessage.id.desc())
        .limit(HISTORY_LIMIT)
        .all()
    )
    recent.reverse()

    moderation = _flags_by_message(db, [int(m.id) for m in recent])
    history_messages = [{"role": m.role, "content": m.content} for m in recent
                        if not (moderation.get(int(m.id)) and moderation[int(m.id)].hide_ai_answer)]
    guard_profile = _release_connection(db, user)

    external = medical_sources.search_external(payload.message, hits, user)
    rag_block = retrieval.render_context_block(hits)
    rag_block += medical_sources.source_instruction(payload.message, hits, external)
    system_prompt = render_system_prompt(ctx, payload.language) + rag_block + "\n" + language_instruction(payload.language)
    messages = [{"role": "system", "content": system_prompt}, *history_messages]
    # Reinforce selected language on the current turn without changing stored user text.
    if messages[-1]["role"] == "user":
        messages[-1] = {**messages[-1], "content": messages[-1]["content"] + "\n\n" + language_instruction(payload.language)}

    def event_generator():
        full_reply = []
        try:
            for token in _chat_stream(messages, user):
                full_reply.append(token)
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        except llm.LLMError as e:
            log.warning("Chat stream provider failed: %s", e)
            yield f"data: {json.dumps({'error': service_error(payload.language)}, ensure_ascii=False)}\n\n"
            return
        except Exception as e:  # noqa: BLE001
            log.exception("Lỗi không mong muốn khi stream chat: %s", e)
            yield f"data: {json.dumps({'error': service_error(payload.language)}, ensure_ascii=False)}\n\n"
            return

        answer_id = None
        full_text = "".join(full_reply).strip()
        if full_text:
            answer = ChatMessage(session_id=session_id, role="assistant", content=full_text)
            db.add(answer)
            db.flush()
            answer_id = int(answer.id)  # type: ignore[arg-type]
            for rank, hit in enumerate(hits, start=1):
                db.execute(text("""
                    INSERT INTO message_citations (message_id, chunk_id, score, rank)
                    VALUES (:mid, :cid, :score, :rank)
                    ON CONFLICT DO NOTHING
                """), {"mid": answer.id, "cid": hit.chunk_id, "score": round(hit.score, 4), "rank": rank})
            _save_external_citations(db, answer.id, external)
            db.commit()

        # Guardrail chạy SAU LLM, gửi kèm sự kiện kết thúc
        warnings = localized_chat_warnings(full_text, guard_profile, len(hits), payload.language)
        warnings += medical_sources.missing_source_warning(payload.message, hits, external, payload.language)
        done = {"done": True, "message_id": answer_id, "citations": cites + external, "warnings": warnings}
        yield f"data: {json.dumps(done, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.delete("/messages", status_code=204)
def clear_history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Xóa toàn bộ lịch sử trò chuyện của người dùng."""
    session = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)  # type: ignore
        .first()
    )
    if session:
        db.query(ChatMessage).filter(ChatMessage.session_id == session.id).delete()  # type: ignore
        db.commit()
    return None
