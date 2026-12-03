-- Pha 2: Sở thích món ăn (food_preferences) và nhóm thực phẩm không ăn (food_dislikes) bằng mã cố định.
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_preferences JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_dislikes JSONB NOT NULL DEFAULT '[]'::jsonb;
