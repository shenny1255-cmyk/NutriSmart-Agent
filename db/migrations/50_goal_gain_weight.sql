-- Thêm mục tiêu "Tăng cân" (GAIN_WEIGHT): thặng dư ~+400 kcal/ngày so với TDEE.
-- GAIN_MUSCLE (Tăng cơ, +300 kcal) giữ nguyên để không ảnh hưởng dữ liệu cũ.
-- Chạy ngoài transaction với PostgreSQL < 12; IF NOT EXISTS giúp chạy lại an toàn.
ALTER TYPE goal_enum ADD VALUE IF NOT EXISTS 'GAIN_WEIGHT';
