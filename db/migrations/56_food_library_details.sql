-- Kho món ăn: lưu thành phần của món và người đã thêm món.
ALTER TABLE foods ADD COLUMN IF NOT EXISTS components JSONB;
ALTER TABLE foods ADD COLUMN IF NOT EXISTS created_by UUID REFERENCES users(id) ON DELETE SET NULL;
