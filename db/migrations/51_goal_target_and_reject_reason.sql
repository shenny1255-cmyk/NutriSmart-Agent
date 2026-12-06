-- Mục tiêu cân nặng cụ thể của chương trình + lý do từ chối tài liệu.
ALTER TABLE plan_checkin_series
    ADD COLUMN IF NOT EXISTS start_weight_kg   NUMERIC(5,2),
    ADD COLUMN IF NOT EXISTS target_weight_kg  NUMERIC(5,2),
    ADD COLUMN IF NOT EXISTS goal_weeks        SMALLINT,
    ADD COLUMN IF NOT EXISTS goal_risk_level   VARCHAR(10),
    ADD COLUMN IF NOT EXISTS risk_accepted     BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS final_weight_kg   NUMERIC(5,2);

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS reject_reason TEXT;
