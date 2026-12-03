import { usePageTranslation } from '../lib/pageTranslations.js';
import { usePreferences } from '../lib/preferences.jsx';
// Toàn bộ lộ trình: hiện hết mọi ngày của chương trình, mỗi Đợt check-in 14 ngày là một khung riêng,
// Đợt 1 ở trên, Đợt 2 ở dưới... Bấm một ngày để xem chi tiết ngay dưới khung của Đợt đó.
import { CalendarDays } from 'lucide-react';

const PERIOD_DAYS = 14;
const WEEKDAYS = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];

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
const BAR = {
  done: 'bg-accent-strong', partial: 'bg-accent', missed: 'bg-danger opacity-60', today: 'bg-accent', future: 'bg-rule',
};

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
}) {
  const { tr, lang, locale, trf } = usePageTranslation();
  const {t}=usePreferences();
  const range = programRange(plan);
  if (!range) return null;

  // Tiến độ cả chương trình từ server, đè bằng bản đang sửa của Đợt hiện tại
  const progress = {};
  for (const row of plan.program_days || []) {
    progress[row.progress_date] = { count: row.count, status: row.status };
  }
  for (const [date, items] of Object.entries(checkedByDate || {})) {
    progress[date] = { count: items.length, status: statusByDate?.[date] || progress[date]?.status };
  }
  const checkins = {};
  for (const c of plan.program_checkins || []) checkins[c.period_number] = c;
  const currentNumber = plan.current_checkin?.period_number;
  const need = totalItems || 4;

  function statusOf(date) {
    const p = progress[date];
    if (date > today) return 'future';
    if (date === today) return 'today';
    if (!p || p.count === 0) return 'missed';
    return p.status === 'COMPLETED' || p.count >= need ? 'done' : 'partial';
  }

  const periods = Array.from({ length: range.total }, (_, k) => {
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

  const dayNumber = Math.max(0, Math.min(range.totalDays, Math.round((parseDate(today) - parseDate(range.start)) / 86400000) + 1));
  const pastDays = periods.flatMap((p) => p.days).filter((d) => d.date < today);
  const fullDays = pastDays.filter((d) => d.status === 'done').length;

  return (
    <section aria-label={tr("Toàn bộ lộ trình")} className="space-y-4">
      <div className="space-y-3 rounded-md bg-paper-2 p-4 shadow-hairline sm:p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-display font-semibold">{t('Toàn bộ lộ trình')}</h2>
          <p className="text-sm text-ink-2">
            {tr("Ngày")} <strong className="text-ink">{dayNumber}</strong>/{range.totalDays} · {dm(range.start)} → {dm(range.end)}
            {pastDays.length > 0 && <> · {tr('Đủ 4/4 mục:')} <strong className="text-ink">{fullDays}/{pastDays.length}</strong> {tr("ngày")}</>}
          </p>
        </div>
        <div className="grid gap-1.5" style={{ gridTemplateColumns: `repeat(${Math.min(range.total, 6)}, minmax(0, 1fr))` }}>
          {periods.map((p) => (
            <a
              key={p.number}
              href={`#dot-${p.number}`}
              aria-label={trf('Tới Đợt {0}', p.number)}
              className={`flex h-9 items-end gap-px rounded-sm p-1 ${p.state === 'current' ? 'bg-accent-soft' : 'bg-paper-3'}`}
            >
              {p.days.map((d) => (
                <span
                  key={d.date}
                  className={`flex-1 rounded-[1px] ${BAR[d.status]}`}
                  style={{ height: d.status === 'future' ? 3 : Math.max(3, Math.round((Math.min(d.count, need) / need) * 24)) }}
                />
              ))}
            </a>
          ))}
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
          <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-accent-strong" />{tr("Đủ mục")}</li>
          <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-accent-soft shadow-[inset_0_0_0_1px_rgba(21,122,64,0.35)]" />{tr("Một phần")}</li>
          <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-danger-soft shadow-[inset_0_0_0_1px_rgba(201,54,58,0.3)]" />{tr("Bỏ lỡ")}</li>
          <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-paper-2 shadow-[inset_0_0_0_2px_rgb(46,154,91)]" />{tr("Hôm nay")}</li>
          <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-[3px] bg-paper-2 shadow-hairline" />{tr("Sắp tới")}</li>
        </ul>
      </div>

      {periods.map((p) => {
        const picked = p.days.some((d) => d.date === activeDate);
        return (
          <article
            key={p.number}
            id={`dot-${p.number}`}
            className={`scroll-mt-4 space-y-3 rounded-md bg-paper-2 p-4 sm:p-5 ${p.state === 'current' ? 'shadow-[0_0_0_2px_rgb(46,154,91)]' : 'shadow-hairline'}`}
          >
            <header className="flex flex-wrap items-center gap-3">
              <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-md font-display text-lg font-bold ${
                p.state === 'current' ? 'bg-accent-strong text-accent-ink' : p.state === 'done' ? 'bg-accent-soft text-accent-strong' : 'bg-paper-3 text-ink-2'
              }`}>{p.number}</span>
              <div className="min-w-0 flex-1">
                <h3 className="font-semibold text-ink">{tr('Đợt')} {p.number} · {dm(p.from)} – {dm(p.to)}</h3>
                <p className={`text-xs font-semibold ${p.state === 'current' ? 'text-warning-strong' : p.state === 'done' ? 'text-accent-strong' : 'text-ink-2'}`}>
                  {p.state === 'current'
                    ? (today > p.to
                      ? trf('Đã đủ {0} ngày · chờ check-in', p.days.length)
                      : trf('Đang diễn ra · ngày {0}/{1}', Math.max(1, Math.round((parseDate(today) - parseDate(p.from)) / 86400000) + 1), p.days.length))
                    : p.state === 'done' ? tr('Đã kết thúc') : tr('Sắp tới')}
                </p>
              </div>
            </header>

            <div className="grid grid-cols-7 gap-1 sm:gap-1.5" role="group" aria-label={trf('Các ngày của Đợt {0}', p.number)}>
              {p.days.map((d) => {
                const selected = d.date === activeDate;
                return (
                  <button
                    key={d.date}
                    type="button"
                    onClick={() => onPick(d.date)}
                    aria-pressed={selected}
                    aria-label={`Ngày ${d.index}, ${dm(d.date)}${d.status === 'future' ? ', sắp tới' : `, ${d.count} trên ${need} mục`}`}
                    className={[
                      'flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-sm px-0.5 py-1.5 transition-transform duration-short ease-out hover:-translate-y-px focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
                      LOOK[d.status],
                      selected ? 'outline outline-[2.5px] outline-offset-1 outline-ink' : '',
                    ].join(' ')}
                  >
                    <span className="text-[10px] font-semibold opacity-80">{tr(WEEKDAYS[parseDate(d.date).getDay()])}</span>
                    <span className="text-sm font-bold [font-variant-numeric:tabular-nums]">{parseDate(d.date).getDate()}</span>
                    <span className="flex gap-0.5" aria-hidden="true">
                      {Array.from({ length: need }, (_, k) => (
                        <span key={k} className={`h-1 w-1 rounded-full ${k < d.count ? 'bg-current' : 'bg-current opacity-25'}`} />
                      ))}
                    </span>
                  </button>
                );
              })}
            </div>

            <CheckinBar period={p} today={today} />

            {picked && renderDetail ? <div className="pt-1">{renderDetail()}</div> : null}
          </article>
        );
      })}
    </section>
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
      : 'Hãy cập nhật cân nặng và cảm nhận ở khung theo dõi phía trên.';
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
