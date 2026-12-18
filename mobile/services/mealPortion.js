// Tính theo các thành phần còn lại sau khi người dùng sửa/xóa, không nhân khẩu phần lần hai.
export function scanNutrition(result, items, portion) {
  if (!result.components?.length) return {
    kcal: Number(result.calories_kcal) * portion,
    protein: Number(result.protein_g) * portion,
    carbs: Number(result.carb_g) * portion,
    fat: Number(result.fat_g) * portion,
    fiber: result.fiber_g == null ? null : Number(result.fiber_g) * portion,
  };
  const sum = key => items.reduce((total, item) => total + item.per_100g[key] * item.grams / 100, 0);
  return {
    kcal: sum('energy_kcal'), protein: sum('protein_g'), carbs: sum('carb_g'), fat: sum('fat_g'),
    fiber: items.length && items.every(item => item.per_100g.fiber_g != null) ? sum('fiber_g') : null,
  };
}

export function scanPayload(result, items, portion, mealType, logDate) {
  const hasComponents = Boolean(result.components?.length);
  if (hasComponents && !items.length) throw new Error('Cần giữ ít nhất một thành phần đã ăn để lưu Nhật ký.');
  const totals = scanNutrition(result, items, 1);
  return {
    food_name: result.food_name, calories_kcal: totals.kcal,
    protein_g: totals.protein, carb_g: totals.carbs, fat_g: totals.fat, fiber_g: totals.fiber,
    meal_type: mealType, log_date: logDate, quantity: hasComponents ? 1 : portion,
    ...(hasComponents ? {
      ...(result.scan_id ? { scan_id: result.scan_id } : {}),
      components: items.map(({ name, grams, fct_code }) => ({ name, grams, fct_code })),
    } : {}),
  };
}

export function todayVN() {
  return new Date(Date.now() + 7 * 60 * 60 * 1000).toISOString().slice(0, 10);
}
