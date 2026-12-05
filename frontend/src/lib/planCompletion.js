// Bữa phụ được ghi nhật ký nhưng không thay thế tiêu chí hoàn thành bắt buộc.
export function requiredPlanKeys(day) {
  return [
    ...(day?.meals || []).flatMap((meal,index) => meal.optional || /phụ|snack/i.test(meal.type || '') ? [] : [`meal:${index}`]),
    ...(day?.exercise ? ['exercise'] : []),
  ];
}

export function isPlanDayComplete(day, checked = []) {
  const required = requiredPlanKeys(day);
  return required.length > 0 && required.every(key => checked.includes(key));
}
