# Góp ý GVHD: hồ sơ y tế, kho tài liệu và lịch sử lộ trình

## Phạm vi đã triển khai

Triển khai nhóm 1, 2, 3 của tài liệu ngày 12/12. Giữ quyết định đã chốt: mọi mục tiêu đều cần Expert duyệt lộ trình; AI chỉ gợi ý cho Expert, người dùng xem đánh giá sau khi Expert xác nhận. Không bổ sung bộ tài khoản demo của nhóm 4.

### Hồ sơ y tế

- Mọi User có mục Hồ sơ y tế. Sau khi đồng ý chia sẻ và tải tệp, bản gốc được gắn ngay vào hàng đợi Expert, không đợi OCR và không yêu cầu đổi sang mục tiêu y tế. Có nút gửi các tệp nháp đã lưu từ phiên bản cũ.
- Mỗi tệp có ngày tải và trạng thái Đang áp dụng / Ngừng áp dụng. Bật/tắt không xóa bản gốc hoặc hủy chỉ định y tế còn hiệu lực.
- Expert có thể đánh giá thủ công hoặc yêu cầu AI nội bộ đọc tệp. Khi chưa có lộ trình: ghi hướng dẫn ăn uống và vận động. Khi có lộ trình: chọn Phù hợp / Cần điều chỉnh / Không phù hợp, kèm món ăn hoặc bài tập cần thay đổi và lý do. Danh sách có cả bài tập nâng cao trong lịch 7 ngày hiện tại.
- AI chỉ sử dụng mã món/bài có thật trong ngữ cảnh. Kết quả vẫn là bản nháp cần Expert đối chiếu, chỉnh sửa và xác nhận; không tự đổi kcal, bệnh nền, chỉ định hay lộ trình.
- Công bố đánh giá yêu cầu vai trò Expert, đồng ý chia sẻ còn hiệu lực, bộ tài liệu và phiên bản lộ trình không thay đổi. Không cho tự đánh giá hồ sơ của mình. Audit không ghi nội dung y tế.
- Người dùng xem được hướng dẫn đã xác nhận và các món/bài mâu thuẫn. Đánh giá cũ có cảnh báo khi bộ hồ sơ áp dụng hoặc lộ trình đã đổi.
- Tạo lộ trình có bước chọn hồ sơ cho mọi mục tiêu. Chỉ hồ sơ đang áp dụng và hướng dẫn đã được Expert xác nhận đi vào ngữ cảnh sinh lộ trình; OCR thô không được dùng như bệnh nền đã xác nhận. Các chỉ định còn hiệu lực vẫn được giữ dù bỏ chọn tài liệu.
- Thay đổi hồ sơ trong lúc AI tạo lộ trình hoặc trước khi Expert kích hoạt sẽ chặn dùng bản nháp cũ. Có hồ sơ y tế đang áp dụng thì mặc định giữ AI nội bộ khi chưa đồng ý CLOUD_AI_MEDICAL.

Giới hạn AI: tối đa 3 tệp mỗi lần, ngân sách 240 giây và 9.000 ký tự OCR. Nếu lịch có hơn 60 mục, AI chỉ đối chiếu 60 mục đầu, hiện cảnh báo và không kết luận toàn bộ là Phù hợp. Expert vẫn có danh sách đầy đủ để đối chiếu và chọn món/bài thủ công. Đây không phải kiểm chứng độ chính xác y khoa trên hồ sơ thực tế.

### Tên gọi và lịch sử

- Khu vực tổng hợp các trạng thái giữ tên Kho tài liệu; tab tài liệu, menu, tiêu đề và thông báo dùng thuật ngữ nhất quán.
- Khu vực người dùng đọc nội dung đã duyệt đổi thành Bài viết đã được công bố.
- Ẩn tab Lịch sử lộ trình khi API lịch sử chưa có mục nào; hiện lại khi có dữ liệu, kể cả sau khi tạo lộ trình mà chưa tải lại trang. Giữ nguyên màn xem chi tiết thực đơn/lịch tập cũ.
- Bản đã sinh xong chờ Expert hiển thị Lộ trình đang chờ duyệt, tách khỏi thông báo đang tạo.
- Sửa lỗi tìm bài viết viết hoa tiếng Việt trên locale C: bỏ dấu trước khi chuyển chữ thường và so khớp, vẫn escape ký tự LIKE.

## Triển khai

Migration mới là `66_medical_doc_active_status.sql` vì số 60 đã được dùng. Migration thêm `medical_attachments.is_active`, `medical_reviews.document_assessment` và mở rộng trigger nhận tài liệu. Có thể chạy lại an toàn; `_ensure_auth_schema()` tự dùng cùng file SQL.

```powershell
cd backend
.\.venv\Scripts\python.exe scripts/apply_migrations.py 66_medical_doc_active_status.sql
```

Khởi động lại backend và build frontend. Không dùng reset DB, không ghi cột BMI sinh tự động, không tự gộp main hoặc triển khai Vercel.

## Q/A

Kiểm tra trình duyệt với tài khoản giả lập tách biệt: Expert xem bản gốc, công bố đánh giá; User nhận hướng dẫn; ngừng áp dụng đánh dấu kết quả cũ; tài khoản chưa có lộ trình không thấy tab lịch sử. Đã kiểm tra bước chọn hồ sơ trong modal tạo lộ trình, thao tác hủy không thay dữ liệu. Tài khoản Q/A tạm đã được dọn, tài khoản luyện tập có sẵn được giữ.

Backend kiểm tra trên DB riêng `nutrismart_advisor_qa`, PostgreSQL 18 + pgvector 0.8.1 thật, chạy toàn bộ migration 01–66. Test đối chiếu migration và schema khởi động dùng `pg_dump` cài trực tiếp, có phương án Docker khi không có executable. Chưa chạy trên PostgreSQL 16 của môi trường triển khai thực tế.

```powershell
$env:PYTHONUTF8="1"
$env:LLM_PROVIDER="ollama"
$env:MEDICAL_TEST_ISOLATED="1"
# DATABASE_URL phải trỏ vào DB Q/A riêng đã áp migration.
python -m pytest tests -q -rs
```

Frontend: build thành công, lint các thành phần mới/sửa liên quan đạt, 39 test Node đạt. Cảnh báo bundle lớn của Vite vẫn còn.

Kết quả backend lượt cuối: **1.128 passed, 0 failed, 0 skipped**, còn 3 cảnh báo deprecation của thư viện. Bao gồm 7 test mới cho luồng hồ sơ và các test schema, duyệt lộ trình, luyện tập hiện có.

Thử AI/Ollama thật với ảnh hồ sơ hoàn toàn giả lập: trả về assessment `NO_PLAN` với hướng dẫn ăn uống/vận động, 1 điểm đối chiếu có trích dẫn và 3 câu hỏi, không cảnh báo lỗi; cờ `requires_expert_verification` vẫn bật. Kiểm tra này xác nhận luồng hoạt động, không thay thế đánh giá độ chính xác y khoa.
