import test from 'node:test';
import assert from 'node:assert/strict';
import { nutritionChart } from '../src/lib/nutritionChart.js';

test('cộng theo món đã ghi và tính vòng theo năng lượng 4/4/9', () => {
  const result = nutritionChart([{ protein_g: 100, carb_g: 200, fat_g: 44.4, fiber_g: 16 }], 1599.6);
  assert.equal(result.rows[1].total, 200);
  assert.equal(result.rows[1].width, 100);
  assert.equal(result.rows[0].width, 50);
  assert.ok(Math.abs(result.shares.reduce((sum, value) => sum + value, 0) - 100) < 0.00001);
  assert.ok(result.shares[1] > result.shares[0]);
});

test('vòng tròn không tô đủ 100% chất đã biết khi tổng kcal còn thiếu dữ liệu', () => {
  const result = nutritionChart([{protein_g:97.4,carb_g:194.2,fat_g:79.9,fiber_g:0,nutrition_partial:['protein_g','carb_g','fat_g','fiber_g']}],2649);
  assert.ok(Math.abs(result.knownCalories - 1885.5) < .001);
  assert.ok(Math.abs(result.unattributedCalories - 763.5) < .001);
  assert.ok(Math.abs(result.shares[0] - 389.6/2649*100) < .001);
  assert.ok(Math.abs(result.shares[3] - 763.5/2649*100) < .001);
  assert.ok(Math.abs(result.shares.reduce((a,b)=>a+b,0)-100) < .001);
});

test('không tạo tỷ lệ giả khi chưa tải kcal hoặc các nguồn số liệu mâu thuẫn', () => {
  assert.deepEqual(nutritionChart(null,null).shares,[0,0,0,0]);
  assert.equal(nutritionChart([{protein_g:100}],200).inconsistent,true);
  assert.deepEqual(nutritionChart([{protein_g:100}],200).shares,[0,0,0,0]);
  assert.equal(nutritionChart([],0).unattributedCalories,0);
  assert.deepEqual(nutritionChart([{protein_g:null}],500).shares,[0,0,0,100]);
});

test('phân biệt chưa tải dữ liệu, ngày trống và thành phần chưa xác định', () => {
  assert.equal(nutritionChart(null).rows[0].total, null);
  assert.equal(nutritionChart([]).rows[0].total, 0);
  const result = nutritionChart([{ protein_g: 10, nutrition_partial: ['protein_g'] }, { protein_g: null }]);
  assert.equal(result.rows[0].total, 10);
  assert.equal(result.rows[0].incomplete, true);
  assert.equal(result.rows[3].total, null);
});
