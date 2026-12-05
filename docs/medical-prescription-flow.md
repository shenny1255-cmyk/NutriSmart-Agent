# Luồng theo chỉ định y tế – MVP

## Phạm vi

USER đăng ký với mục tiêu MEDICAL, chọn ảnh/PDF trong popup, đồng ý duyệt chuyên môn, hoàn tất tài khoản rồi tải tài liệu. Trang **Hồ sơ y tế** cho phép đọc bằng AI, đối chiếu nội dung và gửi EXPERT. Người dùng hiện có mở trang này sau khi cập nhật mục tiêu trong Hồ sơ.

Khi người dùng hiện có đổi mục tiêu sang MEDICAL trong Hồ sơ, popup đính kèm mở ngay. Lưu mục tiêu mới cần đồng ý MEDICAL_REVIEW và ít nhất một tài liệu nháp. Tệp được tải trước khi cập nhật mục tiêu; nếu tải lỗi, giữ phần chưa tải để thử lại và chưa lưu mục tiêu mới. Sau khi lưu thành công, chuyển sang Hồ sơ y tế để đọc/đối chiếu và xác nhận gửi cấp 1, không tự xác nhận OCR thay người dùng.

1. USER tải giấy chỉ định: PDF không khóa tối đa 8 trang, JPG/PNG, 10 MB/tệp; tối đa 8 tệp/lần gửi và 20 tệp/tài khoản.
2. AI đọc chữ: PDF có chữ được trích xuất trực tiếp; ảnh và PDF quét dùng Ollama nội bộ. Kết quả chưa được duyệt, không tự trở thành chỉ định.
3. USER kiểm tra bản gốc/nội dung, xác nhận gửi cấp 1. Nếu AI không đọc được, EXPERT vẫn có thể đối chiếu bản gốc thủ công.
4. EXPERT xem tài liệu, xác nhận đã đối chiếu, duyệt mức năng lượng và hướng dẫn; hoặc yêu cầu bổ sung/gặp bác sĩ.
5. Sau APPROVED/ADJUSTED, hệ thống tự yêu cầu AI tạo bản nháp (mặc định 90 ngày, 6 đợt). AI chỉ nhận hướng dẫn đã được EXPERT xác nhận, không nhận văn bản OCR thô.
6. Bản nháp có trạng thái PENDING_EXPERT_REVIEW. EXPERT kiểm tra/chỉnh sửa trong **Duyệt lộ trình AI**.
7. Khi phê duyệt cuối, backend kiểm tra phiên bản chỉ định, quyền đồng ý, kcal và quy tắc an toàn hiện có. Chỉ khi đạt mới kích hoạt ACTIVE và mở check-in. Đây là kiểm tra phần mềm, không phải chứng nhận phù hợp y khoa.

## Quyền

| Vai trò | Quyền |
|---|---|
| USER | Hồ sơ, tài liệu của mình, nhật ký, lộ trình được phép sử dụng |
| EXPERT | Duyệt bài viết/tài liệu sức khỏe, phản hồi AI, hồ sơ cấp 1 và lộ trình cấp 2; không tự duyệt hồ sơ của mình |
| ADMIN | Đọc/lọc nhật ký hệ thống; xem bài viết chờ duyệt và AI bị báo cáo ở chế độ chỉ đọc; tạo/xóa tài khoản và đổi vai trò USER/EXPERT/ADMIN. Không duyệt nội dung sức khỏe, hồ sơ y tế hoặc lộ trình. |

Backend kiểm tra vai trò thực tế từ DB, không tin vai trò lưu trong trình duyệt. ADMIN được gọi GET /auth/me, GET /admin/audit, các API quản lý tài khoản /admin/users, GET /expert/documents/pending, GET /expert/documents/{id}/preview và GET /expert/chat-flags. Các API quyết định chuyên môn vẫn yêu cầu EXPERT; admin không được đọc bản gốc hồ sơ y tế. Đổi vai trò tăng token_version để buộc tài khoản đích đăng nhập lại. Nhật ký trả về chỉ thông tin thao tác và metadata cho phép, loại nội dung sức khỏe khỏi before/after.

## Tài liệu riêng tư

Migration 48 tạo bảng medical_attachments. Nội dung gốc lưu BYTEA trong DB, không có đường dẫn public, không vào kho bài viết/RAG. Chỉ chủ sở hữu và EXPERT có đồng ý MEDICAL_REVIEW còn hiệu lực được tải bản gốc đã gửi duyệt. EXPERT có thể gặp thông tin định danh trong giấy; giao diện không cam kết ẩn danh bản gốc. MVP kiểm soát theo vai trò EXPERT, chưa có phân công riêng từng chuyên viên.

Tệp đã gửi duyệt không sửa/xóa qua API nháp; bổ sung bằng tài liệu mới. Tệp chọn lúc đăng ký chỉ ở bộ nhớ trước khi tài khoản được tạo; tải lại trang sẽ cần chọn lại. Nếu tải nhiều tệp lỗi giữa chừng, những tệp đã tải được giữ trên máy chủ và chỉ phần còn lại được thử tiếp.

## Cài đặt

- Cài lại backend/requirements.txt; bổ sung Pillow và pypdfium2.
- Chạy db/migrations/48_medical_attachments.sql trên DB đã có các migration trước đó. Volume Docker có sẵn không tự chạy migration mới.
- Đặt MEDICAL_REVIEW_MODE=on trong backend/.env rồi khởi động lại backend. .env.example không tự ghi đè .env đang dùng.
- OLLAMA_BASE_URL phải trỏ dịch vụ nội bộ nếu giữ giấy tờ trong máy; dùng mô hình có khả năng đọc ảnh cho OLLAMA_MODEL. OLLAMA_CHAT_MODEL là cấu hình riêng của chat. AI đọc ảnh có thể chậm hoặc thất bại; UI hiển thị cần đối chiếu thủ công.
- Hồ sơ nháp từ trước patch thiếu medical_directive_id không được phê duyệt cuối; cần tạo lại từ chỉ định còn hiệu lực.

## Kiểm thử

Frontend: node --test tests/*.test.mjs; npm run build; npm run lint (chạy trong frontend).

Backend: test_medical_attachments.py và test_medical_role_boundary.py kiểm tra định dạng, kích thước, PDF quét/khóa, trạng thái lỗi, xác nhận cấp 1, phiên bản chỉ định và quyền ADMIN. test_medical_document_workflow.py chạy API thật với DB kiểm thử riêng khi MEDICAL_TEST_ISOLATED=1, dữ liệu AI mô phỏng; không dùng DB đang chứa dữ liệu thật để chạy suite.

Kiểm tra thủ công cả VI/EN/ZH: đăng ký MEDICAL → popup → chọn giấy → tải → đọc AI → xác nhận → EXPERT cấp 1 → chờ AI → EXPERT cấp 2 → USER mở lộ trình. Kiểm tra thêm sai loại tệp, AI ngừng hoạt động, yêu cầu bổ sung, rút đồng ý, truy cập tài liệu của người khác, ADMIN truy cập URL duyệt trực tiếp và phiên bản chỉ định bị thay thế.

## Giới hạn MVP

AI/OCR thực tế cần được thử bằng giấy mẫu đã che dữ liệu cá nhân trên máy triển khai. Chưa có hàng đợi OCR bền vững, phân công EXPERT, đánh dấu vùng chữ sai, tự động che định danh, chính sách lưu trữ/xóa hồ sơ đã gửi hay mã hóa riêng từng tệp. Hai cấp duyệt chưa bắt buộc hai EXPERT khác nhau. Các ràng buộc y tế dạng văn bản vẫn cần EXPERT đối chiếu; backend không hiểu mọi chỉ định tự do.
