-- Bổ sung bài tập khớp với các sở thích vận động người dùng có thể chọn.
-- MET xấp xỉ theo Compendium of Physical Activities (Ainsworth và cộng sự, 2011).
INSERT INTO exercises(name, met_value, category)
SELECT v.name, v.met_value, v.category
FROM (VALUES
  ('Pickleball',          4.1, 'Sport'),
  ('Quần vợt',            7.3, 'Sport'),
  ('Bóng bàn',            4.0, 'Sport'),
  ('Bóng rổ',             6.5, 'Sport'),
  ('Bóng chuyền',         4.0, 'Sport'),
  ('Aerobic',             6.5, 'Cardio'),
  ('Võ thuật',            5.3, 'Sport'),
  ('Leo núi',             6.0, 'Cardio'),
  ('Pilates',             3.0, 'Flexibility'),
  ('Giãn cơ',             2.3, 'Flexibility'),
  ('Thái cực quyền',      3.0, 'Balance'),
  ('Bài tập thăng bằng',  2.5, 'Balance'),
  ('Tập tại nhà',         3.8, 'Strength')
) AS v(name, met_value, category)
WHERE NOT EXISTS (SELECT 1 FROM exercises e WHERE e.name = v.name);
