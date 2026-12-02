# NutriSmart Web UI v3

## Thay đổi
- Gỡ nền ảnh nhà bếp ở body; dùng nền sáng trung tính, bề mặt card trắng nhất quán.
- ArticleDetail: header, cover, mục lục, nội dung dùng chung một khung trắng, cùng chiều rộng tối đa; ảnh giữ tỷ lệ; nguồn URL đầy đủ ở cuối bài và liên kết đọc gốc ở đầu; giữ chọn cỡ chữ.
- Articles: grid tự thích ứng với chiều rộng vùng nội dung; thanh lọc wrap; đồng bộ query tìm kiếm/danh mục trong URL; giữ quyền cập nhật danh mục.
- App/index.css: chiều rộng linh hoạt, sidebar 256/76px, drawer trên mobile, topbar sticky, spacing clamp; container queries theo chiều rộng nội dung thay vì chỉ theo viewport; bảng có scroll ngang riêng; chat dùng dvh.
- Các route và chức năng nghiệp vụ, Backend, DB, React Native giữ nguyên.
- design/figma: 20 SVG, script tùy chọn tạo frame native Figma (chưa chạy trên Figma Desktop), tài liệu cách nhập. Thiết kế là mockup tham chiếu, số liệu mẫu.

## Kiểm tra
45 file JS/JSX parse thành công bằng TypeScript parser; CSS parse thành công bằng PostCSS; 20 SVG parse và render thành công. Kiểm thử fixture HTML/CSS độc lập bằng Chromium tại 320, 390, 640, 768, 1024, 1280, 1440, 1920px, với 2 trạng thái sidebar: không tràn ngang toàn trang, header/cover/body cùng chiều rộng. Fixture không phải ứng dụng React chạy thật. Không chạy được npm ci đầy đủ do thiếu package trong cache và thử tải mạng không hoàn thành; chưa build Vite, chưa test API hoặc toàn bộ trang thực tế; chưa xác minh zoom thực tế trên máy người dùng.

## Cập nhật
Dừng Vite, giữ `.env` frontend/backend và dữ liệu Docker của máy. Chỉ cần thay thư mục `frontend/src` bằng bản mới nếu đang dùng v2; sau đó `npm run dev` trong frontend. Nếu giải nén mới, sao chép `.env` cũ và `npm ci`, `npm run dev`. Không cần reset DB, không chạy `docker compose down -v`.
