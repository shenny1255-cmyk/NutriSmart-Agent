# Đồng bộ món quét với Nhật ký và Lộ trình

Đối chiếu từ `origin/main` tại `9c0790f`. Không có migration mới.

- Web đã có xóa thành phần và chọn bữa. Bổ sung chọn ngày theo giờ Việt Nam, giữ bản chỉnh sửa/trạng thái đã lưu khi điều hướng, và tách bản nháp giữa tài khoản.
- Mobile bổ sung sửa gram, xóa thành phần, gửi `scan_id` và danh sách thành phần cuối. Dinh dưỡng và nút lưu dùng đúng phần còn lại, không nhân khẩu phần lần hai.
- Server tính lại dinh dưỡng, khóa bản ghi lần quét khi lưu và không cho bỏ danh sách thành phần để vượt kiểm tra lưu trùng.
- Nếu không có bản ghi lần quét, chỉ nhận thành phần xác minh được từ bảng thực phẩm; vẫn giữ hệ số chín của cơm. Thành phần AI chưa xác minh yêu cầu phân tích lại hoặc chọn từ bảng.
- Bữa phụ vẫn lưu vào Nhật ký khi kỳ đã khóa. Trong kỳ đang mở, món phụ xuất hiện ở danh sách bữa phụ của Lộ trình; không tick một ô bữa phụ không tồn tại.
- Lộ trình hiển thị riêng món/kcal/thành phần thực tế đã ghi, bên cạnh món gợi ý. Kiểm tra đổi lộ trình trong cùng ngày không liên kết nhầm kỳ cũ.

## Kiểm tra

PostgreSQL QA riêng: 76 passed, 0 failed ở các bộ `test_vision_plan_sync`, `test_portion`, `test_plan_progress`, `test_few_shot`, `test_logged_meal_nutrition`, `test_gemini_vision`, `test_manual_meal_validation`.

Frontend: 6 kiểm thử `node --test tests/mealScan.test.mjs` đạt; `npm run build` thành công. Mobile qua kiểm tra kiến trúc và phân tích cú pháp JSX; chưa chạy trên thiết bị thật.

Đã thử giao diện web: bỏ thịt gà, chỉnh cơm còn 100 g, chọn bữa tối, rời trang/quay lại, lưu, và kiểm tra ô bữa tối cùng thành phần thực tế trên Lộ trình. Phần nhận diện ảnh trong lần thử giao diện này dùng phản hồi giả lập; API lưu, phân quyền và PostgreSQL dùng thật trong môi trường QA. Đây không phải kiểm định độ chính xác nhận diện ảnh.

Các concept đọc bài, bài đã lưu, Nhật ký và Phân tích món ăn mới được làm riêng trong Figma; chưa áp dụng toàn bộ thiết kế mới vào mã nguồn. Chức năng bài viết đã lưu hiện là đề xuất giao diện.
