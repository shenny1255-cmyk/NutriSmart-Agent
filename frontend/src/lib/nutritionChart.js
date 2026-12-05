import { nutrientTotal } from './planCalendar.js';

export function nutritionChart(meals) {
  const fields = ['protein_g', 'carb_g', 'fat_g', 'fiber_g'];
  const rows = fields.map((field) => ({ field, ...nutrientTotal(meals, field) }));
  const maximum = Math.max(0, ...rows.map(({ total }) => total || 0));
  // Vòng so sánh gram như thanh ngang; bỏ chất bằng 0 hoặc chưa có số liệu.
  const present = rows.map((row, index) => ({...row, index})).filter(row => row.total > 0);
  const grams = present.reduce((sum, row) => sum + row.total, 0);
  return {
    rows: rows.map((row) => ({ ...row, width: maximum ? (row.total || 0) / maximum * 100 : 0 })),
    segments: present.map(row => ({...row, share: row.total / grams * 100})),
  };
}
