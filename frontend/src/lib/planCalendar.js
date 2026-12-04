const dateIndex = (date) => typeof date === 'string'
  ? Date.parse(`${date}T00:00:00Z`) / 86400000
  : NaN;

export function planDayIndex(plan, date) {
  const days = plan?.content?.days;
  if (!Array.isArray(days) || !days.length) return -1;
  const custom = plan.content.schedule_version === 1;
  const start = custom ? plan.start_date : (plan.program?.started_at || plan.start_date);
  const offset = dateIndex(date) - dateIndex(start);
  if (!Number.isInteger(offset) || offset < 0 || (custom && offset >= days.length)) return -1;
  return custom ? offset : offset % days.length;
}

export function nutrientTotal(meals, field) {
  if (!Array.isArray(meals)) return { total: null, incomplete: false };
  const known = meals.map((meal) => meal[field]).filter((value) =>
    value != null && value !== '' && Number.isFinite(Number(value)) && Number(value) >= 0,
  );
  return {
    total: known.length || !meals.length ? known.reduce((sum, value) => sum + Number(value), 0) : null,
    incomplete: known.length !== meals.length || meals.some((meal) => meal.nutrition_partial?.includes(field)),
  };
}
