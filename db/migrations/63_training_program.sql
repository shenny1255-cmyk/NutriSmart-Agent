-- Luyện tập nâng cao (tùy chọn): thiết lập của người dùng và số hiệp đã tập theo ngày.
-- Lịch và bài tập được tính từ thiết lập, không lưu.
CREATE TABLE IF NOT EXISTS training_programs (
    user_id    UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    settings   JSONB NOT NULL,
    progress   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
