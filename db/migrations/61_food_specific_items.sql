-- Món yêu thích / không ăn cụ thể chọn từ Bảng thành phần thực phẩm VN 2007: [{code, name, book_page}].
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_favorite_items JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_dislike_items JSONB NOT NULL DEFAULT '[]'::jsonb;
