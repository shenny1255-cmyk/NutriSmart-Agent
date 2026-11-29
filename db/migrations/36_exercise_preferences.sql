-- Sở thích luyện tập của người dùng (chọn ở bước đăng ký, sửa ở Hồ sơ).
-- Lưu danh sách mã: WALKING, RUNNING, CYCLING, SWIMMING, YOGA, GYM, HOME_WORKOUT, TEAM_SPORTS.
-- Lộ trình AI ưu tiên đề xuất bài tập thuộc các môn này.
ALTER TABLE user_profile
    ADD COLUMN IF NOT EXISTS exercise_preferences JSONB NOT NULL DEFAULT '[]'::jsonb;
