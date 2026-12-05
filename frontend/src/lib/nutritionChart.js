import { nutrientTotal } from './planCalendar.js';

export function nutritionChart(meals, calories = null) {
  const fields = ['protein_g', 'carb_g', 'fat_g', 'fiber_g'];
  const rows = fields.map((field) => ({ field, ...nutrientTotal(meals, field) }));
  const maximum = Math.max(0, ...rows.map(({ total }) => total || 0));
  const macroEnergy = rows.slice(0, 3).map(({ total }, index) => (total || 0) * (index === 2 ? 9 : 4));
  const energy = macroEnergy.reduce((sum, value) => sum + value, 0);
  const loaded = Array.isArray(meals) && calories != null && calories !== ''
    && Number.isFinite(Number(calories)) && Number(calories) >= 0;
  const reported = loaded ? Number(calories) : null;
  // Cho phép sai số làm tròn 1%; không gán kcal còn thiếu cho một chất bất kỳ.
  const inconsistent = loaded && energy > reported + Math.max(1, reported * .01);
  const unattributed = loaded && !inconsistent ? Math.max(0, reported - energy) : null;
  const denominator = loaded && !inconsistent ? Math.max(reported, energy) : 0;
  return {
    rows: rows.map((row) => ({ ...row, width: maximum ? (row.total || 0) / maximum * 100 : 0 })),
    shares: [...macroEnergy, unattributed || 0].map((value) => denominator ? value / denominator * 100 : 0),
    knownCalories: energy,
    unattributedCalories: unattributed,
    inconsistent,
  };
}
