# Bản vá checklist ngày 07/12/2026

Nhánh: `feat/checklist-completion`, phát triển từ `origin/main` tại `87fa938`.

## Đã làm

- Nhật ký: thêm, sửa, xóa nguyên liệu trong bữa ăn; backend tính lại kcal, protein, carb, chất béo và chất xơ từ bảng tham chiếu. Lưu snapshot riêng, không sửa món trong danh mục chung. Giữ thành phần từ phân tích ảnh đã xác nhận.
- Bữa phụ đã ghi trong Nhật ký hiện trên Lộ trình đúng ngày, có dấu hoàn thành và kcal thực tế; không ghi thì không tạo mục trống.
- Expert duyệt đổi thời gian: chia lại `period_days`, cập nhật kỳ đang mở, hạn check-in và ngày kết thúc lộ trình. Giữ các kỳ đã chốt; chặn yêu cầu lặp và tự duyệt.
- Sửa lỗi `/change-duration` đọc chiều cao từ trường không còn tồn tại; lấy số đo từ lịch sử cơ thể.
- Mọi yêu cầu AI tạo mới hoặc điều chỉnh qua API đều tạo bản nháp chờ Expert. Giữ lộ trình đang chạy trong khi chờ; chỉ kích hoạt và mở check-in sau duyệt. Người dùng chưa có ACTIVE vẫn thấy trạng thái chờ duyệt.
- Bản nháp không cung cấp thực đơn đang áp dụng và không thay mục tiêu kcal trong hồ sơ trước khi duyệt. Kiểm tra bản ACTIVE/check-in có thay đổi trước khi phê duyệt.
- Sửa lỗi unique index `uq_active_plan_per_user`: ghi trạng thái lộ trình cũ trước khi kích hoạt bản mới; có test ép thứ tự UUID gây lỗi.
- API tạo lộ trình bắt buộc cân nặng mục tiêu và số tuần với giảm cân, tăng cân, tăng cơ; không bỏ qua đánh giá rủi ro bằng cách bỏ trường trong request.
- Admin duyệt/từ chối tài liệu và xử lý phản hồi AI; Expert giữ quyền duyệt lộ trình. Hiển thị lý do từ chối và bộ lọc xem lại tài liệu.
- Admin có lựa chọn ẩn câu AI gốc trên UI người dùng. Giữ bản gốc phục vụ kiểm toán; loại câu đã ẩn khỏi ngữ cảnh hội thoại gửi AI.
- Kho nguồn: phủ 15 bệnh nền trong danh mục và các mục tiêu; 20 mục gồm 18 mục có tệp tham khảo gốc lưu nội bộ và 2 quy tắc ứng dụng. Có checksum SHA256, ngày đối chiếu, liên kết nguồn và nút tải bản gốc.
- Phân biệt rõ quy tắc kcal/bỏ bữa của ứng dụng với kết luận y khoa. Cập nhật nguồn hiển thị của các cảnh báo bệnh nền; thêm “Xem nguồn” cho đề xuất món.
- Thêm script nạp nguồn vào hàng chờ Admin, chạy lại không tạo trùng; không tự duyệt hay tự index RAG.
- Mobile: bổ sung trường mục tiêu, gọi đánh giá rủi ro và xác nhận rủi ro; hiển thị bản chờ Expert và bữa phụ thực tế.
- Cập nhật các test phân quyền cũ và sửa kiểm thử schema để chạy migration theo thứ tự phụ thuộc; startup dùng cùng SQL migration.

## Kiểm tra

- PostgreSQL riêng `nutrismart_test`, bật `MEDICAL_TEST_ISOLATED=1`: **974 passed**, 3 cảnh báo deprecation, không có lỗi.
- Frontend: `npm run build` thành công; lint không có lỗi, còn cảnh báo hiện hữu.
- Mobile: kiểm tra kiến trúc và phân tích cú pháp bằng oxlint thành công; chưa chạy trên thiết bị Android/iOS thật.
- Đã thử trình duyệt: form mục tiêu, gửi đổi thời gian, xác nhận kết thúc khi chưa đạt mục tiêu, bỏ bữa, đổi món, sửa nguyên liệu, bữa phụ, nguồn món, Admin từ chối tài liệu/xem lý do và ẩn phản hồi AI.
- Bộ đánh giá guardrails: recall bộ blind là 23/27 (85,2%), còn 4 ca bỏ sót; xem `backend/eval/results/guardrail_report.md`.
- Ollama thật: đã chạy câu hỏi gout/bệnh thận và sinh thực đơn qua pipeline. Lưu đầu ra trước/sau thay đổi prompt tại `backend/eval/results/checklist_live_before.json` và `checklist_live.json`.

## Giới hạn còn lại

- **Chưa nghiệm thu độ chính xác y khoa của AI.** `gemma3:1b` vẫn diễn giải sai một số khái niệm sau khi siết prompt. Thực đơn qua validator nhưng có `fallback_used=true`; không coi đây là bằng chứng AI tự sinh chính xác. Hai câu hỏi là smoke test, không phải đánh giá lâm sàng hay đánh giá RAG đầy đủ.
- PDF dùng cửa sổ in và “Lưu dưới dạng PDF”. Trình duyệt trong ứng dụng chặn cửa sổ bật lên; đã thêm thông báo, chưa xác minh thao tác lưu PDF cuối cùng trong trình duyệt này.
- Nguồn NICE về gout chặn tải trực tiếp (HTTP 403); bản lưu bổ sung là PDF NHS. URL thực tế của tệp được ghi trong manifest và hiển thị trên UI. Một số nguồn dùng chung tài liệu; số mục không phải số nghiên cứu độc lập.
- Tài liệu tóm tắt đã đối chiếu nguồn công khai vẫn cần người có chuyên môn thẩm định trước khi dùng trong báo cáo chính thức. Các tài liệu nạp vào RAG đang chờ Admin duyệt.

## Áp dụng sau khi pull

Đã áp migration 50–54 trên DB local `nutrismart` và DB riêng `nutrismart_test`; đã nạp 18 mục vào hàng chờ Admin của DB local, kiểm tra chạy lại không tạo trùng. Chưa tác động DB triển khai từ xa.

Từ thư mục `backend`, với `DATABASE_URL` trỏ đúng DB cần triển khai:

```powershell
python scripts/apply_migrations.py 50_goal_gain_weight.sql 51_goal_target_and_reject_reason.sql 52_skip_meal_and_duration_change.sql 53_diary_ingredients.sql 54_ai_answer_visibility.sql
python scripts/seed_scientific_sources.py
```

Khởi động lại backend/frontend. Admin duyệt nguồn phù hợp trước khi tài liệu được index vào RAG. Client API cũ tạo mục tiêu cân nặng cần gửi thêm `target_weight_kg`, `goal_weeks` và xác nhận rủi ro khi được yêu cầu.
