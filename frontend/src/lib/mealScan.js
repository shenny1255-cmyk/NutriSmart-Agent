// Tổng khẩu phần đang chỉnh; backend luôn tính lại trước khi ghi Nhật ký.
export function portionTotals(items) {
  const sum = (key) => items.reduce((total, item) => total + (item.per_100g[key] * item.grams) / 100, 0);
  return {
    kcal: Math.round(Math.round(sum('energy_kcal') * 10) / 10),
    protein: Math.round(sum('protein_g') * 10) / 10,
    carb: Math.round(sum('carb_g') * 10) / 10,
    fat: Math.round(sum('fat_g') * 10) / 10,
    fiber: items.length && items.every(item => item.per_100g.fiber_g != null) ? Math.round(sum('fiber_g') * 10) / 10 : null,
  };
}

export function mealScanPayload({ result, items, portion, mealType, logDate }) {
  const hasComponents = (result.components?.length ?? 0) > 0;
  if (hasComponents && !items.length) throw new Error('Cần giữ ít nhất một thành phần đã ăn để lưu Nhật ký.');
  if (hasComponents && items.length > 15) throw new Error('Một món chỉ được có tối đa 15 thành phần.');
  const sums = hasComponents ? portionTotals(items) : null;
  return {
    food_name: result.food_name,
    calories_kcal: sums?.kcal ?? result.calories_kcal ?? result.estimated_kcal ?? 0,
    protein_g: sums?.protein ?? result.protein_g ?? 0,
    carb_g: sums?.carb ?? result.carb_g ?? result.carbs_g ?? 0,
    fat_g: sums?.fat ?? result.fat_g ?? 0,
    fiber_g: hasComponents ? sums.fiber : result.fiber_g ?? null,
    quantity: hasComponents ? 1 : portion,
    meal_type: mealType,
    log_date: logDate,
    ...(hasComponents ? {
      ...(result.scan_id ? { scan_id: result.scan_id } : {}),
      components: items.map(({ name, grams, fct_code }) => ({ name, grams, fct_code })),
    } : {}),
  };
}
