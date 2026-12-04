<p align="center">
  <img src="frontend/public/healthyroute-logo.png" alt="HealthyRoute logo" width="110" />
</p>

<h1 align="center">HealthyRoute</h1>
<p align="center"><strong>Your Path to a Healthier Life</strong></p>
<p align="center">Trợ lý dinh dưỡng và sức khỏe cá nhân hóa bằng AI · Nhóm E15</p>

<p align="center">
  <img src="https://img.shields.io/badge/React-19-149ECA" alt="React" />
  <img src="https://img.shields.io/badge/FastAPI-Python-009688" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/Expo-SDK%2054-24272B" alt="Expo" />
  <img src="https://img.shields.io/badge/AI-Ollama%20%26%20RAG-137652" alt="AI" />
</p>

HealthyRoute giúp người dùng theo dõi dinh dưỡng, xây dựng lộ trình ăn uống và vận động phù hợp với hồ sơ cá nhân, theo dõi tiến độ và tham khảo kiến thức sức khỏe. Hệ thống có ứng dụng Web cho người dùng, chuyên viên và quản trị viên, cùng ứng dụng Mobile cho người dùng phổ thông.

> HealthyRoute là công cụ hỗ trợ tham khảo, không thay thế chẩn đoán, điều trị hoặc chỉ định của bác sĩ. Cảnh báo dựa trên dữ liệu và quy tắc hiện có, không bảo đảm phát hiện mọi dị nguyên hoặc rủi ro.

## Mục lục

- [1. Chức năng](#1-chức-năng)
- [2. Kiến trúc và công nghệ](#2-kiến-trúc-và-công-nghệ)
- [3. Chuẩn bị môi trường](#3-chuẩn-bị-môi-trường)
- [4. Cài đặt và chạy Web](#4-cài-đặt-và-chạy-web)
- [5. Đăng nhập và dữ liệu mẫu](#5-đăng-nhập-và-dữ-liệu-mẫu)
- [6. Google Login trên Web](#6-google-login-trên-web)
- [7. Tùy chọn AI và kiểm duyệt](#7-tùy-chọn-ai-và-kiểm-duyệt)
- [8. Chạy Mobile](#8-chạy-mobile)
- [9. Cập nhật database và source](#9-cập-nhật-database-và-source)
- [10. Kiểm thử và xử lý lỗi](#10-kiểm-thử-và-xử-lý-lỗi)
- [11. Đóng góp và tài liệu tham khảo](#11-đóng-góp-và-tài-liệu-tham-khảo)

## 1. Chức năng

| Vai trò | Chức năng chính |
| --- | --- |
| USER | Hồ sơ sức khỏe, BMI/TDEE, mục tiêu calo, sở thích ăn uống, lộ trình dinh dưỡng và vận động, nhật ký, nhận diện món ăn, AI chat, kho bài viết, check-in và thông báo. |
| EXPERT | Duyệt tài liệu, kiểm tra hồ sơ y tế và lộ trình AI thuộc diện kiểm duyệt, đính chính câu trả lời AI, kiểm tra ca sửa khẩu phần. |
| ADMIN | Quản lý người dùng, danh mục, dữ liệu quản trị và nhật ký hệ thống theo quyền được cấp. |

Hệ thống hỗ trợ giao diện sáng/tối, lựa chọn tiếng Việt/Anh/Trung, kho tài liệu RAG đã kiểm duyệt và nguồn y tế ngoài khi được bật và phù hợp với quyền riêng tư. Tính năng AI Vision yêu cầu cấu hình dịch vụ Gemini và sự đồng ý của người dùng.

**Trạng thái phiên bản:** hướng dẫn cơ sở được đối chiếu với [`d823a0c`](https://github.com/shenny1255-cmyk/NutriSmart-Agent/commit/d823a0c0bf36c15da7fd6517f9d6062ff635e9f3) (main, PR #84, ngày 04/12/2026). Google Sign-In Web và cảnh báo sở thích nâng cao thuộc bản cập nhật `HealthyRoute-Google-Auth-Food-Safety.py` đang chuẩn bị tích hợp; chưa được xác nhận có trên main tại thời điểm viết. Sau khi PR tương ứng được merge, người cài mới chỉ cần clone bản mới, không cần apply script riêng.

## 2. Kiến trúc và công nghệ

```mermaid
flowchart LR
    W[Web - React / Vite] --> API[FastAPI - REST / JWT]
    M[Mobile - Expo] --> API
    API --> DB[(PostgreSQL + pgvector)]
    API --> AI[Ollama - Gemma 3 / BGE-M3]
    API --> G[Gemini - tùy chọn]
    API --> S[Nguồn y tế ngoài - tùy chọn]
```

Docker Compose khởi động PostgreSQL và Redis. Frontend, backend và Ollama chạy riêng trong môi trường local.

```text
NutriSmart-Agent/                 # Tên repository kỹ thuật hiện tại
├── backend/                      # FastAPI, SQLAlchemy, AI, RAG
│   ├── app/routers/              # REST API theo nghiệp vụ
│   ├── app/services/             # Tính toán, AI, kiểm duyệt, guardrails
│   ├── data/                     # Dữ liệu thành phần thực phẩm
│   ├── scripts/                  # Script dữ liệu và đánh giá
│   ├── tests/                    # Kiểm thử Python
│   └── requirements.txt
├── frontend/                     # React 19, Vite 8, Tailwind CSS
│   ├── public/                   # Logo và tài nguyên tĩnh
│   └── src/                      # Pages, components, API client
├── mobile/                       # React Native, Expo SDK 54
├── db/
│   ├── docker-compose.yml        # PostgreSQL 16 / pgvector và Redis 7
│   └── migrations/               # SQL theo thứ tự phiên bản
└── README.md
```

## 3. Chuẩn bị môi trường

Hướng dẫn dưới đây ưu tiên **Windows 10/11, PowerShell và VS Code**.

| Công cụ | Yêu cầu / đề xuất | Tải tại |
| --- | --- | --- |
| Git | Để clone và cập nhật source | [git-scm.com](https://git-scm.com/downloads) |
| Python | 3.10+ theo tài liệu backend; đề xuất 3.12 để tạo môi trường riêng | [python.org](https://www.python.org/downloads/) |
| Node.js | Đề xuất Node 22 LTS, từ 22.12 trở lên (Vite 8) | [nodejs.org](https://nodejs.org/) |
| Docker Desktop | Docker Engine và Docker Compose v2; bật WSL2 nếu được yêu cầu | [docker.com](https://www.docker.com/products/docker-desktop/) |
| Ollama | Cần cho AI nội bộ, embedding RAG và dịch bài viết | [ollama.com](https://ollama.com/download) |
| VS Code | Tùy chọn, tiện sử dụng terminal | [code.visualstudio.com](https://code.visualstudio.com/) |
| Expo Go | Chỉ cần nếu chạy mobile, phiên bản tương thích SDK 54 hoặc development build tương ứng | [expo.dev](https://expo.dev/go) |

Kiểm tra sau khi cài đặt (mở lại terminal nếu lệnh chưa nhận PATH):

```powershell
git --version
python --version
node --version
npm --version
docker --version
docker compose version
ollama --version
```

Nên có đủ dung lượng cho Docker images, thư viện và các model Ollama (vài GB trở lên). Máy có GPU phù hợp sẽ hỗ trợ chạy AI nhanh hơn; không cam kết tốc độ trên mọi máy. Tải model và cài dependencies cần Internet.

## 4. Cài đặt và chạy Web

### Bước 1 — Clone dự án

```powershell
git clone https://github.com/shenny1255-cmyk/NutriSmart-Agent.git
cd NutriSmart-Agent
```

Nếu đã tải hoặc clone dự án, mở thư mục có đủ `backend`, `frontend`, `mobile`, `db` thay vì clone lần nữa. Xem [mục 9](#9-cập-nhật-database-và-source) khi cập nhật bản đang dùng.

Nếu muốn dùng Google Login nhưng nhánh đang clone chưa có `db/migrations/47_google_web_auth.sql`, xem [mục 6](#6-google-login-trên-web) trước khi khởi tạo DB mới. Người dùng chỉ muốn chạy bản main hiện tại có thể bỏ qua Google Login.

### Bước 2 — Khởi động PostgreSQL và Redis

Mở Docker Desktop, đợi Docker Engine hoạt động, rồi chạy từ thư mục gốc:

```powershell
cd db
docker compose up -d
cd ..
docker ps
docker exec nutrismart-db pg_isready -U postgres -d nutrismart
```

| Dịch vụ | Container | Cổng trên máy host |
| --- | --- | --- |
| PostgreSQL 16 + pgvector | `nutrismart-db` | `5433` |
| Redis 7 | `nutrismart-redis` | `6380` |

Đợi kết quả `accepting connections`. Với volume PostgreSQL **mới**, Docker sẽ tự chạy các file SQL trong `db/migrations/`. Kiểm tra log nếu khởi tạo chưa xong hoặc thất bại:

```powershell
docker logs --tail 100 nutrismart-db
```

Với volume **đã có dữ liệu**, Docker không tự chạy lại các migration mới. Xem mục 9 để cập nhật theo phiên bản. Không dùng `docker compose down -v` nếu muốn giữ dữ liệu.

Tên database/container vẫn là `nutrismart` dù sản phẩm đã đổi tên thành HealthyRoute. Cổng `5432` là cổng bên trong container; backend chạy trực tiếp trên máy phải dùng `5433`.

### Bước 3 — Tạo môi trường Python và cài thư viện

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Có thể chạy trực tiếp Python trong `.venv` mà không cần Activate.ps1. Trên macOS/Linux, thay đường dẫn `.venv\Scripts\python.exe` bằng `.venv/bin/python` và dùng các lệnh shell tương ứng.

### Bước 4 — Tạo cấu hình backend

Đang ở thư mục `backend`, tạo khóa JWT riêng:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
notepad .env
```

Nếu file chưa tồn tại, đồng ý tạo file. Cấu hình local tối thiểu được đề xuất như sau (thay `THAY_BANG_KHOA_NGAU_NHIEN` bằng chuỗi vừa tạo):

```dotenv
APP_ENV=development
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5433/nutrismart
SECRET_KEY=THAY_BANG_KHOA_NGAU_NHIEN
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
CORS_ORIGINS=http://localhost:5173
APP_BASE_URL=http://localhost:5173

LLM_PROVIDER=ollama
LLM_FALLBACK_LOCAL=true
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma3
OLLAMA_CHAT_MODEL=gemma3:1b
OLLAMA_EMBEDDING_MODEL=bge-m3
OLLAMA_KEEP_ALIVE=30m
PLAN_LLM_TIMEOUT_SECONDS=420

GEMINI_API_KEY=
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=HealthyRoute <no-reply@nutrismart.local>

MEDICAL_WEB_SEARCH_ENABLED=false
MEDICAL_SERPER_API_KEY=
MEDICAL_PUBMED_FALLBACK=true
MEDICAL_REVIEW_MODE=off
```

Nếu đã có `.env`, giữ cấu hình đang hoạt động và chỉ sửa những biến cần thiết. File `backend/.env.example` trong repository có một số giá trị ví dụ dành cho cloud; không sử dụng nguyên connection string cloud để chạy local. Không commit `.env` hay khóa bí mật.

### Bước 5 — Chuẩn bị Ollama

Mở Ollama trên máy. Trong terminal mới, chạy:

```powershell
ollama pull gemma3
ollama pull gemma3:1b
ollama pull bge-m3
ollama list
```

Kiểm tra dịch vụ:

```powershell
Invoke-RestMethod http://localhost:11434/api/tags
```

Nếu Ollama chưa hoạt động, mở ứng dụng Ollama hoặc chạy `ollama serve` trong terminal riêng. Không chạy thêm instance nếu cổng 11434 đã được sử dụng bởi Ollama. Model chat nhỏ và model sinh lộ trình được cấu hình riêng; BGE-M3 dùng cho embedding tài liệu.

### Bước 6 — Chạy backend (Terminal 1)

Từ thư mục `backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Giữ terminal này hoạt động. Kiểm tra [http://localhost:8000/health](http://localhost:8000/health) (mong đợi `{"status":"ok"}`) và [Swagger UI](http://localhost:8000/docs).

Chỉ số health xác nhận API phản hồi, không chứng minh mọi model AI hoặc nguồn dữ liệu đã sẵn sàng. Nếu startup báo thiếu bảng, kiểm tra log DB và mục 9 trước khi tiếp tục.

### Bước 7 — Chạy frontend (Terminal 2)

Mở terminal mới tại thư mục gốc:

```powershell
cd frontend
npm ci
notepad .env.local
```

Nếu dự án không có `package-lock.json`, dùng `npm install` thay cho `npm ci`. Cấu hình:

```dotenv
VITE_API_URL=
```

Để trống `VITE_API_URL` khi chạy Vite local: proxy `/api` trong `vite.config.js` sẽ chuyển request sang `http://localhost:8000`. Nếu chạy backend ở địa chỉ khác, đặt biến này bằng URL gốc backend, **không thêm `/api/v1`**.

```powershell
npm run dev
```

Truy cập **[http://localhost:5173](http://localhost:5173)**. Nếu Vite tự chọn cổng khác, kiểm tra terminal và cập nhật Google origins/CORS nếu cần.

### Địa chỉ truy cập nhanh

| Thành phần | URL / cổng |
| --- | --- |
| Web | http://localhost:5173 |
| Backend API | http://localhost:8000/api/v1 |
| Health check | http://localhost:8000/health |
| Swagger / ReDoc | http://localhost:8000/docs · http://localhost:8000/redoc |
| Ollama | http://localhost:11434 |
| PostgreSQL | localhost:5433 |
| Redis | localhost:6380 |

## 5. Đăng nhập và dữ liệu mẫu

### Đăng ký tài khoản thông thường

1. Chọn **Đăng ký**, nhập họ tên, email, mật khẩu và xác nhận mật khẩu.
2. Xác thực mã PIN email. Khi `SMTP_HOST` để trống ở môi trường local, PIN xuất hiện trong log backend (`[email:console]`).
3. Khai báo hồ sơ sức khỏe, bệnh nền, dị ứng, sở thích, mục tiêu.
4. Đọc và đồng ý các mục bắt buộc về điều khoản và dữ liệu sức khỏe. Cloud AI là tùy chọn.
5. Hoàn tất và vào ứng dụng; tạo lộ trình từ trang Lộ trình khi đủ điều kiện.

### Tạo tài khoản demo (chỉ dùng database local thử nghiệm)

> **Cảnh báo:** Endpoint seed sẽ xóa và tạo lại các tài khoản demo cùng dữ liệu liên quan. Không chạy trên database thật hoặc khi cần giữ dữ liệu demo hiện tại. Không triển khai công khai endpoint demo hoặc mật khẩu mẫu; source hiện tại đăng ký router demo, cần kiểm soát truy cập/vô hiệu hóa trước production.

Mở Swagger, tìm `POST /api/v1/demo/seed` và thực thi, hoặc từ PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/demo/seed
```

Tài khoản mẫu theo `backend/app/routers/demo.py` sau khi seed thành công:

| Email | Vai trò | Mật khẩu demo |
| --- | --- | --- |
| `demo@nutrismart.vn` | ADMIN | `demo1234` |
| `expert1@nutrismart.vn` | EXPERT | `demo1234` |
| `user1@nutrismart.vn` | USER | `demo1234` |
| `user2@nutrismart.vn` | USER | `demo1234` |

Để kiểm tra kho tài liệu và dữ liệu minh họa, xem `backend/scripts/seed_knowledge_demo.py`. Script có thể cào URL bên ngoài nếu không dùng `--no-crawl`; đọc nội dung trước khi chạy. Ví dụ chạy bản không cào thêm bài từ Internet, sau khi seed demo và chuẩn bị Ollama:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts/seed_knowledge_demo.py --no-crawl
```

Chỉ tài liệu phù hợp trạng thái kiểm duyệt mới được sử dụng trong kho công khai/RAG. Nạp dữ liệu mẫu không đồng nghĩa mọi bài đã được chuyên viên phê duyệt.

## 6. Google Login trên Web

Phần này dành cho phiên bản **đã tích hợp bản cập nhật Google Auth + Food Safety**. Main tại mốc đối chiếu chưa chứa chức năng này; nếu chưa tích hợp, bạn vẫn có thể sử dụng đăng ký/đăng nhập bằng email.

### 6.1. Kiểm tra source

Từ thư mục gốc:

```powershell
Test-Path db/migrations/47_google_web_auth.sql
Test-Path backend/app/services/google_auth.py
Test-Path backend/tests/test_google_auth.py
```

Nếu nhóm chưa merge PR và bạn được cung cấp `HealthyRoute-Google-Auth-Food-Safety.py`, chỉ apply khi dự định tích hợp bản đó, working tree sạch, và script tương thích với source đang dùng:

```powershell
python "$HOME\Downloads\HealthyRoute-Google-Auth-Food-Safety.py" --check
```

Chỉ khi có `CHECK PASSED`, chạy:

```powershell
python "$HOME\Downloads\HealthyRoute-Google-Auth-Food-Safety.py" --apply
```

Nếu báo `STOP`, không ép ghi đè. Nếu PR đã merge hoặc các file Google Auth đã có đầy đủ thì không apply lại. Sau khi apply, làm migration 47 nếu volume đã được khởi tạo từ trước (mục 9).

### 6.2. Tạo Google OAuth Client ID

Tại [Google Cloud Console](https://console.cloud.google.com/):

1. Tạo/chọn project HealthyRoute và cấu hình Google Auth Platform (Branding, Audience).
2. Nếu ứng dụng đang Testing, thêm các email kiểm thử vào **Test users** trong Audience.
3. Trong Clients, tạo OAuth client loại **Web application**.
4. Thêm Authorized JavaScript origins: `http://localhost` và `http://localhost:5173`. Origin phải khớp host/cổng thực tế đang chạy.
5. Sao chép Client ID. Không cần redirect URI cho luồng JavaScript popup callback hiện tại; không cần Client Secret.

Thêm vào `backend/.env`:

```dotenv
GOOGLE_WEB_CLIENT_ID=YOUR_CLIENT_ID.apps.googleusercontent.com
```

Thêm vào `frontend/.env.local`:

```dotenv
VITE_GOOGLE_CLIENT_ID=YOUR_CLIENT_ID.apps.googleusercontent.com
```

Hai giá trị phải giống nhau. Dùng Client ID của môi trường bạn quản lý; không dùng thông tin đăng nhập hoặc secret của người khác. Khởi động lại backend và Vite sau khi sửa env. Nếu chưa cấu hình Client ID frontend, nút Google không hiện.

### 6.3. Sử dụng và bảo mật

- Tài khoản mới: chọn **Đăng ký bằng Google**, xác minh danh tính, bổ sung hồ sơ sức khỏe, đồng ý chính sách và vào Dashboard. Không yêu cầu mật khẩu hoặc PIN email riêng trong luồng Google, không có trang đăng ký thành công trung gian.
- Email đã tồn tại: chỉ thông báo tài khoản đã tồn tại; không tạo trùng hoặc tự liên kết tài khoản mật khẩu cũ.
- Tài khoản đã đăng ký bằng Google: chọn **Đăng nhập bằng Google**. Backend kiểm tra ID Token, nonce và định danh `sub`, sau đó cấp JWT của HealthyRoute. Tài khoản mới chỉ có quyền USER.
- Nếu chọn đăng nhập Google khi chưa có tài khoản Google trong HealthyRoute, thực hiện đăng ký Google trước. Đăng nhập truyền thống vẫn được giữ cho các tài khoản mật khẩu.
- Luồng hiện tại chỉ hỗ trợ Web. Google Auth không cấp quyền truy cập dữ liệu sức khỏe cho Google; không gửi hồ sơ sức khỏe trong quá trình xác thực danh tính.

API dự kiến của bản tích hợp: `GET /api/v1/auth/google/challenge`, `POST /api/v1/auth/google/start`, `POST /api/v1/auth/google/complete`.

## 7. Tùy chọn AI và kiểm duyệt

### Gemini Vision và Cloud AI

Lấy Gemini API key từ [Google AI Studio](https://aistudio.google.com/). Thêm vào `backend/.env`:

```dotenv
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
```

Vẫn giữ `LLM_PROVIDER=ollama` nếu muốn chat/sinh lộ trình chạy nội bộ. Việc đổi sang provider Gemini là cấu hình riêng; chọn model thực sự có quyền sử dụng. API Gemini có thể phát sinh chi phí theo hạn mức và chính sách của nhà cung cấp. Không đặt key Gemini trong frontend. Chức năng ảnh còn phụ thuộc đồng ý Cloud AI và khả năng kết nối dịch vụ.

### Trích dẫn nguồn y tế ngoài

Hệ thống ưu tiên kho RAG phù hợp trước. Khi bật tìm kiếm ngoài, có thể tìm theo chủ đề qua Serper hoặc PubMed, tùy cấu hình và quyền riêng tư:

```dotenv
MEDICAL_WEB_SEARCH_ENABLED=true
MEDICAL_SERPER_API_KEY=
MEDICAL_PUBMED_FALLBACK=true
```

Điền API key từ [Serper](https://serper.dev/) nếu muốn sử dụng kết quả Google qua dịch vụ này. Nếu không có key, PubMed có thể làm nguồn dự phòng cho chủ đề được hỗ trợ. Nguồn ngoài không tự trở thành tài liệu đã được chuyên viên duyệt. Chế độ xử lý nội bộ không nên gọi tìm kiếm ngoài trái với quyền riêng tư. Không cam kết mọi câu hỏi đều có nguồn liên quan.

### Duyệt y tế và lộ trình AI

Mặc định `MEDICAL_REVIEW_MODE=off` không nhận yêu cầu duyệt mới. Để trình diễn quy trình hai cấp trên môi trường local:

```dotenv
MEDICAL_REVIEW_MODE=on
```

Cấu hình thêm `MEDICAL_REVIEW_CONDITION_IDS`, `MEDICAL_REVIEW_INCLUDE_CUSTOM` theo danh mục và chính sách của nhóm (không tự đoán ID). Chế độ `demo` dùng danh sách `MEDICAL_REVIEW_DEMO_EMAILS`. Người dùng thuộc diện kiểm duyệt cần cấp quyền tương ứng; chuyên viên kiểm tra hồ sơ trước, sau đó kiểm tra/chỉnh sửa lộ trình AI và phê duyệt nếu đủ điều kiện. Không coi việc tắt chế độ tiếp nhận mới là cách bỏ qua hồ sơ đã thuộc diện kiểm soát.

Bản cảnh báo sở thích nâng cao hiển thị món/nhóm món có xung đột và ưu tiên lựa chọn phù hợp hơn. Không loại bỏ toàn bộ nhóm thực phẩm chỉ vì một món trong nhóm cần hạn chế. Tính an toàn luôn quan trọng hơn tỷ lệ sở thích.

## 8. Chạy Mobile

Bỏ qua mục này nếu chỉ cần Web. Backend và database phải đang chạy; điện thoại và máy tính cùng Wi-Fi, mạng cho phép kết nối nội bộ.

Từ thư mục gốc:

```powershell
cd mobile
npm ci
notepad .env.local
```

Nếu không có lockfile, dùng `npm install`. Dùng `ipconfig` để tìm IPv4 của máy tính, ví dụ `192.168.1.10`, rồi cấu hình (thay địa chỉ mẫu bằng địa chỉ thật):

```dotenv
EXPO_PUBLIC_API_URL=http://192.168.1.10:8000/api/v1
```

Lưu ý Mobile dùng URL có `/api/v1`, khác `VITE_API_URL` của Web. Không dùng `localhost` trên điện thoại thật để gọi backend máy tính.

```powershell
npx expo start --clear --lan
```

Mở Expo Go tương thích SDK hoặc development build, quét QR. Nếu không kết nối được, kiểm tra firewall, mạng Wi-Fi và thử mở `http://<IP-máy-tính>:8000/health` bằng trình duyệt trên điện thoại. Chỉ cho phép kết nối từ mạng riêng tin cậy. Phiên bản phát hành cần backend HTTPS.

Mobile hiện dùng đăng nhập hiện có, SecureStore cho phiên native và theo dõi bước chân khi app đang mở; Google Login Web không tự bổ sung Google Login native.

## 9. Cập nhật database và source

### 9.1. Pull phiên bản mới

Dừng frontend/backend đang chạy nếu cần cập nhật dependencies hoặc schema. Tại thư mục gốc:

```powershell
git status
```

Chỉ tiếp tục nếu working tree sạch và không có merge/rebase dở dang:

```powershell
git switch main
git pull --ff-only origin main
```

Nếu báo phân kỳ hoặc conflict, kiểm tra `git status` và `git log --oneline --left-right main...origin/main`. Không reset hard, force push hoặc xóa thay đổi của người khác để xử lý tự động.

### 9.2. Backup database trước khi nâng cấp

```powershell
docker exec nutrismart-db pg_dump -U postgres -d nutrismart -Fc -f /tmp/healthyroute-before-update.dump
docker cp nutrismart-db:/tmp/healthyroute-before-update.dump ./healthyroute-before-update.dump
```

Lưu backup ở nơi riêng và an toàn, không commit file dump chứa dữ liệu sức khỏe. Kiểm tra lệnh backup thành công trước khi thay đổi DB. Lệnh `docker cp` giúp tránh làm hỏng dữ liệu nhị phân khi redirect trên PowerShell.

### 9.3. Chỉ áp dụng migration chưa chạy

Kiểm tra schema hiện có và lịch sử nâng cấp của môi trường. Thư mục migrations có các file mang số thứ tự; không giả định tất cả file có thể chạy lại. Ví dụ dưới đây dành cho database đã có schema tương ứng các migration trước đó nhưng thiếu đúng migration được nêu.

Migration 46 — nguồn ngoài của AI chat:

```powershell
Get-Content -Raw -Encoding UTF8 db/migrations/46_chat_external_citations.sql | docker exec -i nutrismart-db psql -U postgres -d nutrismart -v ON_ERROR_STOP=1
```

Migration 47 — chỉ khi bản Google Auth đã có file này và database chưa nâng cấp:

```powershell
Get-Content -Raw -Encoding UTF8 db/migrations/47_google_web_auth.sql | docker exec -i nutrismart-db psql -U postgres -d nutrismart -v ON_ERROR_STOP=1
```

Dùng UTF-8 khi chạy SQL có tiếng Việt (PowerShell 7 được khuyến nghị). Nếu chạy Windows PowerShell 5.1 và gặp lỗi mã hóa, dùng `docker cp` để đưa file vào container rồi `psql -f`:

```powershell
docker cp db/migrations/46_chat_external_citations.sql nutrismart-db:/tmp/m46.sql
docker exec nutrismart-db psql -U postgres -d nutrismart -v ON_ERROR_STOP=1 -f /tmp/m46.sql
```

**Không chạy `backend/scripts/run_migrations.py` mặc định trên DB đang sử dụng:** source hiện tại có `reset=True` và thực thi `DROP SCHEMA public CASCADE`. Không dùng `docker compose down -v` để sửa lỗi migration. Nếu không chắc database đang ở phiên bản nào, kiểm tra cùng người quản lý DB trước khi chạy.

Sau khi nâng cấp, cài lại dependencies nếu thay đổi rồi khởi động lại backend và frontend theo mục 4.

### 9.4. Dừng hệ thống an toàn

Dùng `Ctrl+C` ở terminal frontend/backend/mobile. Dừng các container nhưng giữ dữ liệu:

```powershell
cd db
docker compose stop
cd ..
```

Khởi động lại bằng `docker compose up -d` trong `db`.

## 10. Kiểm thử và xử lý lỗi

### Build và kiểm tra

Từ thư mục gốc:

```powershell
cd frontend
npm run build
npm run lint
cd ../backend
.\.venv\Scripts\python.exe -m compileall -q app
```

Chỉ chạy pytest trên môi trường test/local riêng, không dùng DB production; đọc cấu hình fixtures trước khi chạy toàn bộ:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Nếu đã tích hợp Google Auth + Food Safety:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_google_auth.py tests/test_favorite_food_safety.py -q
```

Kiểm tra Mobile (tùy chọn):

```powershell
cd ../mobile
npm run check
npm run test:architecture
npm run export:android
```

Kiểm thử thủ công trên Web: đăng ký, PIN, đăng nhập, hồ sơ, tạo lộ trình, nhật ký, AI chat, nguồn trích dẫn, dịch bài viết, vai trò và các luồng chuyên viên. Với bản Google Auth, kiểm tra thêm đăng ký mới, email trùng, đăng nhập lại bằng Google, chưa đồng ý chính sách và cảnh báo khi thay đổi dị ứng/bệnh nền. Không dùng thông tin sức khỏe thật cho dữ liệu thử nghiệm.

### Lỗi thường gặp

| Hiện tượng | Cách kiểm tra / xử lý |
| --- | --- |
| `container ... is not running` | Mở Docker Desktop, chạy `cd db; docker compose up -d`, kiểm tra `docker ps` và log DB. |
| Backend không kết nối PostgreSQL | Kiểm tra `DATABASE_URL` dùng port host `5433`, user/db đúng và `pg_isready`. |
| `relation does not exist` / thiếu cột | Xác định migration còn thiếu, backup rồi áp đúng file; không reset toàn bộ schema. |
| Python lỗi import | Đứng trong `backend`, dùng `.venv` đúng và cài `requirements.txt`. |
| Không chạy được Vite | Kiểm tra Node 22.12+, dependencies, terminal báo port nào đang dùng. |
| Web báo network error / 404 API | Kiểm tra `/health`, backend port 8000 và cấu hình proxy `VITE_API_URL`. |
| Không nhận PIN | Local không SMTP: xem log backend. Nếu dùng SMTP, kiểm tra cấu hình và log lỗi gửi. |
| Nút Google không hiện | Kiểm tra đã tích hợp source Google Auth, `VITE_GOOGLE_CLIENT_ID` và đã restart Vite. |
| Google báo origin không hợp lệ | Thêm chính xác origin đang mở trong Google Cloud Console; kiểm tra Client ID và cổng. |
| Google báo chưa cấp quyền / Access blocked | Kiểm tra Audience, test users, loại OAuth client và chính sách tài khoản Google. |
| Google báo tài khoản đã tồn tại | Dùng cách đăng nhập đã đăng ký; không tự liên kết email trùng. |
| Chat không phản hồi hoặc chậm | Kiểm tra `ollama list`, API port 11434, model trong `.env`, log backend và tài nguyên máy. |
| Không có nguồn y tế ngoài | Kiểm tra cấu hình search, quyền riêng tư, quota và khả năng tìm thấy nguồn liên quan. |
| Không phân tích được ảnh | Kiểm tra Gemini key, consent Cloud AI, hạn mức và log backend. |
| Điện thoại không gọi được API | Kiểm tra IPv4, Wi-Fi, firewall, `EXPO_PUBLIC_API_URL` và backend bind `0.0.0.0`. |

## 11. Đóng góp và tài liệu tham khảo

### Quy trình Git

Không tự push vào `main`. Khi được nhóm thống nhất và đã kiểm thử, tạo nhánh làm việc hoặc sử dụng nhánh đã được phân công, commit thay đổi có chọn lọc rồi mở Pull Request vào `main`.

Ví dụ với riêng bản README này (tên nhánh chỉ là đề xuất, chạy khi bạn chủ động quyết định):

```powershell
git status
git switch -c docs/installation-guide
git add README.md
git diff --cached --check
git diff --cached --stat
git commit -m "docs: add HealthyRoute installation guide"
git push -u origin docs/installation-guide
```

[Tạo Pull Request README vào main](https://github.com/shenny1255-cmyk/NutriSmart-Agent/compare/main...docs/installation-guide?expand=1). Nếu nhánh đã tồn tại, dùng nhánh đó thay vì tạo trùng. Kiểm tra PR và merge sau khi được review.

Không commit `.env`, `.env.local`, API keys, secret JWT, Google Client Secret, ảnh/hồ sơ người dùng hoặc bản dump DB. Cấu hình local và dữ liệu demo chỉ dành cho môi trường phát triển; trước khi triển khai công khai cần HTTPS, bảo mật endpoint demo, giới hạn truy cập database và quản lý bí mật phù hợp.

### Tài liệu

- [Source code HealthyRoute](https://github.com/shenny1255-cmyk/NutriSmart-Agent)
- [Backend README](backend/README.md) · [Frontend README](frontend/README.md) · [Mobile README](mobile/README.md)
- [Vite 8 — yêu cầu Node.js](https://vite.dev/guide/)
- [FastAPI](https://fastapi.tiangolo.com/) · [Docker Compose](https://docs.docker.com/compose/)
- [Ollama — Gemma 3](https://ollama.com/library/gemma3) · [BGE-M3](https://ollama.com/library/bge-m3)
- [pgvector](https://github.com/pgvector/pgvector) · [NCBI E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25501/)
- [Google Identity Services — thiết lập Web](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) · [Xác thực ID Token](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)
- [Gemini API](https://ai.google.dev/gemini-api/docs) · [Expo SecureStore](https://docs.expo.dev/versions/v54.0.0/sdk/securestore/)
- [Figma — Google Sign-In Web (đề xuất)](https://www.figma.com/design/EuXpxd8kibGZFJXsVAWtLq)

Tài liệu BRD và ERD cũ nên được lưu riêng trước khi thay README gốc (ví dụ `docs/BRD.md`); README này tập trung vào cài đặt, vận hành và sử dụng dự án.
