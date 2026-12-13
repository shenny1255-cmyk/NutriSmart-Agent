# Tinh gọn luồng demo trước bảo vệ — 13/12/2026

## Thay đổi

- Đăng ký web chỉ còn tài khoản, xác minh email, chỉ số cơ thể cơ bản và đồng ý điều khoản/xử lý dữ liệu. Không yêu cầu mục tiêu, bệnh nền hoặc dị ứng. Đăng ký thành công (email hoặc Google) chuyển về `/login?registered=1`, không lưu access token để tự đăng nhập.
- API vẫn trả token sau đăng ký để tương thích client cũ; hồ sơ thiếu mục tiêu dùng giá trị nền `MAINTAIN`. Khi tạo lộ trình, hộp thoại cho chọn mục tiêu, bệnh nền, dị ứng và yêu cầu xác nhận đã kiểm tra. Hồ sơ được lưu trước khi tạo; các bước duyệt Expert hiện có vẫn được giữ nguyên.
- Check-in web/mobile chỉ nhập cân nặng, mức vận động thực tế, mức tuân thủ và ghi chú. Vòng eo, năng lượng, đói, giấc ngủ không được gửi từ form mới. Backend giữ trường cũ tùy chọn `None`, nhận payload cũ, không suy diễn cảm nhận bị thiếu.
- Expert có lựa chọn “Tài liệu tải lên không phải hồ sơ y tế hợp lệ”. Dùng trạng thái `NEED_MORE_INFO` và mã `INVALID_MEDICAL_DOCUMENT`, hiển thị nhận xét cho người gửi. Chỉ ngừng áp dụng tệp thuộc lần gửi hiện tại; giữ nguồn đã duyệt trước đó. Từ chối tài liệu thường không tự đưa người dùng vào diện chỉ định y tế.
- `30ngay@nutrismart.vn`: giữ lộ trình cũ hoàn thành 30 ngày; chương trình hiện tại có 7 ngày nhật ký, 3 ngày được đánh dấu hoàn thành, kỳ đầu đến hạn hôm nay. Dời lịch cũ sớm hơn 4 ngày để không chồng lịch. Các kỳ mới chia `[7, 14, 14, 14, 7]` ngày, tổng 56 ngày.
- Không đổi kiến trúc hay thêm migration.

## Kiểm thử

- Toàn bộ backend trên PostgreSQL riêng `nutrismart_advisor_qa`, migrations 01–66, Ollama + pgvector: **1.136 passed, 0 failed, 0 skipped**. Bao gồm auth, Check-in, demo, hồ sơ y tế và các module AI offline.
- Sau đó bổ sung test Google qua API + PostgreSQL (giả lập ranh giới xác minh Google): **12 passed** cho `test_google_auth.py`, `test_google_account_link.py`, `test_defense_polish.py`. Kiểm tra đăng ký tối giản, đăng nhập lại, chặn đăng ký trùng và nonce replay.
- Frontend: **39 test pass**, production build thành công. Mobile: kiểm tra kiến trúc thành công và JSX lint không lỗi; chưa chạy trên thiết bị thật.
- Q/A trình duyệt: thông báo đăng ký thành công; khai báo mục tiêu/bệnh nền/dị ứng trong hộp thoại tạo; lý do tài liệu không hợp lệ ở Expert; kỳ demo “Đến hạn” chỉ hiện 4 nhóm nhập yêu cầu. Test API đã nộp Check-in thành công với 7 ngày nhật ký. Đã nạp lại demo để giữ kỳ đến hạn cho buổi trình diễn.
- Cố định ngày trong test luyện tập cũ để không phụ thuộc hôm chạy có phải ngày nghỉ; không thay logic giới hạn luyện tập.

## Google Sign-In: giới hạn xác minh thực tế

Môi trường test lúc đầu thiếu `GOOGLE_WEB_CLIENT_ID`; đã chạy lại backend bằng Client ID có sẵn trong cấu hình local của dự án gốc. Frontend lấy Client ID từ API challenge; Client ID frontend/backend gốc khớp nhau. Không đưa cấu hình local vào Git.

Nút Google tải được, nhưng Google trả lỗi **“The given origin is not allowed for the given client ID.”** trên cả `http://127.0.0.1:5173` và `http://localhost:5173`. Cần thêm đúng origin trong Google Cloud Console → OAuth Web Client → Authorized JavaScript origins; thêm origin triển khai thực tế nếu demo trên hosting. Chưa xác nhận đăng nhập Google bằng tài khoản thật từ đầu đến cuối vì bị chặn tại cấu hình Google. Các test API giả lập xác minh danh tính không thay thế bước này.
