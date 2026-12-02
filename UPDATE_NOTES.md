# Các thay đổi theo yêu cầu

- Web Dashboard: đổi nhãn mục tiêu cần nạp; chuyển form bước chân sang Nhật ký (chỉ ngày hiện tại), giữ API và tự tick lộ trình.
- Web Đăng ký/Hồ sơ: thêm món ăn và hoạt động tự nhập (tối đa 10 mục mỗi nhóm), cho tự khai báo bệnh nền. Backend lưu JSONB, kiểm tra dữ liệu và đưa sở thích vào ngữ cảnh AI.
- Bài viết: thêm URL nguồn tùy chọn cho bài tự viết/tải lên; kiểm tra HTTP/HTTPS; hiển thị liên kết ở chi tiết bài.
- Thêm 6 URL tham khảo vào danh sách chờ duyệt của script seed hiện có. Không tự duyệt các nguồn mới.

## Cập nhật DB
Với database đang sử dụng, chỉ áp dụng `db/migrations/40_profile_preferences.sql` (lệnh idempotent). Backend cũng tự bổ sung cột khi khởi động. Từ thư mục gốc trên Windows PowerShell:

```powershell
Get-Content .\db\migrations\40_profile_preferences.sql -Raw | docker exec -i nutrismart-db psql -v ON_ERROR_STOP=1 -U postgres -d nutrismart
```

Không chạy `python scripts/run_migrations.py` trên DB đang có dữ liệu: script mặc định reset schema public. Không dùng `docker compose down -v` nếu cần giữ dữ liệu.

## Nguồn tham khảo mới (chưa kiểm tra truy cập trực tiếp)
- WHO – Healthy diet: https://www.who.int/news-room/fact-sheets/detail/healthy-diet
- WHO – Diabetes: https://www.who.int/news-room/fact-sheets/detail/diabetes
- WHO – Hypertension: https://www.who.int/news-room/fact-sheets/detail/hypertension
- WHO – Physical activity: https://www.who.int/news-room/fact-sheets/detail/physical-activity
- NIDDK – Eating & nutrition for CKD: https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/eating-nutrition
- FDA – Food allergies: https://www.fda.gov/food/nutrition-food-labeling-and-critical-foods/food-allergies

Để đưa nội dung vào RAG: chạy `python scripts/seed_knowledge_demo.py` từ backend với DB demo đã seed và cấu hình Ollama; kiểm tra bài PENDING trong màn Chuyên gia, duyệt nội dung phù hợp và đợi index. Script demo cũng nạp dữ liệu mẫu cũ; không chạy trên production nếu chưa xem xét. URL không đồng nghĩa với nội dung đã được index hay huấn luyện mô hình.

## Kiểm tra
- Python compileall và hai test schema mới chạy trực tiếp thành công.
- Chưa chạy được pytest tích hợp (thiếu psycopg2/DB) và build frontend (thiếu gói npm trong cache).
- Phạm vi UI: web; ứng dụng React Native giữ nguyên. Không làm hai mục DOCS hoặc các mục không in đậm.
