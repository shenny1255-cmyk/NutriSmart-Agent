-- Gỡ bỏ ràng buộc cứng kỳ 14 ngày trên plan_checkins để hỗ trợ chương trình nhiều tháng / chu kỳ tùy chỉnh (ví dụ 15 ngày).
ALTER TABLE plan_checkins DROP CONSTRAINT IF EXISTS plan_checkins_check;
ALTER TABLE plan_checkins DROP CONSTRAINT IF EXISTS plan_checkins_check1;
ALTER TABLE plan_checkins DROP CONSTRAINT IF EXISTS plan_checkins_period_dates_check;
ALTER TABLE plan_checkins ADD CONSTRAINT plan_checkins_period_dates_check
    CHECK (period_end >= start_date AND due_date >= period_end);
