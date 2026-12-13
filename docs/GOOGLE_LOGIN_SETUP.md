# Kết nối Google Login

Google Login vẫn được giữ nguyên. Lỗi đã quan sát trên máy test là `origin_mismatch`: Client ID hiện tại chưa cho phép origin đang mở. Không cần sửa mã nguồn để khắc phục lỗi này.

## Cấu hình Google Cloud

1. Mở [Google Auth Platform → Clients](https://console.cloud.google.com/auth/clients), chọn đúng project và **Web application** có Client ID đang dùng trong backend.
2. Trong **Authorized JavaScript origins**, thêm từng dòng:

   ```text
   http://localhost
   http://localhost:5173
   http://127.0.0.1:5173
   ```

   Nếu dùng hosting, thêm origin HTTPS của web đó. Không thêm `/login`, `/register` hoặc đường dẫn vào origin. Lưu thay đổi.
3. Hoàn tất Branding/Audience theo cấu hình project. Luồng hiện tại dùng JavaScript popup callback, không cần Client Secret hoặc redirect URI.

Tham khảo [hướng dẫn Google Identity Services](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid).

## Cấu hình đúng checkout đang chạy

`backend/.env`:

```dotenv
GOOGLE_WEB_CLIENT_ID=YOUR_CLIENT_ID.apps.googleusercontent.com
```

`frontend/.env.local` (tùy chọn):

```dotenv
VITE_GOOGLE_CLIENT_ID=YOUR_CLIENT_ID.apps.googleusercontent.com
```

Backend bắt buộc có Client ID. Frontend lấy ID từ API challenge; nếu khai báo thêm biến frontend thì hai giá trị phải giống nhau. Không dùng API key Gemini thay cho OAuth Client ID. Không commit các file `.env`.

Khởi động lại backend và Vite sau khi đổi biến. Với nhiều checkout, chỉnh file trong đúng thư mục chạy server; cấu hình ở checkout khác không tự được nạp.

## Kiểm tra

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/auth/google/challenge |
  Select-Object client_id
```

API phải trả Client ID thay vì `GOOGLE_NOT_CONFIGURED`. Mở `http://localhost:5173/login`, chọn Google và kiểm tra:

- Người mới: chuyển sang đăng ký, bổ sung chỉ số cơ thể và đồng ý chính sách; hoàn tất thì về `/login` kèm thông báo thành công.
- Người đã liên kết Google: đăng nhập vào ứng dụng.
- Email đã có tài khoản mật khẩu: nhập mật khẩu hiện tại để xác nhận liên kết; không tự liên kết chỉ dựa vào email.

`GOOGLE_CLIENT_ID_MISMATCH` là hai biến Client ID không khớp. `origin_mismatch` là origin chưa được cho phép trong đúng OAuth Client; nếu đã lưu mà vẫn lỗi, kiểm tra host/cổng và tải lại trang sau khi cấu hình có hiệu lực.

Kiểm thử tự động Google/Auth trước đó: 12 test pass trên PostgreSQL. Kiểm thử này giả lập ranh giới xác minh danh tính; chỉ xác nhận đăng nhập Google thật sau khi hoàn tất luồng bằng tài khoản của bạn.
