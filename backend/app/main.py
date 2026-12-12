import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.config import settings
from app.routers import auth, catalog, tracking, plans, chat, demo, admin, expert, vision, notifications, articles, media, sources, food_names, training
from app.services import plan_checkin
from app.services import llm

logger = logging.getLogger(__name__)


def _ensure_auth_schema() -> None:
    """Dùng cùng SQL migration, gồm 66 (hồ sơ áp dụng/đánh giá), để schema khởi động khớp triển khai."""
    from pathlib import Path
    from sqlalchemy import text
    from app.database import engine
    folder = Path(__file__).resolve().parents[2] / 'db' / 'migrations'
    try:
        # Các migration bổ sung đều idempotent. AUTOCOMMIT hỗ trợ ALTER TYPE.
        with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as conn:
            for path in sorted(folder.glob('*.sql')):
                if path.name >= '33_':
                    conn.execute(text(path.read_text(encoding='utf-8')))
    except Exception:
        logger.exception('Không thể đồng bộ schema. Cần chạy backend/scripts/apply_migrations.py.')
        raise


def _ensure_food_details() -> None:
    """Bổ sung dinh dưỡng chi tiết còn thiếu cho các món cũ trong kho (chạy lại an toàn)."""
    from app.database import SessionLocal
    from app.services import food_library

    try:
        with SessionLocal() as db:
            changed = food_library.backfill(db)
            db.commit()
            if changed:
                logger.info("Đã bổ sung dinh dưỡng cho %s món trong kho", changed)
    except Exception:
        logger.exception("Không thể bổ sung dinh dưỡng cho kho món ăn")


def _ensure_medical_sources_seeded() -> None:
    """Đồng bộ idempotent kho tài liệu y khoa nội bộ vào bảng `documents` khi khởi động."""
    from app.database import SessionLocal
    from app.services.source_library import seed_medical_sources

    try:
        with SessionLocal() as db:
            inserted = seed_medical_sources(db)
            db.commit()
            if inserted:
                logger.info("Đã tự động nạp %s tài liệu y khoa chuẩn vào kho nội bộ.", inserted)
    except Exception:
        logger.exception("Không thể đồng bộ kho tài liệu y khoa nội bộ khi khởi động.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Bật job nền reconcile check-in và sinh phản hồi AI không đồng bộ."""
    _ensure_auth_schema()
    _ensure_medical_sources_seeded()
    _ensure_food_details()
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
app.include_router(food_names.router, prefix=API)
app.include_router(training.router, prefix=API)


@app.get("/", include_in_schema=False)
def index():
    return RedirectResponse(url="/docs")


@app.get("/health")
def health():
    return {"status": "ok"}
