import test from 'node:test';
import assert from 'node:assert/strict';
import {requiredPlanKeys, isPlanDayComplete} from '../src/lib/planCompletion.js';

const day = {meals:[{type:'Sáng'},{type:'Trưa'},{type:'Tối'},{type:'Phụ',optional:true}],exercise:{name:'Đi bộ'}};
test('ba bữa chính và vận động đủ hoàn thành, không bắt buộc bữa phụ', () => {
  assert.deepEqual(requiredPlanKeys(day),['meal:0','meal:1','meal:2','exercise']);
  assert.equal(isPlanDayComplete(day,['meal:0','meal:1','meal:2','exercise']),true);
});
test('tick bữa phụ không thay thế mục bắt buộc và không phá ngày đã hoàn thành', () => {
  assert.equal(isPlanDayComplete(day,['meal:0','meal:1','meal:3','exercise']),false);
  assert.equal(isPlanDayComplete(day,['meal:0','meal:1','meal:2','meal:3','exercise']),true);
});
test('lộ trình cũ ba bữa vẫn dùng cùng quy tắc', () => {
  assert.equal(isPlanDayComplete({...day,meals:day.meals.slice(0,3)},['meal:0','meal:1','meal:2','exercise']),true);
  assert.equal(isPlanDayComplete(null,[]),false);
});
test('bỏ một bữa chính vẫn đạt ngày khi bữa phụ bù đủ 90% kcal mục tiêu', () => {
  const full = {...day,meals:[{type:'Sáng',kcal:600},{type:'Trưa',kcal:700},{type:'Tối',kcal:700}]};
  const checked = ['meal:0','meal:1','exercise'];
  assert.equal(isPlanDayComplete(full,checked,{snackKcal:500,targetKcal:2000}),true);
  assert.equal(isPlanDayComplete(full,checked,{snackKcal:400,targetKcal:2000}),false);
  assert.equal(isPlanDayComplete(full,['meal:0','meal:1'],{snackKcal:900,targetKcal:2000}),false);
});
