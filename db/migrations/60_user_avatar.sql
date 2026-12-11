-- Ảnh đại diện lưu thẳng trong DB (data URL nhỏ) để không mất khi máy chủ không có ổ đĩa bền.
ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar TEXT;
