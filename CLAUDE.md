# NutriSmart Agent

Vietnamese-language nutrition & health-coaching app (Nhóm E15). Users register with a
health profile (goal, height/weight, activity level, medical conditions, allergies); the
app computes a daily calorie target and provides an **AI nutrition assistant**, meal
plans, calorie tracking, and admin/expert tooling. **All UI text and code comments are
in Vietnamese.**

## Stack

- **Backend** (`backend/`): FastAPI + SQLAlchemy 2 + Pydantic v2, Python 3.10.
- **DB**: PostgreSQL 16 + pgvector via Docker (`db/docker-compose.yml`). SQL migrations
  in `db/migrations/` run automatically on the first `docker compose up` (fresh volume).
- **Frontend** (`frontend/`): React 19 + Vite + Tailwind + react-router + recharts.
- **AI**: local **Ollama** running `gemma3` — no cloud LLM, nothing leaves the machine.
- **Auth**: JWT (python-jose) + bcrypt (direct, no passlib). Bearer token in `localStorage`.

## Run it (needs 4 things up: Ollama, Postgres, backend, frontend)

```bash
# 0. Ollama running + model pulled:  ollama pull gemma3
# 1. Database
cd db && docker compose up -d            # or restart existing: docker start nutrismart-db nutrismart-redis
# 2. Backend  (venv at backend/.venv and backend/.env already exist locally; both gitignored)
cd backend && ./.venv/Scripts/python.exe -m uvicorn app.main:app --reload   # http://localhost:8000  (docs at /docs)
# 3. Frontend
cd frontend && npm run dev               # http://localhost:5173  (proxies /api -> :8000)
```

Open http://localhost:5173. Demo accounts (via the "Dùng thử ngay (Demo)" button or
`POST /api/v1/demo/seed`): `demo@nutrismart.vn` (admin), `expert1@nutrismart.vn` (expert),
`user1@`/`user2@nutrismart.vn` (user) — all password **`demo1234`**.

## Tests

```bash
cd backend && PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pytest tests -q
```

- `PYTHONUTF8=1` is **required** on this Windows box or Vietnamese output crashes (cp1252).
- Point pytest at `tests/` — a bare `pytest -q` from `backend/` also collects the ad-hoc
  scripts (`test_flow.py`, `test_vision_flow.py`) and dies with `I/O operation on closed file`.
- Tests needing Postgres **skip automatically** when the DB is down (see `_db_up()` guards).
- Use **TDD** for backend logic (write the failing test first). Frontend: `npm run build`
  compiles; verify UI by driving the app in a browser.

## Architecture

- Layering: `routers/` (HTTP) → `services/` (`calorie`, `ollama_client`,
  `nutrition_context`, `email`) → `models.py` (SQLAlchemy) → Postgres.
- Config: `pydantic-settings` in `app/config.py`, values from `backend/.env`.
- Frontend API layer: `src/lib/api.js` — `request()` throws `ApiError { status, detail }`
  so pages can show specific messages. Route guards in `App.jsx`: `RequireAuth`,
  `RedirectIfAuthed`.
- `health_profiles.bmi` is a **Postgres generated column** → SQLAlchemy marks it
  `FetchedValue()`; never insert or update it.

## Conventions

- Vietnamese for UI + comments (commit *bodies* in English are fine).
- Match existing style: aligned `=` columns in `models.py`, `# type: ignore` where the
  team added Pyright hints.
- `requirements.txt` is plain **UTF-8** now (it used to be UTF-16 — that note is stale);
  check the encoding before editing rather than assuming either way.

## Gotchas (learned the hard way)

- **Docker Desktop "Inference manager" crash on startup**: turn OFF Settings → **AI →
  Docker Model Runner** and **Gordon**. A corrupt `%LOCALAPPDATA%\Docker\run\dockerInference`
  reparse point can wedge it (undeletable even by `fsutil`); a clean reinstall (4.82) fixed it.
- **Ollama cold start**: first chat after >~5–30 min idle reloads gemma3 (~15–70s, highly
  variable). Client sets `keep_alive=30m` + a 180s timeout; a cold load can surface as a 503.
- **OneDrive + Vite HMR**: the repo lives under a OneDrive-synced path where file-watching
  is flaky — Vite often serves **stale code**. If edits don't show, restart the dev server.
- **bcrypt/passlib**: `security.py` uses `bcrypt` directly (passlib 1.7.4 is broken with
  bcrypt 5.x — `module 'bcrypt' has no attribute '__about__'`).
- **Email verification console link**: `services/email.py` prints the verify link when SMTP
  isn't configured, and attaches its own INFO handler so the link actually appears (Python
  logging otherwise drops INFO).

## Git workflow

- One feature branch per change **off `main`**; integrate via **PR** (this repo merges by PR).
  Never commit directly on `main`.
- **Verify locally before committing** — run the app and/or tests first. Commit only when asked.
- Commits are co-authored to the human maintainer (`ThanhTamK4 <qwertionvnt@gmail.com>`),
  no AI co-signature.

## Feature map (built across recent sessions)

- **AI chat** — `routers/chat.py`, `services/nutrition_context.py`,
  `services/ollama_client.py`, `pages/Chat.jsx`. Grounded Vietnamese assistant; one rolling
  session per user persisted to `chat_sessions`/`chat_messages`.
- **Auth hardening** — `schemas.py` `NormalizedEmail` (any provider, case-insensitive),
  specific error messages via `ApiError`, `PasswordInput` show/hide, `RedirectIfAuthed`.
- **Email verification** — `services/email.py` (real SMTP + console fallback), verify token
  in `security.py`, `/auth/verify` + `/auth/resend-verification`, `pages/Verify.jsx`,
  `components/VerifyBanner.jsx`. Soft enforcement (unverified users can still log in).
  Configure `SMTP_*` in `.env` for real delivery (Gmail needs an App Password).
- **Lộ trình thích ứng (task 12)** — `services/plan_generator.py` (prompt LLM: profile +
  bệnh nền + dị ứng + calo target) và `services/plan_evaluator.py` (chấm chu kỳ 7 ngày →
  `plan_evaluations` → sinh plan `version+1`, hạ plan cũ = `REVISED`, hoặc `COMPLETED` khi
  ĐẠT). API: `POST /plans/evaluate[?force=true]`, `GET /plans/evaluations`,
  `POST /plans/jobs/evaluate-all` (ADMIN). Job nền chạy mỗi `PLAN_EVAL_INTERVAL_MINUTES`
  phút (0 = tắt). UI ở `pages/Plan.jsx`.
  - Sinh 7 ngày JSON tốn ~3–5 phút trên máy này → `PLAN_LLM_TIMEOUT_SECONDS` mặc định 420;
    quá hạn thì rơi về thực đơn mẫu (`generated_by="fallback-template"`).
  - `HealthProfile.conditions/allergens` là relationship mới; trước đó `gather_context`
    đọc thuộc tính không tồn tại nên bệnh nền/dị ứng **không bao giờ** tới LLM (cả chat lẫn plan).
- **Nhật ký thủ công + cân nặng (task 13)** — `pages/Diary.jsx` (route `/diary`): ghi bữa ăn,
  buổi tập, cập nhật cân nặng + biểu đồ 90 ngày. API trong `routers/tracking.py`:
  `POST|GET /tracking/meals`, `DELETE /tracking/meals/{id}`, tương tự `/activities`,
  và `PUT|GET /tracking/weight`. Danh mục cho form: `GET /catalog/foods?q=`, `/catalog/exercises`
  (seed thêm ở `14_seed_tracking.sql`).
  - Không nhập kcal cho buổi tập → tự tính `calories_burned()` theo MET × cân nặng × phút.
  - Cập nhật cân nặng **không** đụng `daily_calorie_target`: con số đó do lộ trình quản lý và
    chỉ đổi sau mỗi chu kỳ đánh giá 7 ngày.
  - Vận động nhập tay luôn có `exercise_id`; bản ghi sync từ Mobile có `exercise_id IS NULL`
    → hai nguồn không ghi đè nhau.

- **CRUD danh mục + upload tài liệu (task 14)** — `pages/AdminCategories.jsx` (route
  `/admin/categories`, ADMIN): CRUD `doc_categories` + `drug_categories`, sửa tên inline,
  hiện số mục đang dùng. API `GET|POST|PATCH|DELETE /admin/doc-categories|drug-categories`
  trong `routers/admin.py`. Upload tài liệu ở `pages/ExpertReview.jsx` →
  `POST /expert/documents/upload` (multipart: file `.txt/.md/.pdf` ≤10MB **hoặc** dán
  nội dung), tài liệu vào `PENDING` rồi vẫn phải Duyệt mới index vào RAG.
  - Xóa danh mục **không** xóa tài liệu/thuốc bên trong (FK `ON DELETE SET NULL`).
  - Seed chèn ID tường minh không làm sequence nhích → bản ghi đầu tiên tạo qua UI bị
    trùng khóa chính. `15_fix_sequences.sql` kéo lại sequence, `demo/seed` cũng `setval`
    sau khi chèn `drug_categories`.

- **Toàn bộ lộ trình** — `components/ProgramOverview.jsx` trong `PlanProgram.jsx`: hiện mọi ngày
  của chương trình, mỗi Đợt 14 ngày một khung (Đợt 1 trên, Đợt 2 dưới…), bấm ngày để xem chi
  tiết ngay dưới khung Đợt đó; ngày của Đợt khác chỉ xem, không sửa. `GET /plans/active` trả thêm
  `program_days` (tiến độ gọn mọi Đợt, `plan_progress.program_days`) và `program_checkins`.
- **Đăng bài PDF/Word/TXT/MD + trang đọc kiểu báo** — nhận `.pdf`/`.docx`/`.txt`/`.md` (TXT/MD phải
  là UTF-8 hoặc UTF-16 có BOM) hoặc tự viết, không cào link (endpoint crawl trả 410). Chuẩn hóa chữ
  bằng **NFC, không dùng NFKC** (NFKC đổi `10⁵` thành `105`). Bài web cũ (có `source_url`) được lọc
  menu/cookie/footer khi đọc và khi index RAG bằng `services/article_cleaner.py`, không sửa DB; bài
  chuyên gia đăng không qua bộ lọc. `services/doc_upload.py`: Word đọc bằng `mammoth` (giữ tiêu đề
  mục, danh sách, đậm, tách ảnh; Heading 1 duy nhất ở đầu = tiêu đề bài), PDF được làm sạch (bỏ số
  trang/đầu-chân trang lặp, nối dòng ngắt giữa câu, dòng VIẾT HOA → `##`, giữ nguyên chữ hoa). API
  `POST /expert/documents/extract` (tách file để soạn tiếp), `POST /expert/documents/images` (ảnh
  JPG/PNG/WEBP ≤5MB), ảnh phục vụ công khai ở `GET /api/v1/media/articles/{file}` (thư mục
  `MEDIA_DIR`). Migration 37: `documents.summary`, `cover_image_url`, `image_credit`; bài có ảnh
  bắt buộc ghi nguồn ảnh, ảnh link ngoài bị loại. UI: `components/ArticleComposer.jsx`,
  `components/ArticleBody.jsx` (render bài + mục lục + ảnh bìa mặc định theo danh mục),
  `pages/ArticleDetail.jsx`. Trên Render, ổ đĩa không bền: cần gắn persistent disk cho `MEDIA_DIR`.

## Not yet built

- `POST /api/v1/vision/meals/analyze` — the "Phân tích món ăn" (meal scan) page calls it,
  but no `vision` router exists yet, so that page errors.

(`POST /api/v1/plans/generate` **is** real — it prompts gemma3 for a JSON meal plan,
`generated_by="ai-gemma3"`.)
