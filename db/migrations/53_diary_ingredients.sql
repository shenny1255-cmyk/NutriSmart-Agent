-- Snapshot nguyên liệu thực tế; không sửa món trong danh mục chung.
ALTER TABLE meal_logs ADD COLUMN IF NOT EXISTS components JSONB;
ALTER TABLE meal_logs ADD COLUMN IF NOT EXISTS nutrition_snapshot JSONB;
