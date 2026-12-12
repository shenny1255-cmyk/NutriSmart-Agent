export function withTraining(plan, day, date) {
  const state = plan?.training_days?.[date];
  if (!state) return day;
  return { ...day, training: state, exercise: state.session ? {
    name: `Tập nâng cao: ${state.session.focus}`, optional: false,
    duration_min: state.session.minutes, calories_kcal: state.session.kcal,
  } : null };
}
