BEGIN;
CREATE TABLE IF NOT EXISTS medical_attachments (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    review_id UUID REFERENCES medical_reviews(id) ON DELETE CASCADE,
    mime_type VARCHAR(40) NOT NULL CHECK (mime_type IN ('application/pdf', 'image/png', 'image/jpeg')),
    size_bytes INTEGER NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 10485760),
    content BYTEA NOT NULL,
    extraction JSONB NOT NULL DEFAULT '[]'::jsonb,
    extraction_status VARCHAR(24) NOT NULL DEFAULT 'UPLOADED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_medical_attachments_owner ON medical_attachments(user_id);
CREATE INDEX IF NOT EXISTS ix_medical_attachments_review ON medical_attachments(review_id);
UPDATE role_permissions SET
    can_manage_users=false, can_manage_foods=false, can_manage_categories=false,
    can_review_documents=false, can_review_plans=false, can_review_ai_chat=false,
    can_manage_permissions=false, can_review_logs=true
WHERE role='ADMIN';
UPDATE role_permissions SET
    can_manage_users=false, can_manage_permissions=false, can_review_logs=false,
    can_review_documents=true, can_review_plans=true, can_review_ai_chat=true
WHERE role='EXPERT';
COMMIT;
