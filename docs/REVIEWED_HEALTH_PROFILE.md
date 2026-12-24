# Hồ sơ y tế được chuyên viên xác nhận

Expert đọc tệp gốc và mở **Nhập & duyệt hồ sơ**. Popup gồm ba bước: tổng hợp tình
trạng sức khỏe, dị ứng, thuốc/chỉ số có liên quan; nhập hướng dẫn ăn uống/vận động;
đối chiếu và xác nhận trước khi công bố. AI chỉ gợi ý riêng cho Expert, không tự
điền bệnh nền, chỉ định hoặc các ô xác nhận.

Với hồ sơ thuộc diện y tế, quyết định cấp 1 và bảng tổng hợp được lưu cùng giao
dịch. Với mục tiêu thường, Expert công bố bảng tổng hợp mà không phát hành chỉ
định y tế. Lộ trình AI mới ở mọi mục tiêu vẫn cần Expert duyệt trước khi áp dụng.

## Dữ liệu và tạo lộ trình

- Mỗi bản được xác nhận lưu tại `medical_reviews.document_assessment.clinical_profile`,
  gồm phiên bản, người duyệt, thời điểm, tài liệu nguồn và liên kết bản trước.
- Chỉ các bản có xác nhận phía server và review đã kết thúc (`APPROVED`, `ADJUSTED`,
  `CLEARED`) được dùng. Không sử dụng OCR thô, gợi ý AI hoặc yêu cầu đang chờ duyệt.
- `reviewed_health.merge_into_generation` đưa hồ sơ hiện hành vào snapshot tạo
  lộ trình, cả lúc tiếp nhận API và lúc worker chạy. Worker lấy lại ràng buộc hiện
  hành để không giữ nhầm dị ứng của bản đã được chuyên viên thay thế.
- Bệnh nền và dị ứng đã xác nhận được gộp với thông tin tự khai qua
  `medical_findings.for_user`, nên cả prompt, bộ lọc thực đơn/vận động và kiểm tra
  kích hoạt lộ trình đều nhận được dữ liệu. Các ghi chú thuốc/chỉ số chỉ là ngữ
  cảnh đã được Expert xác nhận; hệ thống không tự chẩn đoán hay chỉnh liều.
- Tắt tệp tham khảo không tự xóa bệnh nền/dị ứng đã xác nhận. Muốn sửa thông tin
  này phải gửi yêu cầu để Expert phát hành bản mới. Rút đồng ý MEDICAL_REVIEW
  ngừng dùng bảng tổng hợp làm tham khảo tạo lộ trình, nhưng chủ hồ sơ vẫn xem lại
  lịch sử của mình; chỉ định và các quy tắc an toàn hiện có vẫn được giữ.
- Hash của hồ sơ tham gia kiểm tra phiên bản job; thay đổi giữa lúc AI tạo và
  lưu kết quả sẽ bị chặn. Dữ liệu y tế tiếp tục đi qua chính sách đồng ý và AI
  cục bộ hiện có, không mở thêm đường gọi cloud.

## Người dùng gửi cập nhật

Người dùng xem bản đã duyệt, nguồn và lịch sử trong **Hồ sơ y tế**. Nút **Bổ sung /
điều chỉnh** hỗ trợ tải/chụp hồ sơ mới hoặc yêu cầu sửa thông tin/hướng dẫn mà
không bắt buộc có tệp mới. Tệp và nội dung yêu cầu được lưu cùng giao dịch qua
`POST /medical/requests/upload`; yêu cầu không có tệp dùng `POST /medical/requests`.
`GET /medical/profile` chỉ trả hồ sơ của tài khoản đang đăng nhập.

Bản đã duyệt được giữ trong lúc yêu cầu mới chờ xử lý. Với chỉ định cũ còn hiệu
lực, việc bổ sung tài liệu không tự khóa lộ trình; kiểm tra hạn chỉ định, thay đổi
hồ sơ/check-in và an toàn của lộ trình vẫn chạy. Chuyên viên yêu cầu bổ sung hay
gặp bác sĩ có thể gửi nhận xét cho người dùng qua luồng quyết định hiện có.

Không có migration mới: tái sử dụng cột JSONB đã có trong migration 66. Khi triển
khai vào DB cũ vẫn cần áp đầy đủ các migration hiện hữu.

## Kiểm tra

- Backend: `pytest tests` trên PostgreSQL QA có schema từ migration,
  `MEDICAL_TEST_ISOLATED=1`: **1162 passed, 4 skipped**.
- Các test mới: phiên bản bất biến, quyền Expert/Admin, đồng ý, tài liệu thuộc
  đúng tài khoản, xung đột phiên bản, hồ sơ mục tiêu thường/y tế, giữ bản cũ khi
  chờ duyệt, chỉ định hết hạn và snapshot API tạo lộ trình nhận ràng buộc đã duyệt.
- Frontend: 45 test hiện có qua; build và lint chạy thành công (còn cảnh báo cũ).
- Trình duyệt thật với DB demo riêng và tệp giả lập: Expert nhập/duyệt, người dùng
  xem bản đã duyệt, gửi yêu cầu sửa, bản cũ được giữ; kiểm tra 1440px và 390px.
