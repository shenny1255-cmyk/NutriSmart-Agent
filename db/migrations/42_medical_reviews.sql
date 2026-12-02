-- Pha 1: Hàng đợi duyệt y tế (medical_reviews), chỉ định dinh dưỡng (medical_nutrition_directives)
-- và mở rộng loại đồng ý user_consents lên phiên bản 1.4.

CREATE TABLE IF NOT EXISTS medical_nutrition_directives (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    version                 INT NOT NULL DEFAULT 1,
    status                  VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                            CHECK (status IN ('ACTIVE', 'EXPIRED', 'SUPERSEDED')),
    user_submitted_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    approved_kcal_target    INT CHECK (approved_kcal_target IS NULL OR approved_kcal_target BETWEEN 1200 AND 4000),
    guideline_notes         TEXT,
    macro_reference_notes   TEXT,
    source_reference        TEXT,
    is_doctor_ordered       BOOLEAN NOT NULL DEFAULT FALSE,
    plan_valid_from         TIMESTAMPTZ NOT NULL DEFAULT now(),
    approved_by             UUID REFERENCES users(id) ON DELETE SET NULL,
    approved_at             TIMESTAMPTZ,
    expires_at              TIMESTAMPTZ NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_directives_active_user
    ON medical_nutrition_directives (user_id) WHERE status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS ix_directives_user_version
    ON medical_nutrition_directives (user_id, version DESC);

CREATE TABLE IF NOT EXISTS medical_reviews (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    series_id        UUID REFERENCES plan_checkin_series(id) ON DELETE SET NULL,
    checkin_id       UUID REFERENCES plan_checkins(id) ON DELETE SET NULL,
    trigger_type     VARCHAR(30) NOT NULL
                     CHECK (trigger_type IN ('INITIAL', 'CHECKIN', 'MISSED_CHECKIN', 'PROFILE_CHANGED', 'EXPIRED', 'RESUBMIT')),
    pending_triggers JSONB NOT NULL DEFAULT '[]'::jsonb,
    user_submitted   JSONB NOT NULL DEFAULT '{}'::jsonb,
    status           VARCHAR(20) NOT NULL DEFAULT 'PENDING'
                     CHECK (status IN ('PENDING', 'APPROVED', 'ADJUSTED', 'SEE_DOCTOR', 'CLEARED', 'SUPERSEDED')),
    submitted_hash   VARCHAR(64) NOT NULL,
    directive_id     UUID REFERENCES medical_nutrition_directives(id) ON DELETE SET NULL,
    reviewer_note    TEXT,
    reviewed_by      UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_medical_reviews_pending_user
    ON medical_reviews (user_id) WHERE status = 'PENDING';

CREATE INDEX IF NOT EXISTS ix_medical_reviews_user_created
    ON medical_reviews (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS ix_medical_reviews_status_created
    ON medical_reviews (status, created_at DESC);

ALTER TABLE user_consents DROP CONSTRAINT IF EXISTS user_consents_consent_type_check;
ALTER TABLE user_consents
    ADD CONSTRAINT user_consents_consent_type_check
    CHECK (consent_type IN ('TERMS', 'HEALTH_DATA', 'CLOUD_AI', 'MEDICAL_REVIEW', 'CLOUD_AI_MEDICAL'));
