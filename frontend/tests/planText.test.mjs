import test from 'node:test';
import assert from 'node:assert/strict';
import { addMachineNames, localizeFoodName, onUnknownFoodName, localizePlanContext, localizePlanSource, localizePlanText, localizePlanWarning } from '../src/lib/planText.js';

test('danh mục và định lượng giữ nguyên dữ liệu qua ba ngôn ngữ', () => {
  const meal = 'Bún mọc thịt heo [150g bún tươi, 70g giò sống thịt heo, 250ml nước dùng]';
  assert.equal(localizePlanText(meal, 'vi'), meal);
  assert.match(localizePlanText(meal, 'en'), /^Pork meatball noodle soup \[150g Fresh rice noodles, 70g Raw pork paste, 250ml Broth\]$/);
  assert.equal(localizePlanText('Bánh cuốn', 'zh'), '越式蒸米卷');
  assert.equal(localizePlanText('Đi bộ nhanh', 'zh'), '快走');
  assert.equal(localizePlanText('Tên món tự nhập chưa có bản dịch', 'en'), 'Tên món tự nhập chưa có bản dịch');
});

test('cảnh báo giữ mức độ, dị nguyên, ngày và mã tài liệu', () => {
  const warning = 'Món có “xôi” - người đái tháo đường típ 2 nên hạn chế đường đơn và thực phẩm có chỉ số đường huyết cao (bệnh nền: Đái tháo đường típ 2).';
  assert.equal(localizePlanWarning(warning, 'vi'), warning);
  assert.match(localizePlanWarning(warning, 'en'), /Sticky rice.*high-glycemic-index.*Type 2 diabetes/);
  assert.match(localizePlanWarning(warning, 'zh'), /糯米饭.*高升糖指数.*2 型糖尿病/);
  assert.match(localizePlanWarning('Món có “tôm” - bạn khai báo dị ứng Tôm.', 'zh'), /虾/);
  assert.equal(localizePlanContext('Sáng · ngày 1, 10, 18', 'zh'), '早餐 · 第 1, 10, 18 天');
  assert.match(localizePlanSource('Bộ Y tế - QĐ 5481/QĐ-BYT (30/12/2020)', 'en'), /5481\/QĐ-BYT/);
});

test('tên món hệ thống được dịch trọn, tên lạ giữ nguyên không dịch nửa vời', () => {
  assert.equal(localizeFoodName('Trứng gà ốp la [2 quả trứng gà] + Cơm trắng [120g]', 'zh'), '煎鸡蛋 [2 个鸡蛋] + 白米饭 [120g]');
  assert.equal(localizeFoodName('Cơm trắng [150g] + Thịt bò xào cần tây [90g thịt bò, 120g cần tây]', 'en'),
    'White rice [150g] + Stir-fried beef with celery [90g Beef, 120g Celery]');
  assert.equal(localizeFoodName('Bóng bàn + Tập tạ', 'zh'), '乒乓球 + 力量训练');
  assert.equal(localizeFoodName('Bún thịt nướng nhà làm', 'zh'), 'Bún thịt nướng nhà làm');
  assert.equal(localizeFoodName('Thịt heo quay giòn + Cơm trắng', 'en'), 'Thịt heo quay giòn + White rice');
  assert.equal(localizeFoodName('Bóng bàn', 'vi'), 'Bóng bàn');
});

test('tên người dùng tự nhập dùng bản dịch máy kèm tên gốc, chỉ hỏi phần chưa biết', () => {
  const asked = [];
  onUnknownFoodName((name) => asked.push(name));
  const meal = 'Chè nhà làm [200g] + Cơm trắng [120g]';
  assert.equal(localizeFoodName(meal, 'zh'), 'Chè nhà làm [200g] + 白米饭 [120g]');
  assert.deepEqual(asked, ['Chè nhà làm']);
  addMachineNames('zh', { 'Chè nhà làm': '自制甜汤' });
  assert.equal(localizeFoodName(meal, 'zh'), '≈ 自制甜汤 (Chè nhà làm) [200g] + 白米饭 [120g]');
  assert.equal(localizeFoodName(meal, 'vi'), meal);
  assert.equal(localizeFoodName('120 kcal', 'zh'), '120 kcal');
  onUnknownFoodName(null);
});
