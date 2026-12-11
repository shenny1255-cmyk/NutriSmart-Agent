import { useEffect, useState } from 'react';
import { Beef, Droplet, Flame, Footprints, Leaf, Scale, Target, Wheat } from 'lucide-react';
import { api } from '../lib/api.js';
import { remainingEnergy, summaryTarget } from '../lib/dailyOverview.js';
import { nutrientTotal } from '../lib/planCalendar.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import SourceButton from './SourceButton.jsx';
import SourceDisclosure from './SourceDisclosure.jsx';

export default function PlanDailyNutrition({ date, refreshKey }) {
  const { tr, locale } = usePageTranslation();
  const [data, setData] = useState(null);

  useEffect(() => {
    let alive = true;
    Promise.allSettled([api.dailySummary(1), api.meals(date), api.activities(date)])
      .then(([summary, meals, activities]) => {
        if (!alive) return;
        setData({
          date,
          target: summary.status === 'fulfilled' ? summaryTarget(summary.value, date) : null,
          meals: meals.status === 'fulfilled' && Array.isArray(meals.value) ? meals.value : null,
          activities: activities.status === 'fulfilled' && Array.isArray(activities.value) ? activities.value : null,
        });
      });
    return () => { alive = false; };
  }, [date, refreshKey]);

  const current = data?.date === date ? data : null;
  const sum = (rows, field) => rows?.reduce((total, row) => total + (Number(row[field]) || 0), 0) ?? null;
  const intake = sum(current?.meals, 'calories_kcal');
  const burned = sum(current?.activities, 'calories_burned');
  const remaining = remainingEnergy(current?.target, intake, burned);
  const energy = [
    [tr('Mục tiêu cần nạp'), current?.target, Target],
    [tr('Đã nạp'), intake, Flame],
    [tr('Đã tiêu hao'), burned, Footprints],
    [tr(remaining < 0 ? 'Dư thừa' : 'Còn lại'), remaining == null ? null : Math.abs(remaining), Scale],
  ];
  const nutrients = [
    [tr('Protein'), 'protein_g', Beef],
    [tr('Carb'), 'carb_g', Wheat],
    [tr('Chất béo'), 'fat_g', Droplet],
    [tr('Chất xơ'), 'fiber_g', Leaf],
  ];
  const format = (value, unit) => value == null
    ? '—'
    : `${new Intl.NumberFormat(locale, { maximumFractionDigits: unit === 'kcal' ? 0 : 1 }).format(value)} ${unit}`;

  return (
    <section className="space-y-3" aria-label={tr('Dinh dưỡng đã nạp hôm nay')}>
      <dl className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {energy.map(([title, value, Icon], index) => (
          <div key={title} className="rounded-lg bg-paper-2 p-3 shadow-hairline sm:p-4">
            <dt className="flex items-center justify-between gap-2 text-sm font-bold">
              {title}
              <Icon size={17} className={index === 2 ? 'shrink-0 text-warning-strong' : 'shrink-0 text-accent-strong'} aria-hidden="true" />
            </dt>
            <dd className="mt-2 font-display text-xl font-bold">{format(value, 'kcal')}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-bold">{tr('Dinh dưỡng đã nạp hôm nay')}</h2>
        <SourceDisclosure><div className="flex flex-wrap items-center gap-3">
          <SourceButton sourceId="CALC_MACRO_VN" label={tr('Nguồn khuyến nghị')} />
          <SourceButton sourceId="FOOD_DB_VN" label={tr('Bảng thực phẩm')} />
        </div></SourceDisclosure>
      </div>
      <dl className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {nutrients.map(([title, field, Icon]) => {
          const { total, incomplete } = nutrientTotal(current?.meals, field);
          return (
            <div key={field} className="flex items-center gap-2 rounded-lg bg-paper-2 p-3 shadow-hairline">
              <span className="rounded-full bg-accent-soft p-2 text-accent-strong"><Icon size={16} aria-hidden="true" /></span>
              <div>
                <dt className="text-xs text-ink-2">{title}</dt>
                <dd className="font-semibold">{format(total, 'g')}</dd>
                {incomplete && <p className="text-xs text-ink-2">{tr('Thiếu dữ liệu')}</p>}
              </div>
            </div>
          );
        })}
      </dl>
    </section>
  );
}
