import { useEffect, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { localizeFoodName } from '../lib/planText.js';
import { exerciseLines } from '../lib/programExport.js';
import { GOAL_ADJUSTMENTS } from '../lib/activityLevels.js';
import ProgramOverview from '../components/ProgramOverview.jsx';
import PlanTabs from '../components/PlanTabs.jsx';

const STATUS = {
  ACTIVE: ['Đang thực hiện', 'bg-accent-soft text-accent-strong'],
  COMPLETED: ['Đã hoàn thành', 'bg-accent-soft text-accent-strong'],
  CANCELLED: ['Đã hủy', 'bg-danger-soft text-danger'],
  REVISED: ['Đã thay thế', 'bg-paper-3 text-ink-2'],
  PENDING_EXPERT_REVIEW: ['Lộ trình đang chờ duyệt', 'bg-warning-soft text-warning-strong'],
};
const RESULT = {
  IN_PROGRESS: 'Đang thực hiện',
  ACHIEVED: 'Đạt mục tiêu',
  NOT_ACHIEVED: 'Chưa đạt mục tiêu',
  UNRATED: 'Chưa đánh giá',
};
const DAY_STATUS = {
  COMPLETED: 'Đã hoàn thành',
  IN_PROGRESS: 'Hoàn thành một phần',
  TODAY: 'Hôm nay',
  MISSED: 'Chưa ghi nhận',
  UPCOMING: 'Chưa tới ngày',
  NOT_STARTED: 'Không thực hiện',
};

export default function PlanHistory() {
  const { tr, trf, locale } = usePageTranslation();
  const [items, setItems] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.planHistory().then(setItems).catch((e) => setError(e.message));
  }, []);

  const date = (value) => value ? new Date(`${String(value).slice(0, 10)}T00:00:00`).toLocaleDateString(locale) : '—';
  const goal = (value) => tr(GOAL_ADJUSTMENTS[value]?.label || value);

  function open(id) {
    setError('');
    api.planHistoryDetail(id).then(setDetail).catch((e) => setError(e.message));
  }

  function summary(item) {
    const weights = [item.start_weight_kg, item.final_weight_kg ?? null, item.target_weight_kg];
    return (
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-6">
        <Field label={tr('Ngày tạo')} value={date(item.created_at)} />
        <Field label={tr('Thời gian')} value={`${date(item.start_date)} – ${date(item.end_date)}`} />
        <Field label={tr('Thời lượng')} value={`${trf('{0} ngày', item.duration_days)}${item.goal_weeks ? ` · ${trf('{0} tuần', item.goal_weeks)}` : ''}`} />
        <Field label={tr('Cân nặng đầu → mục tiêu')} value={weights[0] != null && weights[2] != null ? `${weights[0]} → ${weights[2]} kg` : '—'} />
        <Field label={tr('Cân nặng gần nhất')} value={weights[1] != null ? `${weights[1]} kg` : '—'} />
        <Field label={tr('Kết quả')} value={`${tr(RESULT[item.result] || item.result)} · ${trf('Hoàn thành {0}% số ngày', item.completion_pct)}`} />
      </dl>
    );
  }

  function header(item) {
    const [label, tone] = STATUS[item.status] || [item.status, 'bg-paper-3 text-ink-2'];
    return (
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-display font-semibold">{tr('Mục tiêu')}: {goal(item.goal)}</h2>
        <span className={`rounded-full px-3 py-0.5 text-xs font-bold ${tone}`}>{tr(label)}</span>
      </div>
    );
  }

  return (
    <div>
      <PlanTabs />
      {error && <p role="alert" className="mb-3 text-sm text-danger">{tr(error)}</p>}

      {detail ? (
        <div className="space-y-4">
          <button type="button" onClick={() => setDetail(null)} className="flex min-h-10 items-center gap-2 text-sm font-semibold text-accent-strong">
            <ArrowLeft size={16} aria-hidden="true" />{tr('Quay lại danh sách')}
          </button>
          <section className="space-y-3 rounded-lg bg-paper-2 p-4 shadow-hairline">
            {header(detail)}
            {summary(detail)}
            <p className="text-sm text-ink-2">{tr('Chế độ chỉ đọc: bạn đang xem lại lộ trình, không thể chỉnh sửa.')}</p>
          </section>
          <HistoryDays key={detail.id} days={detail.days} />
        </div>
      ) : items === null ? (
        !error && <p className="text-sm text-ink-2">{tr('Đang tải lịch sử…')}</p>
      ) : items.length === 0 ? (
        <p className="rounded-lg bg-paper-2 p-4 text-sm text-ink-2 shadow-hairline">{tr('Bạn chưa tạo lộ trình nào.')}</p>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => (
            <li key={item.id} className="space-y-3 rounded-lg bg-paper-2 p-4 shadow-hairline">
              <div className="flex flex-wrap items-center justify-between gap-2">
                {header(item)}
                <button type="button" onClick={() => open(item.id)} className="min-h-10 rounded-md border border-rule-2 px-4 text-sm font-semibold text-accent-strong hover:bg-accent-soft">
                  {tr('Xem chi tiết')}
                </button>
              </div>
              {summary(item)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Field({ label, value }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-ink-2">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  );
}

// Dùng lại lịch lộ trình ở chế độ chỉ đọc, kèm thực đơn và vận động của ngày được chọn
function HistoryDays({ days }) {
  const { tr, trf, lang } = usePageTranslation();
  const today = days.find((d) => d.status === 'TODAY');
  const [activeDate, setActiveDate] = useState((today || days[0])?.date);
  if (!days.length) {
    return <p className="rounded-lg bg-paper-2 p-4 text-sm text-ink-2 shadow-hairline">{tr('Lộ trình này chưa được áp dụng nên không có thực đơn để xem.')}</p>;
  }
  const day = days.find((d) => d.date === activeDate) || days[0];
  const exercise = exerciseLines(day.exercise);

  return (
    <ProgramOverview
      readOnly
      historyDays={days}
      activeDate={day.date}
      onPick={setActiveDate}
      renderDetail={() => (
        <section className="space-y-3 rounded-md bg-paper p-4 shadow-hairline sm:p-5">
          <div>
            <h3 className="font-display font-semibold">{trf('Ngày {0}', day.index)} · {day.date.split('-').reverse().join('/')}</h3>
            <p className="text-sm text-ink-2">{tr(DAY_STATUS[day.status] || day.status)}</p>
          </div>
          <div>
            <h4 className="text-sm font-bold">{tr('Thực đơn')}</h4>
            <ul className="mt-1 space-y-2">
              {day.meals.map((meal, i) => (
                <li key={i} className="flex flex-wrap justify-between gap-2 rounded-sm border border-rule-2 p-3 text-sm">
                  <span className="min-w-0">
                    {meal.type && <strong>{tr(meal.type)}: </strong>}
                    {localizeFoodName(meal.name, lang)}
                  </span>
                  <span className="whitespace-nowrap font-semibold text-accent-strong">
                    {meal.kcal} kcal
                    {day.checked_items.includes(`meal:${i}`) && <span className="ml-2">✓ {tr('Đã ăn')}</span>}
                    {day.skipped_items.includes(`meal:${i}`) && <span className="ml-2 text-warning-strong">{tr('Đã bỏ bữa')}</span>}
                  </span>
                </li>
              ))}
              {day.meals.length === 0 && <li className="text-sm text-ink-2">—</li>}
            </ul>
          </div>
          <div>
            <h4 className="text-sm font-bold">{tr('Vận động')}</h4>
            <p className="mt-1 text-sm text-ink-2">
              {exercise.map((line) => localizeFoodName(line, lang)).join(' · ') || '—'}
              {day.checked_items.includes('exercise') && <span className="ml-2 font-semibold text-accent-strong">✓ {tr('Đã tập')}</span>}
            </p>
          </div>
        </section>
      )}
    />
  );
}
