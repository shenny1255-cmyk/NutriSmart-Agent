ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS food_preferences JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS custom_exercise_preferences JSONB NOT NULL DEFAULT '[]'::jsonb;
