# Giao diện Web v2

- App.jsx: sidebar desktop 256/76px, toggle ở topbar, localStorage ghi nhớ trạng thái; giữ menu theo vai trò; nhãn truy cập và tooltip khi thu gọn; menu mobile đóng được bằng Escape; thêm lối vào hồ sơ ở chân sidebar desktop.
- index.css: nền sạch, card trắng, viền nhẹ, topbar và sidebar mới; dashboard responsive theo chiều rộng nội dung.
- dashboard.jsx: tiêu đề và chỉ số rõ ràng, tách gợi ý bữa ăn khỏi biểu đồ, thêm lối tắt Nhật ký (không đưa chức năng nhập bước chân trở lại Dashboard).
- design/figma: 2 bản thiết kế SVG có thể nhập Figma. Không phải .fig. Dữ liệu mẫu chỉ để minh họa.
- Backend, mobile React Native, cơ sở dữ liệu và các sửa đổi nghiệp vụ trước đó giữ nguyên.

Chạy frontend: `cd frontend`, `npm install`, `npm run dev` (giữ .env hiện có của bạn). Không ghi đè database hoặc .env riêng khi cập nhật source.
