# NutriSmart Agent (HealthyRoute)

Vietnamese nutrition & health-coaching app (Nhóm E18). The product name in the UI is
**HealthyRoute**; the repo, database and containers keep the name `nutrismart`. Users
register with a health profile (goal, height/weight, activity level, medical conditions,
allergies, food/exercise preferences); the app computes a daily calorie target and provides
an **AI nutrition assistant**, expert-approved meal and exercise plans, a food/activity
diary, meal-photo analysis, and expert/admin tooling. **UI text and code comments are
written in Vietnamese**; the web UI also has English and Chinese translations.

> `AGENTS.md` and `CLAUDE.md` have identical content. Change both in the same commit.

## Stack

- **Backend** (`backend/`): FastAPI + SQLAlchemy 2 + Pydantic v2, Python 3.10+.
- **DB**: PostgreSQL 16 + pgvector via Docker (`db/docker-compose.yml`), host port **5433**.
  Redis (6380) is in the compose file too.
- **Frontend** (`frontend/`): React 19 + Vite 8 + Tailwind 3 + react-router 7 + recharts.
- **Mobile** (`mobile/`): Expo SDK 54, for the USER role only. Read `mobile/AGENTS.md` and
  `mobile/README.md` first.
- **AI**: chat, plan and check-in text goes through `services/llm.py`. `LLM_PROVIDER=ollama`
  (default) stays on the machine; `gemini` is cloud (this is what `render.yaml` uses).
  Meal-photo analysis and food-name translation use Gemini **whatever the provider setting**.
  Medical-document reading, article translation and embeddings are **always** local.
- **Auth**: JWT (python-jose) + bcrypt (direct, no passlib), optional Google Sign-In.
  Bearer token in `localStorage` (web) / SecureStore (mobile).

## Run it (needs 4 things up: Ollama, Postgres, backend, frontend)

```bash
# 0. Ollama running + models pulled:
#    ollama pull gemma3 (plans, OCR) ; ollama pull gemma3:1b (chat) ; ollama pull bge-m3 (RAG embeddings)
# 1. Database
cd db && docker compose up -d            # or restart existing: docker start nutrismart-db nutrismart-redis
# 2. Backend  (needs backend/.venv and backend/.env; both gitignored, setup in README.md section 4)
cd backend && ./.venv/Scripts/python.exe -m uvicorn app.main:app --reload   # http://localhost:8000  (docs at /docs)
#    add --host 0.0.0.0 when a phone running the mobile app must reach it
# 3. Frontend
cd frontend && npm run dev               # http://localhost:5173  (proxies /api -> :8000)
```

`backend/.env.example` holds **cloud** values (Neon, Gemini). For local work use the `.env`
block in `README.md`, with `DATABASE_URL=...@localhost:5433/nutrismart`.

Demo accounts, created by `POST /api/v1/demo/seed`, all with password **`demo1234`**:

| Email | Role | Scenario |
|---|---|---|
| `demo@nutrismart.vn` | ADMIN | 7 days of sample data, check-in due |
| `bacsi@nutrismart.vn` | EXPERT | reviews medical records and plans |
| `30ngay@nutrismart.vn` | USER | finished 30-day plan + a running one, check-in due |
| `bobua@nutrismart.vn` | USER | skipped meals, missed days, 2 medical records |
| `choduyet@nutrismart.vn` | USER | medical record and plan waiting for approval |
| `taikhoanmoi@nutrismart.vn` | USER | new account, no plan |

Seeding **deletes and recreates** these accounts (and the old `expert1@`/`user1@`/`user2@`
ones). Never run it against a database with real data.

## Tests

```bash
cd backend && PYTHONUTF8=1 ./.venv/Scripts/python.exe -m pytest tests -q
cd frontend && node --test tests/*.test.mjs && npm run lint && npm run build
cd mobile && npm run check && npm run test:architecture
```

- `PYTHONUTF8=1` is **required** on Windows or Vietnamese output crashes (cp1252).
- Run only `tests/`. `backend/test_*.py` (`test_flow.py`, `test_vision_flow.py`,
  `test_gemini_key.py`) are ad-hoc scripts, not part of the suite.
- Tests needing Postgres **skip automatically** when the DB is down, so check the skip count
  before calling a run green. They use the database in `backend/.env`: point it at a local or
  throwaway one, never at the cloud one.
- Use **TDD** for backend logic (write the failing test first). Verify UI by driving the app
  in a browser.

## Architecture

- Layering: `routers/` (HTTP) → `services/` (business logic) → `models.py` (SQLAlchemy) →
  Postgres. Routers are registered in `app/main.py` under `/api/v1`.
- Config: `pydantic-settings` in `app/config.py`, values from `backend/.env`. Unknown
  variables are ignored, so a typo in a name fails silently.
- Frontend API layer: `src/lib/api.js` — `request()` throws `ApiError { status, detail }`
  so pages can show specific messages. Route guards in `App.jsx`: `RequireAuth`,
  `RedirectIfAuthed`, `RequireRole`. `Shell` also limits EXPERT and ADMIN to a fixed path
  list: a new expert/admin page must be added there too.
- The health profile is `user_profile` (`UserProfile`), not `health_profiles`. Height and
  weight live in `body_metrics_history`, one row per day. **BMI is computed** by
  `BodyMetricHistory.bmi`; it is no longer a DB column.

### Migrations

- SQL files in `db/migrations/` run in name order on a **fresh** Docker volume. An existing
  volume does not rerun them.
- On **every startup** the backend reruns all files numbered 33 and up
  (`_ensure_auth_schema` in `main.py`), and startup fails if one errors. New migrations must be
  **idempotent** (`IF NOT EXISTS`, ...) and must not reset data. Take the next free number.
- For older files use `python scripts/apply_migrations.py <file.sql> ...` from `backend/`.
- Seeds that insert explicit IDs do not advance the sequence: call `setval` afterwards (see
  `15_fix_sequences.sql`).

### Roles

- **USER**: own profile, medical documents, plan, training, diary, meal scan, chat.
- **EXPERT**: writes articles, reviews medical records, approves plans and duration changes,
  corrects flagged AI answers. Cannot approve their own plan.
- **ADMIN**: manages accounts, reads the audit log, gives final approval to articles and
  corrected AI answers. Does not review medical records or plans.

## Conventions

- Vietnamese for UI + comments (commit *bodies* in English are fine).
- New UI text needs VI/EN/ZH entries in the matching `src/lib/*Translations.js` or
  `localizationV3.js`.
- Match existing style: aligned `=` columns in `models.py`, `# type: ignore` where the
  team added Pyright hints.
- `requirements.txt` is plain text (ASCII/UTF-8), no longer UTF-16.
- Never commit `.env`, `.env.local`, keys, or real medical files.

## Gotchas (learned the hard way)

- **Docker Desktop "Inference manager" crash on startup**: turn OFF Settings → **AI →
  Docker Model Runner** and **Gordon**. A corrupt `%LOCALAPPDATA%\Docker\run\dockerInference`
  reparse point can wedge it (undeletable even by `fsutil`); a clean reinstall (4.82) fixed it.
- **Ollama cold start**: the backend warms up the chat model at startup, but after ~30 min idle
  (`OLLAMA_KEEP_ALIVE`) it reloads, which is slow and can surface as a 503.
- **`gemma3:1b` cannot read images**: OCR needs `OLLAMA_OCR_MODEL=gemma3` or another vision model.
- **OneDrive + Vite HMR**: under a OneDrive-synced path file-watching is flaky — Vite often
  serves **stale code**. If edits don't show, restart the dev server.
- **bcrypt/passlib**: `security.py` uses `bcrypt` directly (passlib 1.7.4 is broken with
  bcrypt 5.x — `module 'bcrypt' has no attribute '__about__'`).
- **Email PIN without SMTP**: when `SMTP_HOST` is empty, `services/email.py` prints the
  registration PIN to the backend log (`[email:console]`).
- **Render disk is not persistent**: article images in `MEDIA_DIR` are lost on redeploy unless
  a persistent disk is attached.

## Git workflow

These rules apply to everyone, including AI agents.

1. **Branch off the latest `origin/main`**, one branch per change. Never commit on `main`.
   Name it `feat/<topic>`, `fix/<topic>`, `docs/<topic>` or `chore/<topic>`. Rename
   auto-generated names such as `claude/<slug>-<hash>` before the first commit.
2. **Verify locally first**: run the relevant tests and the app.
3. **The maintainer reviews the change locally** before it is committed. Commit, push and
   merge only when asked.
4. **No AI attribution**: no `Co-Authored-By` trailer in commits, no "Generated with ..."
   footer in PR descriptions. The human is the only author.
5. **Push only the new work**: check `git log origin/main..HEAD` and `git diff origin/main...HEAD`
   first. Leave out screenshots, scratch notes and unrelated files. Never force-push `main`.
6. **Integrate by PR.** If `main` has moved, review `HEAD..origin/main`, update the branch and
   rerun the tests before merging. The merge subject must not contain an auto-generated branch
   name; set a plain one (`gh pr merge <N> --merge --subject "..."`).

## Feature map

Details and test notes for many features are in `docs/`.

- **AI chat** — `routers/chat.py` (`/chat/messages`, `/chat/stream`), `services/nutrition_context.py`,
  `retrieval.py`, `topic_guard.py`, `guardrails.py`, `pages/Chat.jsx`. Có RAG và trích nguồn;
  chỉ tài liệu `APPROVED` được dùng. Tìm nguồn y tế ngoài mặc định tắt (`MEDICAL_WEB_SEARCH_ENABLED`).
- **AI đám mây và quyền riêng tư** — `services/llm.py` ẩn danh dữ liệu (`privacy.py`), ghi audit
  mỗi lần gọi cloud và rơi về Ollama khi lỗi. `ai_local_only`, hoặc hồ sơ/chỉ định y tế chưa có
  đồng ý `CLOUD_AI_MEDICAL`, buộc dùng Ollama. Lời gọi cloud mới **phải** đi
  qua adapter này, hoặc tự ẩn danh, kiểm tra quyền và ghi audit như `food_name_translation.py`. Embedding (`bge-m3`) không qua adapter: đổi model phải index lại toàn bộ.
- **Đăng ký và đăng nhập** — email + **mã PIN** (`/auth/send-pin`, `/auth/verify-pin`) rồi mới
  `/auth/register`; quên mật khẩu ở `/auth/password-reset/*`; Google ở `/auth/google/*`
  (`docs/GOOGLE_LOGIN_SETUP.md`). `/auth/resend-verification` chỉ còn để tương thích.
- **Lộ trình** — `POST /plans/generate` trả **202 + `job_id`**, hỏi kết quả ở
  `GET /plans/generate/{job_id}` (`plan_jobs.py`, `plan_generator.py`). **Mọi** lộ trình mới vào
  `PENDING_EXPERT_REVIEW`, Expert duyệt ở `/expert/plan-reviews` thì mới `ACTIVE`.
  - `goal_risk.py` chặn mục tiêu quá nguy hiểm và bắt xác nhận khi có rủi ro.
  - Ngân sách AI chung `PLAN_JOB_BUDGET_SECONDS` (240), tối đa `PLAN_PROGRAM_MAX_BATCHES` (2) đợt;
    lỗi hoặc quá hạn thì dùng thực đơn mẫu, đánh dấu `fallback_used`.
  - `components/ProgramOverview.jsx` hiện mọi ngày theo từng Đợt; ngày của Đợt khác chỉ xem.
    `GET /plans/active` trả thêm `program_days` và `program_checkins`.
  - Đổi món, bỏ thành phần, bữa phụ, bỏ bữa: `/plans/{id}/days/{date}/...`. Đổi thời gian
    (`/plans/programs/current/change-duration`) phải chờ Expert duyệt, lộ trình cũ vẫn chạy.
- **Check-in 14 ngày** — `services/plan_checkin.py`, `/plans/active/checkin`, `/plans/checkins/*`.
  Kết quả chấm bằng quy tắc, AI chỉ diễn giải. Thay cho đánh giá 7 ngày cũ:
  `POST /plans/evaluate` và `/plans/jobs/evaluate-all` trả **410**.
- **Nhật ký** — `pages/Diary.jsx`, `routers/tracking.py`: bữa ăn, vận động, cân nặng.
  - Cập nhật cân nặng **không** đổi `daily_calorie_target`: con số đó do lộ trình quản lý.
  - `ActivityLog.source_type` (`MANUAL`, `PLAN`, `MOBILE`, `GYM`) phân biệt nguồn. Bài tập tự nhập
    cũng có `exercise_id IS NULL`, nên không dùng cột này để nhận ra bản ghi từ Mobile.
  - Bỏ bữa chính liên tiếp: 3 bữa cảnh báo cam, 4 bữa đỏ và khóa bỏ thêm ở cả UI lẫn API
    (`meal_skip_safety.py`, `docs/DIARY_TRAINING_MEAL_SKIP_SAFETY.md`).
- **Luyện tập nâng cao** — `routers/training.py`, `services/training*.py`, `pages/Training.jsx`.
  Thay cho vận động thường của lộ trình. Kcal dự kiến không được cộng vào kcal thực tế.
- **Phân tích món ăn** — `routers/vision.py` (`/vision/analyze-meal`, `/vision/log-meal`),
  `services/gemini_vision.py`, `portion.py`, `few_shot.py`, `pages/mealscan.jsx`. Cần
  `GEMINI_API_KEY`; người dùng bật `ai_local_only` nhận 403. Server tự tính lại dinh dưỡng khi lưu
  và đồng bộ với lộ trình (`docs/VISION_MEAL_PLAN_SYNC.md`).
- **Hồ sơ y tế** — `routers/medical.py`, `services/medical_*.py`, `pages/MedicalDocuments.jsx`,
  `pages/ExpertMedicalReviews.jsx`. Người dùng gửi bản gốc, Expert đối chiếu và duyệt; AI cục bộ chỉ
  gợi ý cho Expert, không tự điền quyết định. API đọc/sửa OCR phía người dùng trả **410**
  (`docs/EXPERT_ASSISTANCE_2026-12-12.md`). `MEDICAL_REVIEW_MODE`: `off`/`demo`/`on`.
- **Bài viết và kho tài liệu** — Expert soạn (`DRAFT`) → gửi (`PENDING`) → **Admin** duyệt
  (`APPROVED`), sau đó mới index vào RAG. Nhận `.pdf`/`.docx`/`.txt`/`.md` (TXT/MD phải là UTF-8,
  hoặc UTF-16 có BOM) hoặc tự viết; cào link đã tắt (trả **410**).
  - `services/doc_upload.py`: chuẩn hóa chữ bằng **NFC, không dùng NFKC** (NFKC đổi `10⁵` thành `105`).
  - Bài web cũ (có `source_url`) được `article_cleaner.py` lọc khi đọc và khi index, không sửa DB.
  - Bài có ảnh bắt buộc ghi nguồn ảnh, ảnh link ngoài bị loại. Ảnh phục vụ công khai ở
    `GET /media/articles/{file}`.
  - UI: `DocumentCompose.jsx`, `ExpertReview.jsx`, `ArticleComposer.jsx`, `ArticleBody.jsx`.
- **Báo cáo câu trả lời AI** — người dùng báo cáo → Expert đính chính → Admin duyệt cuối hoặc trả lại
  (`/expert/chat-flags/{id}/expert`, rồi `/resolve`).
- **Danh mục tài liệu** — CRUD `/admin/doc-categories`. Xóa danh mục không xóa tài liệu bên trong.
  `pages/AdminCategories.jsx` còn trong repo nhưng **không có route**; tương tự
  `ExpertCorrections.jsx` và `AdminModerationReadOnly.jsx`.
