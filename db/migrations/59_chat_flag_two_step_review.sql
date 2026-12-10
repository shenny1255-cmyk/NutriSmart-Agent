-- Duyệt phản hồi AI hai bước: Chuyên gia từ chối hoặc sửa rồi gửi duyệt, Admin duyệt cuối (chạy lại được nhiều lần).
ALTER TABLE chat_message_flags DROP CONSTRAINT IF EXISTS chat_message_flags_status_check;
ALTER TABLE chat_message_flags ADD CONSTRAINT chat_message_flags_status_check
    CHECK (status IN ('PENDING', 'DRAFT', 'SUBMITTED', 'RETURNED', 'RESOLVED', 'DISMISSED'));

ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS rag_question  TEXT;
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS source_ids    UUID[] NOT NULL DEFAULT '{}';
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS reject_reason TEXT;   -- Chuyên gia từ chối, người dùng đọc được
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS return_reason TEXT;   -- Admin trả lại cho Chuyên gia
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS submitted_by  UUID REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS submitted_at  TIMESTAMPTZ;
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS document_id   UUID REFERENCES documents(id) ON DELETE SET NULL;

-- Mỗi câu trả lời chỉ có một báo cáo còn hiệu lực (mọi trạng thái trừ đã từ chối).
DROP INDEX IF EXISTS uq_chat_message_flags_active;
CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_message_flags_open
    ON chat_message_flags (message_id)
    WHERE status <> 'DISMISSED';
