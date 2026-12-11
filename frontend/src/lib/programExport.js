import { withTraining } from './trainingProgress.js';
import { planDayIndex } from './planCalendar.js';

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function addDays(key, n) {
  const d = new Date(`${key}T00:00:00`);
  d.setDate(d.getDate() + n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

// Dựng bảng toàn bộ lộ trình: mỗi ngày kèm danh sách món và TỔNG kcal/ngày.
export function buildProgramRows(plan, range) {
  return Array.from({ length: range.totalDays }, (_, i) => {
    const date = addDays(range.start, i);
    const day = withTraining(plan, plan.content?.days?.[planDayIndex(plan, date)], date);
    const meals = (day?.meals || []).map((meal) => ({ name: meal.name || '', kcal: Number(meal.kcal) || 0 }));
    return { index: i + 1, date, meals, totalKcal: meals.reduce((sum, meal) => sum + meal.kcal, 0), exercise: day?.exercise };
  });
}

// Mô tả buổi vận động của một ngày: từng hoạt động kèm số phút.
export function exerciseLines(exercise) {
  if (!exercise || typeof exercise !== 'object') return exercise ? [String(exercise)] : [];
  if (exercise.type === 'REST') return ['Ngày nghỉ'];
  const lines = (exercise.activities?.length ? exercise.activities : [exercise])
    .map((item) => `${item.name} (${item.duration_min} phút, ${item.calories_kcal} kcal)`);
  return exercise.optional ? ['Tùy chọn:', ...lines] : lines;
}

// Mở cửa sổ in; người dùng chọn "Lưu dưới dạng PDF" để xuất file toàn bộ lộ trình.
export function exportProgramPdf(plan, range, title = 'Lộ trình dinh dưỡng') {
  const rows = buildProgramRows(plan, range);
  const body = rows.map((row) => `<tr>
    <td>${row.index}</td><td>${esc(row.date.split('-').reverse().join('/'))}</td>
    <td>${row.meals.map((meal) => `${esc(meal.name)} (${meal.kcal} kcal)`).join('<br>') || '—'}</td>
    <td class="num"><b>${row.totalKcal}</b></td>
    <td>${exerciseLines(row.exercise).map(esc).join('<br>') || '—'}</td></tr>`).join('');
  const html = `<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>${esc(title)}</title>
<style>body{font-family:Arial,sans-serif;margin:24px;color:#111}h1{font-size:20px}table{width:100%;border-collapse:collapse;font-size:12px}
th,td{border:1px solid #bbb;padding:5px 7px;vertical-align:top;text-align:left}th{background:#eef5f0}.num{text-align:right;white-space:nowrap}
tr{page-break-inside:avoid}</style></head><body>
<h1>${esc(title)}</h1><p>${esc(range.start.split('-').reverse().join('/'))} – ${esc(range.end.split('-').reverse().join('/'))} · ${range.totalDays} ngày</p>
<table><thead><tr><th>Ngày</th><th>Ngày tháng</th><th>Món ăn</th><th>Tổng kcal/ngày</th><th>Vận động</th></tr></thead><tbody>${body}</tbody></table>
<script>window.onload=function(){window.print();}</script></body></html>`;
  const win = window.open('', '_blank');
  if (!win) return false;
  win.document.open();
  win.document.write(html);
  win.document.close();
  return true;
}
