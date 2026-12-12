# Luyện tập, năng lượng và OCR hồ sơ y tế

## Đã cập nhật

- Luyện tập nâng cao thay thế vận động thường. Ngày chỉ hoàn thành khi đủ các hiệp và ghi buổi vào Nhật ký; đánh giá đợt gồm mức thực hiện luyện tập.
- Giữ buổi tập đã ghi và lịch sử thiết lập khi đổi hoặc tắt chế độ nâng cao.
- Tính lại kcal cần nạp theo chênh lệch năng lượng giữa lịch mới và vận động đã có trong mức nền. Không cộng thêm kcal Nhật ký vào phần còn cần nạp. Không thay khẩu phần đã ghi món.
- Hiện tổng kcal dự kiến cả chương trình, kcal ghi Nhật ký và số buổi; cập nhật khi đổi lịch.
- Chọn một hoặc hai hình thức tập; hai hình thức có tỷ lệ tổng 100%. Lịch thể hiện tỷ lệ thực tế theo thời lượng bài chính, không tính khởi động. Gợi ý theo mục tiêu và dụng cụ là quy tắc của ứng dụng, không phải tỷ lệ do WHO/ACSM quy định.
- 29 bài có minh họa CC0 từ Open Exercise Illustrations, kèm nguồn và giấy phép. Đi bộ, chạy bộ và lunge dùng 6 ảnh 3D mới tạo bằng image_gen; prompt và xuất xứ ở `frontend/public/training/open-exercise/GENERATED-3D.md`.
- Thu gọn nguồn tham khảo ở dinh dưỡng, năng lượng, kế hoạch vận động, đánh giá đợt và đề xuất món trong Lộ trình; mở khi cần đối chiếu. Bỏ khối nguồn bị lặp ở trang Luyện tập.
- OCR ảnh/PDF quét dùng model nhận ảnh riêng; xử lý hướng ảnh EXIF. Chọn tự nhận diện hoặc Việt/Anh/Trung/Nhật/Hàn/Pháp/Đức/Tây Ban Nha, giữ nguyên ngôn ngữ.
- Kiểm tra chính tả bằng AI nội bộ có cấu trúc JSON. Giữ chữ OCR gốc, chỉ áp dụng những gợi ý người dùng đã chọn và xác nhận. Lọc thay đổi số, đơn vị, liều, phủ định và dòng định danh nhận diện được.
- Không mất kết quả đọc trước khi AI lỗi; chặn cập nhật gợi ý đã cũ và sửa tài liệu đã gửi Expert. Audit chỉ lưu số lượng từ sửa, không ghi chữ hồ sơ.

## Cập nhật máy khác

Áp dụng trên DB đã có migration 01–63, từ thư mục `backend`:

```powershell
python scripts/apply_migrations.py 64_training_plan_tracking.sql 65_training_energy.sql
```

OCR chỉ gọi Ollama nội bộ. Khởi động `ollama serve`, cần model `gemma3` hoặc model tương đương có khả năng nhận ảnh. `gemma3:1b` không nhận ảnh. Cấu hình tùy chọn:

```dotenv
OLLAMA_OCR_MODEL=gemma3
OLLAMA_OCR_TIMEOUT_SECONDS=180
```

OCR không cần migration mới vì lưu metadata trong JSONB đính kèm hiện có. Khởi động lại backend và build lại frontend sau khi cập nhật.

## Kiểm tra

- 103 test backend liên quan đã qua trên DB PostgreSQL kiểm thử riêng: training, tracking, energy, mix, plan progress/check-in/history, medical attachments và OCR.
- 14 test frontend liên quan đã qua; Vite production build và lint các thành phần vừa sửa đã qua.
- Đã mở trình duyệt kiểm tra nguồn đóng/mở ở Lộ trình, ảnh đi bộ 3D và quét ảnh giả lập qua màn hình Hồ sơ y tế.
- Đã gọi model OCR thực với ảnh giả lập tiếng Anh và tiếng Việt. Chỉ số và nội dung chính đọc được; tiếng Việt vẫn có lỗi ở tiêu đề. Chưa đánh giá toàn bộ bộ tài liệu hay độ chính xác của mọi ngôn ngữ. Không coi kết quả OCR là chỉ định đã được chuyên viên xác nhận.
- DB thử nghiệm dùng PostgreSQL 18 với schema phục vụ các test này; chưa xác nhận toàn bộ migration mới trên môi trường PostgreSQL 16 + pgvector triển khai thực tế.
