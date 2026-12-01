-- Đánh dấu (flag) câu trả lời AI Chat cần chuyên gia dinh dưỡng kiểm duyệt / đính chính (HITL)
CREATE TABLE IF NOT EXISTS chat_message_flags (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id    BIGINT NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    session_id    UUID NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reason        VARCHAR(40) NOT NULL DEFAULT 'INACCURATE',
    user_note     TEXT,
    status        VARCHAR(20) NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING', 'RESOLVED', 'DISMISSED')),
    expert_reply  TEXT,
    expert_note   TEXT,
    add_to_rag    BOOLEAN NOT NULL DEFAULT TRUE,
    resolved_by   UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at   TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_chat_message_flags_status_created
    ON chat_message_flags (status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_chat_message_flags_message_id
    ON chat_message_flags (message_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_message_flags_active
    ON chat_message_flags (message_id)
    WHERE status IN ('PENDING', 'RESOLVED');
