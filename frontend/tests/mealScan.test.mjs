import test from 'node:test';
import assert from 'node:assert/strict';
import { mealScanPayload, portionTotals } from '../src/lib/mealScan.js';
import { scanPayload, scanNutrition } from '../../mobile/services/mealPortion.js';

const rice = { name: 'Cơm trắng', grams: 100, fct_code: '1004', per_100g: {
  energy_kcal: 122.46, protein_g: 2.3, carb_g: 27, fat_g: 0.3, fiber_g: 0.4,
} };
const meat = { name: 'Thịt bò', grams: 100, fct_code: '2001', per_100g: {
  energy_kcal: 118, protein_g: 21, carb_g: 0, fat_g: 3.8, fiber_g: null,
} };
const result = { food_name: 'Cơm bò', scan_id: 'scan-1', calories_kcal: 999,
  protein_g: 30, carb_g: 50, fat_g: 20, components: [rice, meat] };

for (const mealType of ['BREAKFAST', 'LUNCH', 'DINNER', 'SNACK']) {
  test(`xóa thịt, giảm cơm và lưu đúng ${mealType} trên web và mobile`, () => {
    const items = [{ ...rice, grams: 50 }];
    const web = mealScanPayload({ result, items, portion: 2, mealType, logDate: '2026-12-18' });
    const mobile = scanPayload(result, items, 2, mealType, '2026-12-18');
    for (const body of [web, mobile]) {
      assert.equal(body.quantity, 1);
      assert.equal(body.meal_type, mealType);
      assert.equal(body.log_date, '2026-12-18');
      assert.equal(body.scan_id, 'scan-1');
      assert.deepEqual(body.components, [{ name: 'Cơm trắng', grams: 50, fct_code: '1004' }]);
      assert.ok(Math.abs(body.calories_kcal - 61) < 0.5);
      assert.equal(body.fiber_g, 0.2);
    }
    assert.equal(portionTotals(items).kcal, 61);
    assert.equal(scanNutrition(result, items, 2).kcal, 61.23);
  });
}

test('không gửi món rỗng hoặc mất thành phần khi thiếu scan_id', () => {
  const options = { result, items: [], portion: 1, mealType: 'LUNCH', logDate: '2026-12-18' };
  assert.throws(() => mealScanPayload(options), /ít nhất một/);
  assert.throws(() => scanPayload(result, [], 1, 'LUNCH', '2026-12-18'), /ít nhất một/);
  const withoutId = { ...result, scan_id: null };
  assert.equal(mealScanPayload({ ...options, result: withoutId, items: [rice] }).components.length, 1);
  assert.equal(scanPayload(withoutId, [rice], 1, 'LUNCH', '2026-12-18').components.length, 1);
});

test('kết quả cũ chỉ nhân khẩu phần một lần ở server, không gửi scan_id thiếu thành phần', () => {
  const legacy = { ...result, components: [] };
  for (const body of [
    mealScanPayload({ result: legacy, items: [], portion: 2, mealType: 'DINNER', logDate: '2026-12-18' }),
    scanPayload(legacy, [], 2, 'DINNER', '2026-12-18'),
  ]) {
    assert.equal(body.quantity, 2);
    assert.equal(body.calories_kcal, 999);
    assert.equal(body.scan_id, undefined);
    assert.equal(body.components, undefined);
  }
  assert.equal(portionTotals([rice, meat]).fiber, null);
});
