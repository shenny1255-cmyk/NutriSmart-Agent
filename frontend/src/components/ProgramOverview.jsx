import { useRef, useState } from 'react';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { localizeFoodName } from '../lib/planText.js';
import { CalendarDays, FileDown } from 'lucide-react';
import { exportProgramPdf, buildProgramRows, exerciseLines } from '../lib/programExport.js';

const PERIOD_DAYS = 14;

function parseDate(value) {
  return new Date(`${value}T00:00:00`);
}

function toKey(value) {
  const y = value.getFullYear();
  const m = String(value.getMonth() + 1).padStart(2, '0');
  const d = String(value.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function addDays(key, n) {
  const d = parseDate(key);
  d.setDate(d.getDate() + n);
  return toKey(d);
}

function dm(key) {
  const d = parseDate(key);
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`;
}

// Trạng thái hiển thị của một ngày → màu ô
const LOOK = {
  done: 'bg-accent-strong text-accent-ink',
  partial: 'bg-accent-soft text-ink shadow-[inset_0_0_0_1px_rgba(21,122,64,0.35)]',
  missed: 'bg-danger-soft text-danger shadow-[inset_0_0_0_1px_rgba(201,54,58,0.3)]',
  today: 'bg-paper-2 text-ink shadow-[inset_0_0_0_2px_rgb(46,154,91)]',
  future: 'bg-paper-2 text-ink-2 shadow-hairline',
};

// Trạng thái ngày do API lịch sử trả về → kiểu ô
const HISTORY_LOOK = {
  COMPLETED: 'done', IN_PROGRESS: 'partial', TODAY: 'today', MISSED: 'missed',
};

// Lịch sử: Đợt lấy đúng theo ngày server trả, không suy ra từ lộ trình đang chạy
function historyPeriods(days) {
  const periods = [];
  for (const day of days) {
    let period = periods.at(-1);
    if (period?.number !== day.period) {
      period = { number: day.period, from: day.date, days: [] };
      periods.push(period);
    }
    period.to = day.date;
    period.days.push({ date: day.date, index: day.index, status: HISTORY_LOOK[day.status] || 'future' });
  }
  return periods;
}
export function programRange(plan) {
  const start = plan?.program?.started_at || plan?.current_checkin?.start_date || plan?.start_date;
  const total = Number(plan?.program?.total_periods) || 0;
  if (!start || !total) return null;
  const lengths = plan?.program?.period_days?.length === total ? plan.program.period_days.map(Number) : Array(total).fill(PERIOD_DAYS);
  const totalDays = lengths.reduce((a,b)=>a+b,0);
  return { start, total, lengths, totalDays, end: addDays(start, totalDays - 1) };
}

export default function ProgramOverview({
  plan, today, activeDate, onPick, checkedByDate, statusByDate, totalItems, renderDetail,
  readOnly = false, historyDays,
}) {
  const { tr, trf, lang } = usePageTranslation();
  const [showAll, setShowAll] = useState(false);
  const [printError, setPrintError] = useState(false);
  const [showMenus, setShowMenus] = useState(false);
  const detailRef = useRef(null);
  const range = readOnly ? { totalDays: historyDays?.length || 0 } : programRange(plan);
  if (!range?.totalDays) return null;

  // Tiến độ cả chương trình từ server, đè bằng bản đang sửa của Đợt hiện tại
  const progress = {};
  for (const row of plan?.program_days || []) {
    progress[row.progress_date] = { count: row.count, status: row.status };
  }
  for (const [date, items] of Object.entries(checkedByDate || {})) {
    progress[date] = { count: items.filter(key => key !== 'meal:3').length, status: statusByDate?.[date] || progress[date]?.status };
  }
  const checkins = {};
  for (const c of plan?.program_checkins || []) checkins[c.period_number] = c;
  const currentNumber = plan?.current_checkin?.period_number;
  const need = totalItems || 4;

  function statusOf(date) {
    const p = progress[date];
    if (date > today) return 'future';
    if (date === today) return 'today';
    if (!p || p.count === 0) return 'missed';
    if (plan.training_days?.[date]) return plan.training_days[date].complete && p.status === 'COMPLETED' ? 'done' : 'partial';
    return p.status === 'COMPLETED' || p.count >= need ? 'done' : 'partial';
  }

  const periods = readOnly ? historyPeriods(historyDays) : Array.from({ length: range.total }, (_, k) => {
    const offset = range.lengths.slice(0,k).reduce((a,b)=>a+b,0);
    const length = range.lengths[k];
    const from = addDays(range.start, offset);
    const to = addDays(from, length - 1);
    const days = Array.from({ length }, (_, i) => {
      const date = addDays(from, i);
      const status = statusOf(date);
      return { date, status, count: progress[date]?.count || 0, index: offset + i + 1 };
    });
    const number = k + 1;
    const state = number < currentNumber ? 'done' : number === currentNumber ? 'current' : 'upcoming';
    return { number, from, to, days, state, checkin: checkins[number] };
  });

  const selectedPeriod = periods.find((period) => period.days.some(({ date }) => date === activeDate))
    || periods.find(({ number }) => number === currentNumber) || periods[0];
  const visiblePeriods = showAll ? periods : [selectedPeriod];

  function selectDate(date) {
    onPick(date);
    setShowAll(false);
    detailRef.current?.focus();
  }

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(17rem,0.55fr)]">
      <section ref={detailRef} tabIndex={-1} aria-label={tr("Thực đơn và hoạt động")} className="order-2 min-w-0 lg:order-1">
        {renderDetail?.()}
      </section>
      <aside aria-label={tr("Toàn bộ lộ trình")} className="order-1 min-w-0 space-y-3 rounded-lg bg-paper-2 p-4 shadow-hairline lg:order-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display font-semibold">{tr("Lịch lộ trình")}</h2>
          <span className="text-xs text-ink-2">{trf('{0} ngày', range.totalDays)}</span>
        </div>
        <button
          type="button"
          onClick={() => setShowAll(!showAll)}
          aria-expanded={showAll}
          className="min-h-10 rounded-md border border-rule-2 px-3 text-sm font-semibold text-accent-strong hover:bg-accent-soft"
        >
          {showAll ? tr('Thu gọn lịch') : trf('Xem toàn bộ {0} ngày', range.totalDays)}
        </button>
        {!readOnly && <>
        <button
          type="button"
          onClick={() => setPrintError(!exportProgramPdf(plan, range, tr('Lộ trình dinh dưỡng')))}
          className="flex min-h-10 items-center gap-2 rounded-md border border-rule-2 px-3 text-sm font-semibold text-accent-strong hover:bg-accent-soft"
        >
          <FileDown size={15} aria-hidden="true" />{tr('Xuất PDF toàn bộ lộ trình')}
        </button>
        <button
          type="button"
          onClick={() => setShowMenus(!showMenus)}
          aria-expanded={showMenus}
          className="flex min-h-10 w-full items-center justify-between gap-2 rounded-md border border-rule-2 px-3 text-sm font-semibold text-accent-strong hover:bg-accent-soft"
        >
          <span>{tr('Thực đơn của cả lộ trình')}</span>
          <span aria-hidden="true">{showMenus ? '▲' : '▼'}</span>
        </button>
        {showMenus && (
          <ul className="max-h-[60vh] space-y-2 overflow-y-auto rounded-md bg-paper p-2" aria-label={tr('Thực đơn của cả lộ trình')}>
            {buildProgramRows(plan, range).map((row) => (
              <li key={row.date} className={`rounded-sm border p-2 text-sm ${row.date === activeDate ? 'border-accent-strong' : 'border-rule-2'}`}>
                <button type="button" onClick={() => selectDate(row.date)} className="flex w-full items-center justify-between gap-2 text-left font-bold">
                  <span>{tr('Ngày')} {row.index} · {dm(row.date)}</span>
                  <span className="text-accent-strong">{row.totalKcal} kcal</span>
                </button>
                <ul className="mt-1 space-y-0.5 text-xs text-ink-2">
                  {row.meals.slice(0, 3).map((meal, i) => <li key={i}>{localizeFoodName(meal.name, lang)} · {meal.kcal} kcal</li>)}
                  {row.meals.length === 0 && <li>—</li>}
                  {row.exercise && <li className="font-medium">{tr('Vận động')}: {exerciseLines(row.exercise).map((line) => localizeFoodName(line, lang)).join(' · ').replace(': ·', ':')}</li>}
                </ul>
              </li>
            ))}
          </ul>
        )}
        </>}
        {printError && <p role="alert" className="text-sm text-warning-strong">{tr('Trình duyệt đang chặn cửa sổ in. Hãy cho phép cửa sổ bật lên của trang này rồi chọn Lưu dưới dạng PDF.')}</p>}
        <div className={showAll ? 'max-h-[65vh] space-y-4 overflow-y-auto p-1' : 'space-y-4'}>
          {visiblePeriods.map((period) => (
            <article key={period.number} className="space-y-2">
              <header>
                <h3 className="text-sm font-bold">{tr('Đợt')} {period.number} · {dm(period.from)} – {dm(period.to)}</h3>
                <p className="text-xs text-ink-2">{tr('Ngày')} {period.days[0].index}–{period.days.at(-1).index}</p>
              </header>
              <div className="grid grid-cols-5 gap-1.5" role="group" aria-label={trf('Các ngày của Đợt {0}', period.number)}>
                {period.days.map((day) => (
                  <button
                    key={day.date}
                    type="button"
                    onClick={() => selectDate(day.date)}
                    aria-pressed={day.date === activeDate}
                    aria-current={day.date === today ? 'date' : undefined}
                    aria-label={trf('Ngày {0}', day.index) + ' · ' + dm(day.date)}
                    className={`min-h-10 rounded-md px-1 text-sm font-bold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus ${LOOK[day.status]} ${day.date === activeDate ? 'ring-2 ring-inset ring-accent-strong' : ''}`}
                  >
                    {String(day.index).padStart(2, '0')}
                  </button>
                ))}
              </div>
              {!readOnly && <CheckinBar period={period} today={today} />}
            </article>
          ))}
        </div>
      </aside>
    </div>
  );
}

function CheckinBar({ period, today }) {
  const { tr, trf } = usePageTranslation();
  const c = period.checkin;
  const opens = addDays(period.to, 1);
  let tone = 'bg-paper-3 text-ink-2';
  let title = trf('Check-in dự kiến {0}', dm(opens));
  let text = trf('Mở sau check-in Đợt {0}. Thực đơn có thể đổi theo kết quả đợt trước.', period.number - 1);

  if (period.state === 'current') {
    tone = 'bg-warning-soft text-warning-strong';
    const left = Math.round((parseDate(opens) - parseDate(today)) / 86400000);
    title = left > 0 ? trf('Check-in mở ngày {0}', dm(opens)) : 'Check-in đang mở';
    text = left > 0
      ? trf('Còn {0} ngày. Ghi nhật ký đều để kết quả đủ tin cậy.', left)
      : 'Hãy cập nhật cân nặng, mức vận động và mức tuân thủ ở khung theo dõi đợt.';
  } else if (period.state === 'done') {
    if (c?.status === 'COMPLETED') {
      tone = 'bg-accent-soft text-accent-strong';
      title = c.actual_weight_kg != null
        ? `Check-in · ${c.baseline_weight_kg} → ${c.actual_weight_kg} kg`
        : 'Đã check-in';
      text = [
        c.adherence_pct != null ? trf('Tuân thủ khoảng {0}%', c.adherence_pct) : null,
        c.meal_log_days != null ? trf('{0} ngày có nhật ký', c.meal_log_days) : null,
      ].filter(Boolean).join(' · ') || 'Đã ghi nhận kết quả đợt này.';
    } else {
      tone = 'bg-danger-soft text-danger';
      title = 'Đã bỏ lỡ check-in';
      text = 'Đợt này không có số liệu cân nặng cuối đợt.';
    }
  } else if (period.number === 1) {
    text = 'Thực đơn có thể đổi theo kết quả check-in.';
  }

  return (
    <div className={`flex items-start gap-2.5 rounded-sm px-3 py-2.5 ${tone}`}>
      <CalendarDays size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        <p className="text-sm font-semibold">{tr(title)}</p>
        <p className="text-xs leading-relaxed text-ink-2">{tr(text)}</p>
      </div>
    </div>
  );
}
