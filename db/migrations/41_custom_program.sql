-- Existing programs keep NULL (legacy 14-day periods). New programs store explicit lengths.
ALTER TABLE plan_checkin_series ADD COLUMN IF NOT EXISTS period_days JSONB;
ALTER TABLE plan_daily_progress DROP CONSTRAINT IF EXISTS plan_daily_progress_template_day_index_check;
ALTER TABLE plan_daily_progress ADD CONSTRAINT plan_daily_progress_template_day_index_check CHECK (template_day_index BETWEEN 0 AND 359);
