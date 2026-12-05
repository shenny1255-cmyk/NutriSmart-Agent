import test from 'node:test';
import assert from 'node:assert/strict';
import { nutritionChart } from '../src/lib/nutritionChart.js';

test('vòng so sánh gram: protein 97,4 g phải lớn hơn chất béo 79,9 g', () => {
  const result = nutritionChart([{protein_g:97.4,carb_g:194.2,fat_g:79.9,fiber_g:0}]);
  assert.deepEqual(result.segments.map(s=>s.field),['protein_g','carb_g','fat_g']);
  assert.ok(result.segments[0].share > result.segments[2].share);
  assert.ok(Math.abs(result.segments[0].share - 97.4/371.5*100) < .00001);
  assert.ok(Math.abs(result.segments.reduce((sum,s)=>sum+s.share,0)-100) < .00001);
  assert.equal(result.rows[1].width,100);
});

test('chỉ thêm chất có số gram dương, giữ màu theo chất sau khi lọc', () => {
  const result=nutritionChart([{protein_g:null,carb_g:60,fat_g:30,fiber_g:10}]);
  assert.deepEqual(result.segments.map(s=>[s.field,s.index,s.share]),[['carb_g',1,60],['fat_g',2,30],['fiber_g',3,10]]);
  assert.deepEqual(nutritionChart([{protein_g:0,carb_g:null,fat_g:12}]).segments.map(s=>[s.field,s.share]),[['fat_g',100]]);
});

test('không vẽ lát giả khi ngày trống, chưa tải hoặc chưa có số liệu hợp lệ', () => {
  for (const meals of [null,[],[{protein_g:0,carb_g:0,fat_g:0,fiber_g:0}],[{protein_g:-2,carb_g:'invalid',fat_g:Infinity}]]) {
    assert.deepEqual(nutritionChart(meals).segments,[]);
  }
  assert.equal(nutritionChart(null).rows[0].total,null);
  assert.equal(nutritionChart([]).rows[0].total,0);
});

test('cộng nhật ký và giữ cảnh báo chưa đủ thành phần, không suy ra chất còn thiếu', () => {
  const result=nutritionChart([{protein_g:10,nutrition_partial:['protein_g']},{protein_g:5,carb_g:20}]);
  assert.equal(result.rows[0].total,15);
  assert.equal(result.rows[0].incomplete,true);
  assert.equal(result.rows[3].total,null);
  assert.deepEqual(result.segments.map(s=>s.field),['protein_g','carb_g']);
});
