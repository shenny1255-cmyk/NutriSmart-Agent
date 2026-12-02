# NutriSmart Mint Edition v4 — bàn giao source

## Nguồn gốc
- Base: `NutriSmart-Agent-main (3)(1).zip` người dùng cung cấp.
- GitHub main: https://github.com/shenny1255-cmyk/NutriSmart-Agent/commit/ad48bed5ab0d4569ff4f78c37a15669857c7a2f9
- Kiểm tra SHA 18 file trong commit trên: tất cả khớp ZIP gốc. 8 file trọng yếu được đối chiếu ở lượt trước, có phần trùng nhóm 18 file. Không thể clone toàn bộ repo do DNS mạng ngoài không truy cập được; không tuyên bố đồng bộ 100% toàn repo. Không push GitHub.

## Thay đổi
- Nền Mint từ ảnh được cung cấp; light/dark/system trên web và mobile.
- Bộ chọn Việt/Anh/Trung giản thể, dịch một phần nhãn UI (chưa dịch đầy đủ mọi nội dung/API/bài viết). Cài đặt lưu tại thiết bị.
- Mobile Home: bỏ card bước chân, cảm biến, đồng bộ và chỉ số dùng để tính bước; bổ sung mục tiêu cần nạp và lối tắt Nhật ký. Nhật ký có tab Bước chân riêng, nhập số bước thủ công, bật/dừng cảm biến, đồng bộ API và hiển thị mục tiêu vận động. Người dùng chủ động bật cảm biến trong tab này; không theo dõi khi rời tab hoặc chạy nền hệ điều hành. Cache số bước tách theo tài khoản/ngày VN; không tự chuyển cache toàn cục cũ sang tài khoản mới để tránh lẫn dữ liệu. Dữ liệu đã đồng bộ trên server vẫn đọc được. Sửa thủ công yêu cầu xác nhận vì thay thế số bước đã lưu.
- Kho bài viết Mobile, giữ nguồn gốc bài viết.
- Lộ trình mới: 1–12 tháng, quy ước 30 ngày/tháng, chọn số đợt, mỗi đợt 7–30 ngày, tự chia gần đều. Các chương trình legacy giữ chu kỳ 14 ngày và cách tính cũ. Chương trình tùy chỉnh đã hoàn thành phải tạo mới thay vì gia hạn lịch cũ.
- Mục tiêu phân bổ món 30% theo sở thích / 70% theo mục tiêu; vận động 70% sở thích / 30% mục tiêu. Lấy ứng viên từ bộ sinh kế hoạch đã qua kiểm tra, ưu tiên không trùng món, giữ kiểm tra an toàn. Số lượng món có hạn nên không thể cam kết tuyệt đối không lặp trong lộ trình dài; ghi nhận số lần trùng và tỷ lệ thực tế. Đây không phải tỷ lệ dinh dưỡng hay bảo đảm y tế. Nếu không có sở thích thì ưu tiên mục tiêu. Chưa kiểm thử chạy AI end-to-end.
- Figma: https://www.figma.com/design/ZiUEbkFYPjfQULvEWpF4aI ; Web 68 frame, Mobile 76 frame concept, thêm 32 frame cũ. Mobile Home sáng/tối đã bỏ bước chân. Figma là bản concept, không cam kết khớp pixel với code; SVG/ảnh từ các bản trước trong thư mục design nếu có chỉ là tham khảo cũ.

## Chạy local (Windows PowerShell)
Mở Docker Desktop và terminal tại thư mục gốc `NutriSmart-Agent-main`. Giữ `.env` local cũ, không push secrets. Nếu chưa có `.env`, dùng `.env.example` và cấu hình local phù hợp.

```powershell
docker compose -f .\db\docker-compose.yml up -d
docker compose -f .\db\docker-compose.yml ps
```

Nếu dùng DB cũ, sao lưu trước (lệnh chạy tại thư mục gốc):

```powershell
docker exec nutrismart-db pg_dump -U postgres -d nutrismart -Fc -f /tmp/before-mint-v4.dump
docker cp nutrismart-db:/tmp/before-mint-v4.dump .\before-mint-v4.dump
Get-Content .\db\migrations\41_custom_program.sql -Raw | docker exec -i nutrismart-db psql -v ON_ERROR_STOP=1 -U postgres -d nutrismart
```
Không `docker compose down -v` và không chạy lại script reset toàn bộ DB. Backend có bước kiểm tra schema khi khởi động nhưng vẫn nên chạy migration có kiểm soát. Bản 41 giả định DB đã có các migration trước đó.

Backend (terminal mới):
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Web (terminal mới, từ gốc):
```powershell
cd frontend
npm ci
npm run dev
```
Mobile (terminal mới, từ gốc):
```powershell
cd mobile
npm ci
npx expo start -c
```
Trong `mobile/.env`, dùng `EXPO_PUBLIC_API_URL=http://<IP LAN của máy chạy backend>:8000/api/v1` cho điện thoại thật cùng mạng; không dùng localhost từ điện thoại. Kiểm tra firewall Windows và địa chỉ đúng. Android emulator thường dùng 10.0.2.2. Dùng phiên bản Node tương thích và Expo SDK 54 như trong package.json. Cấu hình Ollama theo `.env` backend hiện có.

## Kiểm thử và giới hạn
- 5 unittest nhóm logic chia kỳ, tỷ lệ, thiếu nguồn, Unicode: PASS.
- Kiểm tra kiến trúc mobile: PASS.
- Parse JS/JSX/TS và Python: PASS (kiểm tra cú pháp tĩnh, không phải build).
- Chưa build Vite/Expo, chưa test trên điện thoại thật, chưa kiểm thử FastAPI/PostgreSQL/Ollama thực tế vì thiếu dependencies/kết nối mạng và Docker Engine. Không xác nhận các chức năng chạy tích hợp hoàn chỉnh. Nên test bước chân thủ công/sensor, điều hướng, check-in cuối kỳ, tái sinh và theme/đa ngôn ngữ trước khi deploy.
