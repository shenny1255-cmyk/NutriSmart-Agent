# Vòng dinh dưỡng và tốc độ tạo lộ trình

## Vòng dinh dưỡng

Vòng trước đây chuẩn hóa phần protein/carb/fat đã biết thành 100%, trong khi giữa vòng lại hiển thị tổng kcal nhật ký. Ví dụ 97,4 g protein + 194,2 g carb + 79,9 g fat chỉ quy đổi khoảng 1.885,5 kcal, còn nhật ký ghi 2.649 kcal.

Bản sửa dùng kcal nhật ký làm mẫu số: protein/carb ×4, fat ×9. Phần chưa phân bổ (ví dụ 763,5 kcal, khoảng 28,8%) hiển thị màu xám. Không tự suy ra gram còn thiếu. Chất xơ vẫn có thanh gram riêng, không cộng thêm vào vòng 4/4/9 để tránh tính trùng với carbohydrate.

Nếu kcal quy đổi vượt kcal nhật ký quá sai số làm tròn 1% (tối thiểu 1 kcal), vòng không hiển thị tỷ lệ và có cảnh báo kiểm tra dữ liệu. Tổng kcal/gram không bị sửa ngược vào nhật ký. VI/EN/ZH có chú thích và nhãn màu tương ứng. Thanh ngang vẫn so sánh gram, không biểu thị phần trăm mục tiêu.

## Tạo lộ trình

- Mặc định lấy tối đa 2 đợt món 7 ngày thay vì 4 đợt tuần tự, sau đó xếp đủ các ngày trong chương trình. Số món riêng có thể ít hơn; metadata chống lặp/thiếu nguồn món vẫn giữ nguyên.
- PLAN_JOB_BUDGET_SECONDS=240 là ngân sách gọi AI chung (30–600 giây); PLAN_PROGRAM_MAX_BATCHES=2 giới hạn số đợt (1–4). Có thể tăng số đợt nếu ưu tiên độ đa dạng và chấp nhận chờ lâu hơn.
- Mỗi đợt nhận một phần thời gian còn lại; không có thêm ngân sách mới sau mỗi lần thử. Lỗi/quá hạn dẫn đến dữ liệu dự phòng theo cơ chế đang có và được đánh dấu fallback_used, không gọi thêm nhiều đợt dự phòng giống nhau.
- Vẫn kiểm tra an toàn cuối. Luồng chỉ định y tế vẫn cần EXPERT duyệt cấp 2 trước khi kích hoạt.
- Kết quả đối chiếu sở thích được tính một lần cho mỗi tên món/bài tập trong yêu cầu, thay vì lặp lại trong mọi tổ hợp xếp lịch. Không dùng cache chung giữa tài khoản.

Phép đo cProfile trên cùng máy, bộ dữ liệu giả lập 28 ngày nguồn → lịch 90 ngày: khoảng 6,60 giây trước sửa và 1,22 giây sau sửa cho riêng bước xếp lịch. Đây không phải phép đo thời gian suy luận Ollama. Thời gian AI thực tế còn phụ thuộc mô hình, CPU/GPU và tải máy; chưa đo trọn lượt AI thật trong lần sửa này. Ngân sách AI không phải cam kết toàn bộ thao tác hoàn tất chính xác trong 240 giây.

## Kiểm tra

Frontend: node --test tests/*.test.mjs; npm run build; npm run lint.

Backend: pytest tests/test_plan_generation_speed.py tests/test_custom_program_schedule.py tests/test_plan_generator_structured.py tests/test_plan_meals.py tests/test_plan_safety.py tests/test_llm.py -q.

Đã kiểm tra trường hợp số liệu giống ảnh phản hồi, dữ liệu đủ/thiếu, nguồn kcal mâu thuẫn, giới hạn đợt, ngân sách dùng chung, AI lỗi, không bỏ kiểm tra dị ứng. Kiểm tra trình duyệt bằng thành phần thật với dữ liệu thử ở VI/EN/ZH. Test cần DB được bỏ qua khi DB thử không hoạt động; không chạy suite trên DB chứa dữ liệu thật.
