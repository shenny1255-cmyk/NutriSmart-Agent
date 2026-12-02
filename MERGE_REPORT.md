# NutriSmart Agent — bàn giao tích hợp UI v3

## Source và kết quả đối chiếu
- Source chính: `NutriSmart-Agent-main (4).zip` (329 file). So sánh byte từng file với bản (3): toàn bộ 329 file giống nhau.
- Source bổ sung: `NutriSmart-Agent-UI-v3.zip`, bao gồm các yêu cầu in đậm đã thực hiện và 20 SVG Figma UI v3.
- Tích hợp 21 file đã thay đổi và 29 file mới từ UI v3; không có conflict ba chiều hoặc file gốc bị xóa.
- Dọn nhóm CSS breakpoint v2 trùng với breakpoint workspace v3 trong `frontend/src/index.css`, giữ các style sidebar; sửa hướng dẫn migration trong `UPDATE_NOTES.md` để tránh reset DB. Thêm báo cáo này.
- Figma là thiết kế tham chiếu SVG + script generator, không phải file .fig native. UI dùng chung layout và phân quyền gốc; không thay thế toàn bộ nghiệp vụ bằng mockup. React Native giữ nguyên.

## Chạy local (Windows PowerShell)
1. Giải nén. Sao chép `.env` backend/frontend từ bản đang chạy (không có secrets trong ZIP).
2. Bật Docker Desktop. Từ thư mục gốc, `docker compose -f .\db\docker-compose.yml up -d`.
3. Nếu DB cũ đã được tạo, chỉ áp dụng migration mới: `Get-Content .\db\migrations\40_profile_preferences.sql -Raw | docker exec -i nutrismart-db psql -v ON_ERROR_STOP=1 -U postgres -d nutrismart`. Không reset schema hoặc xóa volume. Nếu DB mới, Docker chạy các migration khi khởi tạo.
4. Terminal backend: `cd backend`, `python -m venv .venv`, `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`. Nếu dùng môi trường cũ đã cài đủ dependencies thì không cần cài lại. Cần DATABASE_URL và SECRET_KEY hợp lệ trong `.env`.
5. Terminal frontend: `cd frontend`, `npm ci`, `npm run dev`. Với local, `VITE_API_URL=http://localhost:8000` hoặc để trống để Vite proxy. Web: http://localhost:5173; API: http://localhost:8000/docs.

## Kiểm tra lần tích hợp
- 45 file JS/JSX parse thành công, các import/export tương đối cấp module đều tìm thấy file đích.
- 136 file Python parse AST thành công; hai test schema sở thích/URL nguồn chạy trực tiếp đạt.
- 20 SVG parse XML thành công.
- Đã thử npm ci với Node 22.16.0 nhưng hết thời gian và không cài đủ dependencies; chưa chạy được Vite build, chưa xác minh UI thực tế, API tích hợp, Docker/Postgres hay Figma native. Không tuyên bố build hoàn chỉnh.
- Chưa push lên GitHub: không có URL/nhánh đích được chỉ định; ZIP là source đã hợp nhất.
