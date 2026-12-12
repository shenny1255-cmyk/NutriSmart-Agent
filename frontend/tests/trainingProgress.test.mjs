import test from 'node:test';
import assert from 'node:assert/strict';
import { withTraining } from '../src/lib/trainingProgress.js';
import { isPlanDayComplete } from '../src/lib/planCompletion.js';

const day = { meals: [{ kcal: 400 }, { kcal: 600 }, { kcal: 500 }], exercise: { name: 'Đi bộ', optional: true } };
const keys = ['meal:0', 'meal:1', 'meal:2', 'exercise'];

test('tập nâng cao chưa đủ hiệp không thể hoàn thành bằng ô thường hay bù calo', () => {
  const plan = { training_days: { '2026-12-11': { complete: false, session: { focus: 'Toàn thân', minutes: 30, kcal: 150 } } } };
  const result = withTraining(plan, day, '2026-12-11');
  assert.equal(result.exercise.optional, false);
  assert.equal(isPlanDayComplete(result, keys, { snackKcal: 5000, targetKcal: 2000 }), false);
  assert.equal(isPlanDayComplete(withTraining({}, day, '2026-12-10'), keys), true);
});

test('ngày nghỉ nâng cao chỉ cần đạt phần ăn uống', () => {
  const plan = { training_days: { '2026-12-11': { complete: true, session: null } } };
  assert.equal(isPlanDayComplete(withTraining(plan, day, '2026-12-11'), keys.slice(0, 3)), true);
});
