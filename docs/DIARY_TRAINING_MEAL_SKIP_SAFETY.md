# Nhật ký luyện tập và cảnh báo bỏ bữa

- Nhật ký đọc lịch nâng cao theo ngày, tên từng bài, số hiệp đã làm, trạng thái và kcal dự kiến. Dùng bản chụp buổi cũ để không thay dữ liệu khi đổi/tắt lịch tập. Không tạo ActivityLog khi đọc, không cộng kcal dự kiến vào kcal thực tế.
- Khi không có lịch nâng cao, hiển thị vận động thường của lộ trình trong khoảng ngày áp dụng. Ghi vận động thủ công vẫn hoạt động.
- Cảnh báo dùng các bữa chính **được đánh dấu bỏ**, theo thứ tự sáng/trưa/tối và liên tục qua ngày. Thiếu dữ liệu không đồng nghĩa bỏ bữa; bữa phụ không tính vào chuỗi. Log thực phẩm có kcal dương ở bữa chính ngắt chuỗi tại bữa đó.
- 3 bữa liên tiếp: cam. 4 bữa: đỏ, khóa bỏ thêm trên UI và API. Gọi lặp cùng dấu bỏ bữa không tăng đếm; hủy dấu ghi nhầm và ghi thực phẩm luôn được phép. Kiểm tra theo người dùng, không riêng mỗi lộ trình; khóa hàng người dùng khi thay đổi để tránh request đồng thời vượt giới hạn.
- Ngưỡng 3/4 là **quy tắc ứng dụng**, không phải ngưỡng chẩn đoán hoặc quy định của NIDDK. Không có cảnh báo không chứng minh việc bỏ bữa là an toàn. Bù kcal bằng bữa phụ không tự xóa cảnh báo hành vi bỏ bữa chính.
- Nguồn y tế: [NIDDK: Low Blood Glucose (Hypoglycemia)](https://www.niddk.nih.gov/health-information/diabetes/overview/preventing-problems/low-blood-glucose-hypoglycemia). Cảnh báo nguy cơ tập trung đúng vào người đái tháo đường dùng insulin/một số thuốc; không suy diễn ai bỏ bữa cũng hạ đường huyết. Trong UI có phần mở rộng nguồn nội bộ và đường dẫn bản gốc.
- Không thêm migration, không thay dữ liệu production. Dữ liệu hiển thị thử nằm trong DB riêng `nutrismart_advisor_qa`; tài khoản giả `diary-safety-qa@example.com` / `Demo#2026QA` để xem mức đỏ và buổi tập một phần.

Kiểm thử bao phủ ngưỡng cam/đỏ, chuỗi qua ngày, thiếu dữ liệu, hủy/ghi bữa ăn, API chặn bữa tiếp theo, phân quyền đọc lịch, lịch cũ sau khi tắt tập, giới hạn số hiệp và không ghi trùng calo. Q/A web đã xác nhận trạng thái cam → đỏ, khóa nút bỏ bữa và nguồn mở rộng.

Kết quả: 69 test backend đạt ở lượt liên quan; lỗi metadata nguồn mới đã sửa và chạy lại đủ 8 test danh mục nguồn đều đạt. Frontend 39/39 test đạt, production build thành công. Không chạy lại toàn bộ bộ test backend trong thay đổi này.

## Tự thêm bài tập

Nhật ký → Vận động & Thể thao → **+ Bài tập khác…**: nhập tên, số phút và kcal đã biết/từ thiết bị. Bài chưa có MET nên không tự đoán calo, không tạo bản ghi trong danh mục Exercise chung. Lưu tên tại `ActivityLog.item_name_snapshot`, giữ `source_type=MANUAL` để đọc/xóa, tính tổng và đồng bộ vận động thường; không dùng kcal này để hoàn thành thay các hiệp nâng cao. Kiểm tra trần kcal theo thời lượng hiện có, từ chối thiếu tên/kcal, NaN hoặc nhập cả ID và tên.

Kiểm thử bổ sung: **42 test backend đạt** cho bài tự nhập, nhật ký thủ công, đồng bộ vận động và theo dõi nâng cao; build thành công. Q/A web đã lưu bài giả “Leo cầu thang tại nhà · QA”, 30 phút/120 kcal, hiển thị trong Nhật ký và giữ tiến độ nâng cao 1/11 hiệp.
