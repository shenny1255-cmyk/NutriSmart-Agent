import test from 'node:test';
import assert from 'node:assert/strict';
import { nutrientTotal, planDayIndex } from '../src/lib/planCalendar.js';

test('lấy đúng ngày 75 và ngày 90 của lộ trình 90 ngày', () => {
  const plan = { start_date: '2026-01-01', content: { schedule_version: 1, days: Array(90).fill({}) } };
  assert.equal(planDayIndex(plan, '2026-01-01'), 0);
  assert.equal(planDayIndex(plan, '2026-03-16'), 74);
  assert.equal(planDayIndex(plan, '2026-03-31'), 89);
  assert.equal(planDayIndex(plan, '2026-04-01'), -1);
});

test('giữ quy tắc lặp tuần cho lộ trình cũ, ngày ngoài phiên bản mới không lặp', () => {
  const content = { days: Array(7).fill({}) };
  const plan = { start_date: '2026-01-15', program: { started_at: '2026-01-01' }, content };
  assert.equal(planDayIndex(plan, '2026-01-09'), 1);
  assert.equal(planDayIndex({ ...plan, content: { ...content, schedule_version: 1 } }, '2026-01-09'), -1);
});

test('thiếu chất xơ không được tính thành 0 và tổng thiếu dữ liệu được đánh dấu', () => {
  assert.deepEqual(nutrientTotal([{ fiber_g: null }], 'fiber_g'), { total: null, incomplete: true });
  assert.deepEqual(nutrientTotal([{ protein_g: '12.5' }, { protein_g: undefined }], 'protein_g'), { total: 12.5, incomplete: true });
  assert.deepEqual(nutrientTotal([], 'fiber_g'), { total: 0, incomplete: false });
  assert.deepEqual(nutrientTotal(null, 'fiber_g'), { total: null, incomplete: false });
});
