-- Quy trình HITL 2 cấp cho duyệt hồ sơ & lộ trình AI:
-- 1) Thêm trạng thái PENDING_EXPERT_REVIEW vào plan_status (lộ trình AI nháp chờ chuyên viên duyệt cấp 2).
-- 2) Bổ sung dấu vết kiểm duyệt/chỉnh sửa của chuyên viên trên nutrition_plans.
-- 3) Cho phép trạng thái NEED_MORE_INFO ở medical_reviews (chuyên viên duyệt cấp 1 yêu cầu bổ sung hồ sơ).

ALTER TYPE plan_status ADD VALUE IF NOT EXISTS 'PENDING_EXPERT_REVIEW';

ALTER TABLE nutrition_plans
    ADD COLUMN IF NOT EXISTS reviewed_by        UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS reviewed_at        TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS expert_review_note TEXT,
    ADD COLUMN IF NOT EXISTS expert_edited      BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS ix_nutrition_plans_status_created
    ON nutrition_plans (status, created_at DESC);

DO $$
DECLARE
    con_name TEXT;
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'medical_reviews'
    ) THEN
        FOR con_name IN
            SELECT c.conname
            FROM pg_constraint c
            JOIN pg_class t ON t.oid = c.conrelid
            WHERE t.relname = 'medical_reviews'
              AND c.contype = 'c'
              AND pg_get_constraintdef(c.oid) ILIKE '%SEE_DOCTOR%'
        LOOP
            EXECUTE format('ALTER TABLE medical_reviews DROP CONSTRAINT IF EXISTS %I', con_name);
        END LOOP;
        ALTER TABLE medical_reviews
            ADD CONSTRAINT medical_reviews_status_check
            CHECK (status IN ('PENDING', 'APPROVED', 'ADJUSTED', 'SEE_DOCTOR', 'NEED_MORE_INFO', 'CLEARED', 'SUPERSEDED'));
    END IF;
END $$;
