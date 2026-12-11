import test from 'node:test';
import assert from 'node:assert/strict';
import { mixWeights, changeMix } from '../src/lib/trainingMix.js';
test('đổi hình thức không giữ tỷ lệ của hình thức đã bỏ', () => {
  assert.deepEqual(mixWeights(['weight']), {weight:100});
  assert.deepEqual(mixWeights(['weight','cardio'], {weight:70,calisthenics:30}), {weight:50,cardio:50});
  assert.deepEqual(mixWeights(['cardio','weight'], {weight:70,cardio:30}), {cardio:30,weight:70});
});
test('hai hình thức luôn bù nhau thành 100%', () => {
  assert.deepEqual(changeMix(['weight','cardio'],'weight',70),{weight:70,cardio:30});
  assert.deepEqual(changeMix(['weight','cardio'],'cardio',25),{cardio:25,weight:75});
});
