// Shared presentation rules for dashboard and diary. Backend is the source of plan eligibility.
const clock = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});
export function vnClock(now = new Date()) {
  const p = Object.fromEntries(clock.formatToParts(now).map(({type, value}) => [type, value]));
  return { date: `${p.year}-${p.month}-${p.day}`, minute: Number(p.hour) * 60 + Number(p.minute) };
}
const dayNumber = s => typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s)
  ? Date.parse(`${s}T00:00:00Z`) / 86400000 : NaN;
const mealSlot = value => {
  const key = String(value || '').trim().normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  if (['sang', 'bua sang', 'breakfast'].includes(key)) return 0;
  if (['trua', 'bua trua', 'lunch'].includes(key)) return 1;
  if (['toi', 'bua toi', 'dinner'].includes(key)) return 2;
  return -1;
};
const labels = ['Bữa sáng', 'Bữa trưa', 'Bữa tối'];
const icons = ['🥣', '🍱', '🍽️'];
export function nextPlannedMeal(plan, {date, minute}) {
  if (plan?.status !== 'ACTIVE' || plan.blocked !== false ||
      plan.plan_access?.can_use_current_plan !== true || plan.plan_access?.can_generate !== true ||
      plan.program?.status !== 'ACTIVE' || plan.current_checkin?.status !== 'OPEN') return null;
  const checkin = plan.current_checkin;
  if (checkin.plan_id && checkin.plan_id !== plan.id) return null;
  const d = dayNumber(date), from = dayNumber(checkin.start_date), to = dayNumber(checkin.period_end);
  const start = dayNumber(plan.start_date), end = dayNumber(plan.end_date);
  const programEnd = dayNumber(plan.program.planned_end_date);
  if (![d, from, to, start, end, programEnd].every(Number.isFinite) ||
      d < from || d > to || d < start || d > end || d > programEnd) return null;
  const days = plan.content?.days;
  if (!Array.isArray(days) || !days.length) return null;
  const custom = plan.content.schedule_version === 1;
  const offset = d - (custom ? start : dayNumber(plan.program.started_at || plan.start_date));
  if (!Number.isInteger(offset) || offset < 0 || (custom && offset >= days.length)) return null;
  const meals = days[custom ? offset : offset % days.length]?.meals;
  if (!Array.isArray(meals)) return null;
  const row = (plan.daily_progress || []).find(x => x.progress_date === date && (!x.plan_id || x.plan_id === plan.id));
  if (row?.status === 'COMPLETED') return null;
  const checked = new Set(row?.checked_items || []);
  if (!Number.isFinite(minute) || minute < 0 || minute >= 1440) return null;
  const firstSlot = minute < 600 ? 0 : minute < 840 ? 1 : 2;
  return meals.map((meal, index) => ({meal, index, slot: mealSlot(meal?.type)}))
    .filter(({meal,index,slot}) => slot >= firstSlot && typeof meal?.name === 'string' && meal.name.trim() && !checked.has(`meal:${index}`))
    .sort((a,b) => a.slot - b.slot)
    .map(({meal,slot}) => ({ meal: labels[slot], suggestion: meal.name, emoji: icons[slot], kcal: positiveNumber(meal.kcal) }))[0] || null;
}
export function positiveNumber(value) {
  if (value == null || value === '' || typeof value === 'boolean') return null;
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? n : null;
}
export function summaryTarget(rows, date) {
  return Array.isArray(rows) ? positiveNumber(rows.find(row => row.day === date)?.daily_calorie_target) : null;
}
export function remainingEnergy(target, intake, burned) {
  return positiveNumber(target) === null || !Number.isFinite(intake) || !Number.isFinite(burned)
    ? null : Number(target) - intake + burned;
}
export function isSyncedSteps(activity) {
  return activity?.source_type === 'MOBILE' && Number.isFinite(Number(activity.steps)) && activity.steps != null && Number(activity.steps) >= 0;
}

// Lộ trình còn đang chạy/chờ duyệt. Đã hoàn thành hoặc dừng sớm thì mời tạo lộ trình mới
// (API vẫn trả lộ trình cũ với trạng thái COMPLETED để xem lại).
export function hasRunningPlan(plan) {
  return Boolean(plan) && plan.status !== 'COMPLETED' && !['COMPLETED', 'CLOSED'].includes(plan.program?.status);
}
