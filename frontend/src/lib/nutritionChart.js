import { nutrientTotal } from './planCalendar.js';

export function nutritionChart(meals) {
  const fields = ['protein_g', 'carb_g', 'fat_g', 'fiber_g'];
  const rows = fields.map((field) => ({ field, ...nutrientTotal(meals, field) }));
  const maximum = Math.max(0, ...rows.map(({ total }) => total || 0));
  const macroEnergy = rows.slice(0, 3).map(({ total }, index) => (total || 0) * (index === 2 ? 9 : 4));
  const energy = macroEnergy.reduce((sum, value) => sum + value, 0);
  return {
    rows: rows.map((row) => ({ ...row, width: maximum ? (row.total || 0) / maximum * 100 : 0 })),
    shares: macroEnergy.map((value) => energy ? value / energy * 100 : 0),
  };
}
