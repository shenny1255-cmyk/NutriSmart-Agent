-- Admin quyết định ẩn câu trả lời AI gốc; nội dung vẫn giữ để kiểm toán.
ALTER TABLE chat_message_flags ADD COLUMN IF NOT EXISTS hide_ai_answer BOOLEAN NOT NULL DEFAULT FALSE;
