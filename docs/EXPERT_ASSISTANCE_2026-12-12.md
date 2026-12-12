# Hồ sơ y tế và hỗ trợ Expert — 12/12/2026

- Tất cả mục tiêu tiếp tục cần Expert duyệt lộ trình trước khi áp dụng; không bật cơ chế người dùng tự xác nhận để bỏ duyệt.
- Người dùng tải/chụp tài liệu và gửi bản gốc cho Expert. Giao diện không tự đọc chữ, ghi chú AI hay yêu cầu sửa kết quả OCR. Dữ liệu OCR cũ không được dùng làm bệnh nền đã xác nhận.
- Expert chủ động chọn tối đa 3 tệp mỗi lần để AI cục bộ hỗ trợ đối chiếu. Gợi ý có câu trích và số trang; các câu trích không tìm thấy trong phần chữ đọc được sẽ bị loại. AI có thể đọc sai, Expert vẫn phải kiểm tra bản gốc.
- Quyền Expert, phạm vi hồ sơ, trạng thái chờ duyệt và đồng ý sử dụng dữ liệu được kiểm tra. Sau khi AI chạy, kiểm tra lại đồng ý, trạng thái và nội dung tệp trước khi trả kết quả.
- Gợi ý không tự cập nhật hồ sơ, kcal, chỉ định, ô xác nhận đã đối chiếu hay kho tài liệu. Nội dung đọc và gợi ý không được lưu vào audit.
- Cải thiện độ tương phản giao diện tối và màu logo sáng/tối. Thông báo tạo lộ trình: “Lộ trình đang được tạo và kiểm tra bởi chuyên viên.”

Không thêm migration. Các API sửa/đọc OCR dành cho người dùng cũ trả 410; luồng tải bản gốc tiếp tục hoạt động.

## Kiểm tra

- 74 test backend liên quan hồ sơ, tài liệu, rủi ro mục tiêu, duyệt lộ trình và luyện tập đạt trên PostgreSQL thử nghiệm riêng. Chưa chạy lại toàn bộ bộ test hoặc kiểm chứng toàn bộ migration trên PostgreSQL 16 + pgvector sản xuất.
- 14 test frontend đạt; build và lint các thành phần thay đổi đạt.
- Kiểm tra trình duyệt: hồ sơ người dùng chỉ hiển thị bản gốc; AI/Ollama đọc một ảnh hồ sơ giả lập và trả gợi ý có câu trích/trang cho Expert, không tự điền quyết định; chuyển sáng/tối thay màu logo và nền/chữ đúng. Đã dọn tài khoản giả lập sau thử nghiệm.
- Mỗi yêu cầu AI giới hạn 240 giây và phần chữ đưa vào ngữ cảnh; nếu không đọc đủ sẽ cảnh báo Expert kiểm tra toàn bộ bản gốc.
