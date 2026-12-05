import test from 'node:test';
import assert from 'node:assert/strict';
import { calculateBmr, calculateEnergyEstimate } from '../src/lib/activityLevels.js';
import { calculateTdee } from '../src/lib/validation.js';

test('giữ phần lẻ của BMR/TDEE và chỉ lấy phần nguyên ở mục tiêu cuối như backend', () => {
  const profile = {gender:'MALE', age:22, height_cm:190, weight_kg:70, activity_level:3, goal:'MAINTAIN'};
  const result = calculateEnergyEstimate(profile);
  assert.equal(calculateBmr(profile), 1782.5);
  assert.equal(result.tdee, 2762.875);
  assert.equal(result.target, 2762);
  assert.equal(calculateTdee(profile), 2762);
});

test('Khác dùng cùng quy ước tạm -161 với backend, không tự tạo hệ số -78', () => {
  const result = calculateEnergyEstimate({gender:'OTHER', age:26, height_cm:170, weight_kg:70, activity_level:3});
  assert.equal(result.coefficient, -161);
  assert.equal(result.provisionalSex, true);
  assert.equal(result.target, 2280);
});

test('sàn áp dụng sau điều chỉnh, cho thấy thâm hụt thực tế khác -500', () => {
  const result = calculateEnergyEstimate({gender:'FEMALE', age:32, height_cm:160, weight_kg:60, activity_level:1, goal:'LOSE_WEIGHT'});
  assert.equal(result.unclampedTarget, 1034.8);
  assert.equal(result.target, 1200);
  assert.equal(result.floorApplied, true);
  assert.ok(Math.abs(result.actualAdjustment + 334.8) < .00001);
});

test('không suy ra cân nặng/tuổi bằng 0 hoặc dữ liệu thiếu', () => {
  for (const bad of [null, '', NaN, Infinity, -1, 0]) {
    assert.equal(calculateEnergyEstimate({gender:'MALE', age:26, height_cm:170, weight_kg:bad}), null);
  }
});

test('mục tiêu y tế là tham chiếu, không được đánh dấu như chỉ định đã duyệt', () => {
  const result = calculateEnergyEstimate({gender:'MALE', age:22, height_cm:190, weight_kg:70, activity_level:3, goal:'MEDICAL'});
  assert.equal(result.medicalReference, true);
  assert.equal(result.target, 2762);
});
