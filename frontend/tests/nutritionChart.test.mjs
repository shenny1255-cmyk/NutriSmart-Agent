import test from 'node:test';
import assert from 'node:assert/strict';
import { nutritionChart } from '../src/lib/nutritionChart.js';

test('cộng theo món đã ghi và tính vòng theo năng lượng 4/4/9', () => {
  const result = nutritionChart([{ protein_g: 100, carb_g: 200, fat_g: 44.4, fiber_g: 16 }]);
  assert.equal(result.rows[1].total, 200);
  assert.equal(result.rows[1].width, 100);
  assert.equal(result.rows[0].width, 50);
  assert.ok(Math.abs(result.shares.reduce((sum, value) => sum + value, 0) - 100) < 0.00001);
  assert.ok(result.shares[1] > result.shares[0]);
});

test('phân biệt chưa tải dữ liệu, ngày trống và thành phần chưa xác định', () => {
  assert.equal(nutritionChart(null).rows[0].total, null);
  assert.equal(nutritionChart([]).rows[0].total, 0);
  const result = nutritionChart([{ protein_g: 10, nutrition_partial: ['protein_g'] }, { protein_g: null }]);
  assert.equal(result.rows[0].total, 10);
  assert.equal(result.rows[0].incomplete, true);
  assert.equal(result.rows[3].total, null);
});
