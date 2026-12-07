-- Cân nặng mong muốn và số tuần dự kiến lưu ngay trong hồ sơ (dùng cho mục tiêu giảm/tăng cân).
ALTER TABLE user_profile
    ADD COLUMN IF NOT EXISTS target_weight_kg NUMERIC(5,1),
    ADD COLUMN IF NOT EXISTS goal_weeks       SMALLINT;
