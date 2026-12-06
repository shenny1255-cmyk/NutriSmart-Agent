-- Bỏ bữa (kèm cảnh báo chưa đạt mục tiêu ngày) + yêu cầu đổi thời gian lộ trình chờ Expert duyệt.
ALTER TABLE plan_daily_progress
    ADD COLUMN IF NOT EXISTS skipped_items JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE plan_checkin_series
    ADD COLUMN IF NOT EXISTS change_status          VARCHAR(12),   -- NULL | PENDING | APPROVED | REJECTED
    ADD COLUMN IF NOT EXISTS requested_weeks        SMALLINT,      -- số tuần còn lại người dùng muốn
    ADD COLUMN IF NOT EXISTS requested_weight_kg    NUMERIC(5,2),  -- cân nặng hiện tại lúc yêu cầu
    ADD COLUMN IF NOT EXISTS requested_risk_level   VARCHAR(10),
    ADD COLUMN IF NOT EXISTS requested_at           TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS change_reviewed_by     UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS change_review_note     TEXT;
