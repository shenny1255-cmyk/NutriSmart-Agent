import test from 'node:test';
import assert from 'node:assert/strict';
import { requiredPlanKeys, isPlanDayComplete } from '../src/lib/planCompletion.js';
import { exerciseLines } from '../src/lib/programExport.js';

const meals = [{ type: 'Sáng' }, { type: 'Trưa' }, { type: 'Tối' }];
const mains = ['meal:0', 'meal:1', 'meal:2'];

test('ngày nghỉ và ngày tập nhẹ không bắt buộc tick vận động', () => {
  for (const type of ['REST', 'LIGHT']) {
    const day = { meals, exercise: { type, optional: true } };
    assert.deepEqual(requiredPlanKeys(day), mains);
    assert.equal(isPlanDayComplete(day, mains), true);
  }
});

test('buổi tập chính vẫn bắt buộc', () => {
  const day = { meals, exercise: { type: 'TRAIN', optional: false } };
  assert.equal(isPlanDayComplete(day, mains), false);
  assert.equal(isPlanDayComplete(day, [...mains, 'exercise']), true);
});

test('liệt kê từng hoạt động khi xuất lộ trình', () => {
  assert.deepEqual(exerciseLines({ type: 'REST' }), ['Ngày nghỉ']);
  assert.deepEqual(exerciseLines({ type: 'TRAIN', activities: [
    { name: 'Đạp xe', duration_min: 35, calories_kcal: 322 }, { name: 'Tập tạ', duration_min: 15, calories_kcal: 92 },
  ] }), ['Đạp xe (35 phút, 322 kcal)', 'Tập tạ (15 phút, 92 kcal)']);
});
