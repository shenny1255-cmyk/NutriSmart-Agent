# Nút ngôn ngữ

Login, Register và các trang dùng AuthLayout có nút nhỏ ở góc trái trên. Dashboard dùng cùng nút thay danh sách ngôn ngữ cũ. Mỗi lần bấm chuyển VN → EN → 中文 → VN; không có dropdown. Nút có nhãn truy cập và tiêu đề cho biết ngôn ngữ hiện tại/tiếp theo, dùng được bằng bàn phím.

Người dùng mới mặc định tiếng Việt. Nếu đã chọn thì giữ lựa chọn trong localStorage và xuyên suốt đăng nhập/đăng ký/dashboard. Đổi ngôn ngữ không tạo lại form hay xóa dữ liệu đã nhập. Tên hiển thị và mã API tách nhau: vi/en/zh không đổi.

Nhãn chính của form, PIN, mật khẩu, thông báo và đồng ý được nối với bản dịch VI/EN/ZH. Nội dung lỗi tự do từ máy chủ chưa có bản dịch vẫn giữ nguyên. Nút Google dùng bộ hiển thị của Google và cấu hình locale của tích hợp hiện có.

Kiểm thử: node --test tests/*.test.mjs; npm run build; npm run lint. Kiểm tra thực tế: mặc định VN, bấm EN rồi 中文 rồi VN, giữ nội dung đã nhập, chuyển giữa Login/Register, không hiện dropdown; dashboard dùng cùng LanguageCycleButton.
