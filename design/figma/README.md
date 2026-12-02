# NutriSmart UI v3 – 20 màn hình / trạng thái

Bản thiết kế tối giản, tông xanh NutriSmart, thiết kế dựa trên các route Web hiện có. Các số liệu, bài viết và tài khoản trong hình là dữ liệu minh họa, không phải dữ liệu chạy thật. Admin/Expert dùng chung Dashboard tổng quan theo source; menu thay đổi theo vai trò.

## Cách nhanh: nhập SVG
Giải nén và kéo các file SVG vào canvas Figma Design. Mỗi SVG là một màn hình có kích thước ghi trong file. SVG không phải `.fig`; chữ có thể chuyển thành vector tùy Figma. Có thể nối nút toggle giữa frame 01 và 02 bằng Prototype.

## Cách tạo lớp chữ chỉnh sửa được trong Figma
Dùng Figma Desktop: Plugins > Development > New plugin, chọn Figma Design / plugin không UI (Run once). Figma tạo thư mục plugin gồm manifest và file JS. Giữ nguyên manifest (ID do Figma cấp), thay nội dung file JS mà manifest chỉ đến bằng nội dung `figma-generator.js`. Chạy plugin vừa tạo trên file thiết kế trống. Script tạo 20 frame có rectangle, text, line và icon vector; không truy cập mạng. Chưa chạy được trong Figma Desktop ở môi trường này nên nếu phiên bản API khác cần điều chỉnh. Không dùng trực tiếp file JS trên một trang web.

## Phạm vi
- Desktop: Dashboard User/Expert/Admin, trạng thái sidebar thu gọn, Lộ trình, Nhật ký, Phân tích món ăn, Trợ lý AI, Kho bài viết, Chi tiết bài viết, Hồ sơ, Duyệt tài liệu, Duyệt phản hồi AI, Người dùng, Danh mục, Nhật ký hệ thống.
- Tablet: Dashboard. Mobile Web: Dashboard, kho và chi tiết bài viết.
- SVG là thiết kế tham chiếu, không phải ảnh chụp hay pixel-perfect của bản chạy thật. Các trạng thái loading/error/modal khác không có trong bộ frame. Không thay đổi app React Native.

## Design tokens
Nền #F4F7F5 · Card #FFFFFF · Viền #DFE8E3 · Sidebar #132E25 · Accent #237851 · Text #193529 · Muted #587064. Gutter 12–32px, radius 8–16px. Sidebar 256px / 76px, mobile drawer. Thân bài và ảnh có cùng chiều rộng, nền trắng, cỡ chữ theo rem.


## Typography — font fix
Arial cho tiêu đề và nội dung, Regular/Bold. SVG ưu tiên Arial, có fallback Segoe UI/Liberation Sans; Figma generator ưu tiên Arial, dùng Inter nếu không có đủ hai kiểu Arial. Không cần tải font từ mạng khi chạy Web.
