-- Giữ lịch đã áp dụng và tiến độ khi tắt chế độ nâng cao.
ALTER TABLE training_programs ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE training_programs ADD COLUMN IF NOT EXISTS schedule_history JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE plan_checkins ADD COLUMN IF NOT EXISTS training_summary JSONB;

-- Buổi cũ đã ghi Nhật ký vẫn được nhận diện; không sửa các buổi đã có cờ mới.
UPDATE training_programs p SET progress = COALESCE((
    SELECT jsonb_object_agg(entry.key, CASE
        WHEN entry.value ? '_finalized' THEN entry.value
        ELSE entry.value || jsonb_build_object('_finalized', EXISTS (
            SELECT 1 FROM activity_logs a
            WHERE a.user_id = p.user_id AND a.source_type = 'GYM'
              AND to_char(a.started_at AT TIME ZONE 'Asia/Bangkok', 'YYYY-MM-DD') = entry.key
        )) END)
    FROM jsonb_each(p.progress) entry
), '{}'::jsonb);
