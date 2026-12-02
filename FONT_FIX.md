# NutriSmart UI v3 — sửa font tiếng Việt

- Thống nhất Arial cho tiêu đề, nội dung, menu, biểu đồ và form; fallback Segoe UI/Liberation Sans/sans-serif. Mã kỹ thuật vẫn dùng monospace.
- Bỏ import font từ Google Fonts và Fontshare; giữ nguyên cỡ chữ, màu và bố cục responsive hiện có, giảm nhẹ tracking nhãn sidebar.
- Đồng bộ bản xem trước bài viết và 20 SVG/Figma generator.
- Không đổi backend, database, mobile, API hoặc dữ liệu.

## Áp dụng cho project đang chạy
Dừng frontend, giải nén ZIP patch vào thư mục NutriSmart-Agent-main (nơi có frontend, backend, db) và đồng ý thay thế file. Giữ nguyên .env, node_modules, .venv và Docker. Chạy npm run dev trong frontend rồi Ctrl+F5 trong trình duyệt.

Nếu lỗi là chữ bị mã hóa sai từ dữ liệu API (ví dụ Tiáº¿ng Viá»‡t) thay vì sai kiểu font, cần kiểm tra dữ liệu/API riêng. Không tự động thay đổi nội dung database.
