import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.config import settings
from app.routers import auth, catalog, tracking, plans, chat, demo, admin, expert, vision, notifications, articles, media, sources
from app.services import plan_checkin
from app.services import llm

logger = logging.getLogger(__name__)


def _ensure_auth_schema() -> None:
    """Tự động bổ sung cột token_version và bảng PIN nếu DB deploy chưa chạy migration 33-35."""
    from sqlalchemy import text
    from app.database import engine
    statements = (
        "ALTER TABLE plan_checkin_series ADD COLUMN IF NOT EXISTS period_days JSONB",
        "ALTER TABLE plan_checkins DROP CONSTRAINT IF EXISTS plan_checkins_check",
        "ALTER TABLE plan_checkins DROP CONSTRAINT IF EXISTS plan_checkins_check1",
        "ALTER TABLE plan_checkins DROP CONSTRAINT IF EXISTS plan_checkins_period_dates_check",
        "ALTER TABLE plan_checkins ADD CONSTRAINT plan_checkins_period_dates_check CHECK (period_end >= start_date AND due_date >= period_end)",
        "ALTER TABLE plan_daily_progress DROP CONSTRAINT IF EXISTS plan_daily_progress_template_day_index_check",
        "ALTER TABLE plan_daily_progress ADD CONSTRAINT plan_daily_progress_template_day_index_check CHECK (template_day_index BETWEEN 0 AND 359)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INT NOT NULL DEFAULT 1",
        "ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_preferences JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_dislikes JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS custom_exercise_preferences JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS exercise_preferences JSONB NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE foods ADD COLUMN IF NOT EXISTS fiber_g NUMERIC(6,2)",
        # Migration 37: tóm tắt, ảnh bìa, nguồn ảnh của bài viết
        "ALTER TABLE documents ADD COLUMN IF NOT EXISTS summary TEXT",
        "ALTER TABLE documents ADD COLUMN IF NOT EXISTS cover_image_url TEXT",
        "ALTER TABLE documents ADD COLUMN IF NOT EXISTS image_credit VARCHAR(200)",
        """
        CREATE TABLE IF NOT EXISTS email_pins (
            email       VARCHAR(255) PRIMARY KEY,
            pin_hash    VARCHAR(255) NOT NULL,
            attempts    INT NOT NULL DEFAULT 0,
            expires_at  TIMESTAMPTZ NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS pin_send_events (
            id          BIGSERIAL PRIMARY KEY,
            email       VARCHAR(255) NOT NULL,
            ip          VARCHAR(64) NOT NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        # Khắc phục trường hợp bảng lỡ tạo cột ip_address trên DB deploy trước đó
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'pin_send_events' AND column_name = 'ip_address'
            ) AND NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'pin_send_events' AND column_name = 'ip'
            ) THEN
                ALTER TABLE pin_send_events RENAME COLUMN ip_address TO ip;
            END IF;
        END $$;
        """,
        "CREATE INDEX IF NOT EXISTS idx_pin_send_events_ip_time ON pin_send_events (ip, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_pin_send_events_email_time ON pin_send_events (email, created_at)",
        # Migration 39: gắn cờ kiểm duyệt câu trả lời AI Chat (HITL)
        """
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
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_chat_message_flags_status_created ON chat_message_flags (status, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_chat_message_flags_message_id ON chat_message_flags (message_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_message_flags_active ON chat_message_flags (message_id) WHERE status IN ('PENDING', 'RESOLVED')",
        # Migration 42: duyệt y tế (medical_nutrition_directives, medical_reviews) và user_consents 1.4
        """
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
        )
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_directives_active_user ON medical_nutrition_directives (user_id) WHERE status = 'ACTIVE'",
        "CREATE INDEX IF NOT EXISTS ix_directives_user_version ON medical_nutrition_directives (user_id, version DESC)",
        """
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
        )
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_medical_reviews_pending_user ON medical_reviews (user_id) WHERE status = 'PENDING'",
        "CREATE INDEX IF NOT EXISTS ix_medical_reviews_user_created ON medical_reviews (user_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS ix_medical_reviews_status_created ON medical_reviews (status, created_at DESC)",
        "ALTER TABLE user_consents DROP CONSTRAINT IF EXISTS user_consents_consent_type_check",
        "ALTER TABLE user_consents ADD CONSTRAINT user_consents_consent_type_check CHECK (consent_type IN ('TERMS', 'HEALTH_DATA', 'CLOUD_AI', 'MEDICAL_REVIEW', 'CLOUD_AI_MEDICAL'))",
        # Migration 45: HITL duyệt lộ trình 2 cấp (chỉ định cấp 1 NEED_MORE_INFO + duyệt/sửa lộ trình AI cấp 2)
        "ALTER TABLE nutrition_plans ADD COLUMN IF NOT EXISTS reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL",
        "ALTER TABLE nutrition_plans ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ",
        "ALTER TABLE nutrition_plans ADD COLUMN IF NOT EXISTS expert_review_note TEXT",
        "ALTER TABLE nutrition_plans ADD COLUMN IF NOT EXISTS expert_edited BOOLEAN NOT NULL DEFAULT FALSE",
        "CREATE INDEX IF NOT EXISTS ix_nutrition_plans_status_created ON nutrition_plans (status, created_at DESC)",
        """
        DO $$
        DECLARE
            con_name TEXT;
        BEGIN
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
        END $$;
        """,
    )
    try:
        # ALTER TYPE ... ADD VALUE IF NOT EXISTS cần chạy ở chế độ AUTOCOMMIT trong PostgreSQL
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as auto_conn:
            auto_conn.execute(text("ALTER TYPE plan_status ADD VALUE IF NOT EXISTS 'PENDING_EXPERT_REVIEW'"))
        with engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Không thể tự động kiểm tra schema auth lúc startup: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Bật job nền reconcile check-in và sinh phản hồi AI không đồng bộ."""
    _ensure_auth_schema()
    task = None
    warmup_task = None
    if settings.LLM_PROVIDER == "ollama":
        warmup_task = asyncio.create_task(
            asyncio.to_thread(
                llm.warmup,
                model=settings.OLLAMA_CHAT_MODEL,
                timeout=90.0,
            )
        )
        logger.info("Đã bắt đầu warm-up Ollama model chat ở tác vụ nền")
    if settings.PLAN_CHECKIN_INTERVAL_MINUTES > 0:
        task = asyncio.create_task(plan_checkin.scheduler_loop())
        logger.info("Đã bật job check-in mỗi %s phút",
                    settings.PLAN_CHECKIN_INTERVAL_MINUTES)
    try:
        yield
    finally:
        if task:
            task.cancel()
        if warmup_task and not warmup_task.done():
            warmup_task.cancel()


app = FastAPI(title="HealthyRoute API", version="0.1.0", lifespan=lifespan)

# Cấu hình CORS: Cho phép localhost, Vercel (*.vercel.app), Render (*.onrender.com)
# và các domain chỉ định thêm qua biến môi trường CORS_ORIGINS
allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
if settings.CORS_ORIGINS:
    extra = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
    allowed_origins.extend(extra)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://.*\.vercel\.app$|^https://.*\.onrender\.com$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API = "/api/v1"
from app.routers import medical
app.include_router(medical.router, prefix=API)
app.include_router(auth.router,     prefix=API)
app.include_router(catalog.router,  prefix=API)
app.include_router(tracking.router, prefix=API)
app.include_router(plans.router,    prefix=API)
app.include_router(chat.router,     prefix=API)
app.include_router(demo.router,     prefix=API)
app.include_router(admin.router,    prefix=API)
app.include_router(expert.router,   prefix=API)
app.include_router(vision.router,   prefix=API)
app.include_router(notifications.router, prefix=API)
app.include_router(articles.router, prefix=API)
app.include_router(sources.router,  prefix=API)
app.include_router(media.router,   prefix=API)


@app.get("/", include_in_schema=False)
def index():
    return RedirectResponse(url="/docs")


@app.get("/health")
def health():
    return {"status": "ok"}
