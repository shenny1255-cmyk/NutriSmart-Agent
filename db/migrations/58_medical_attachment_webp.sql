-- Cho phép hồ sơ y tế dạng ảnh WEBP (chạy lại được nhiều lần).
ALTER TABLE medical_attachments DROP CONSTRAINT IF EXISTS medical_attachments_mime_type_check;
ALTER TABLE medical_attachments ADD CONSTRAINT medical_attachments_mime_type_check
    CHECK (mime_type IN ('application/pdf', 'image/png', 'image/jpeg', 'image/webp'));
