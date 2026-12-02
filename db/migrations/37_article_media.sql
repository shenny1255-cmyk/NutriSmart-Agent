-- Bài viết có tóm tắt, ảnh bìa và nguồn ảnh để trang đọc hiển thị như một bài báo hoàn chỉnh.
-- Ảnh lưu trong thư mục MEDIA_DIR của backend; cột chỉ giữ đường dẫn /api/v1/media/articles/<tên file>.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS summary TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS cover_image_url TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS image_credit VARCHAR(200);
