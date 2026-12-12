-- Trạng thái tham khảo tài liệu không thay thế trạng thái chỉ định y tế.
ALTER TABLE medical_attachments ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT TRUE;
ALTER TABLE medical_reviews ADD COLUMN IF NOT EXISTS document_assessment jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE medical_reviews DROP CONSTRAINT IF EXISTS medical_reviews_trigger_type_check;
ALTER TABLE medical_reviews ADD CONSTRAINT medical_reviews_trigger_type_check CHECK (
    trigger_type IN ('INITIAL', 'CHECKIN', 'MISSED_CHECKIN', 'PROFILE_CHANGED', 'EXPIRED', 'RESUBMIT', 'DOCUMENT_UPLOAD')
);
