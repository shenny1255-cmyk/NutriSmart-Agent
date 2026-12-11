// Bữa phụ được ghi nhật ký nhưng không thay thế tiêu chí hoàn thành bắt buộc.
export function requiredPlanKeys(day) {
  return [
    ...(day?.meals || []).flatMap((meal,index) => meal.optional || /phụ|snack/i.test(meal.type || '') ? [] : [`meal:${index}`]),
    ...(day?.exercise && !day.exercise.optional ? ['exercise'] : []),
  ];
}

// Bỏ bữa chính vẫn đạt ngày nếu tổng đã ăn (gồm bữa phụ) từ 90% mục tiêu kcal; khớp với backend.
export const ENOUGH_KCAL_RATIO = 0.9;

export function eatenKcal(day, checked = [], snackKcal = 0) {
  return (day?.meals || []).slice(0, 3).reduce((sum, meal, index) => (
    checked.includes(`meal:${index}`) ? sum + (Number(meal.kcal) || 0) : sum
  ), snackKcal);
}

export function isPlanDayComplete(day, checked = [], { snackKcal = 0, targetKcal = 0 } = {}) {
  if (day?.training && !day.training.complete) return false;
  const required = requiredPlanKeys(day);
  if (!required.length) return false;
  if (required.every(key => checked.includes(key))) return true;
  if (required.includes('exercise') && !checked.includes('exercise')) return false;
  return targetKcal > 0 && eatenKcal(day, checked, snackKcal) >= targetKcal * ENOUGH_KCAL_RATIO;
}
