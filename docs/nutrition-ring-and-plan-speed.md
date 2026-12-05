# Vòng dinh dưỡng và tốc độ tạo lộ trình

## Vòng dinh dưỡng

Vòng hiện so sánh **gram của các chất có số liệu dương**, đồng nhất đơn vị với các thanh bên cạnh. Không quy đổi sang năng lượng 4/4/9. Ví dụ 97,4 g protein + 194,2 g carb + 79,9 g fat cho tỷ lệ khoảng 26,2% / 52,3% / 21,5%; lát protein lớn hơn chất béo.

Chất bằng 0, thiếu hoặc không hợp lệ không có lát màu và không có chú thích trong vòng. Chất xơ có số liệu dương được thêm với màu riêng; bằng 0 thì bỏ. Không thêm phần xám “Chưa xác định”. Nếu không có chất nào dương, giữ nền vòng trung tính và ghi chưa có dữ liệu, không tạo lát giả.

Số kcal giữa vòng vẫn là tổng năng lượng nhật ký, độc lập với tỷ lệ gram. Đây là so sánh các chỉ số gram hiển thị, không phải thành phần năng lượng hoặc phần trăm mục tiêu. Tổng kcal/gram không bị sửa ngược vào nhật ký. Các hàng chi tiết vẫn giữ 0 hoặc dấu —, cùng cảnh báo thành phần chưa đủ. VI/EN/ZH có chú thích và nhãn màu tương ứng.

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

Đã kiểm tra số liệu giống ảnh phản hồi, protein lớn hơn fat theo gram, chất xơ xuất hiện khi dương, lọc chất bằng 0/thiếu/không hợp lệ và giữ màu theo đúng chất. Kiểm thử giới hạn đợt, ngân sách AI, dữ liệu dự phòng và dị ứng nằm trong bản sửa tốc độ trước đó. Test cần DB được bỏ qua khi DB thử không hoạt động; không chạy suite trên DB chứa dữ liệu thật.
