-- Chỉ số chưa biết giữ NULL, không gán 0 cho món cũ.
ALTER TABLE foods ADD COLUMN IF NOT EXISTS fiber_g NUMERIC(6,2);
