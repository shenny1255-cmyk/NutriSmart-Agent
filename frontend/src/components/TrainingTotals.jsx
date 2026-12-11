import { usePageTranslation } from '../lib/pageTranslations.js';

export default function TrainingTotals({ totals }) {
  const { tr, locale } = usePageTranslation();
  if (!totals) return null;
  const number = value => new Intl.NumberFormat(locale, { maximumFractionDigits:0 }).format(value);
  return <section aria-label={tr('Tổng calo luyện tập của lộ trình')} className="space-y-3 rounded-lg border border-rule-2 bg-paper-2 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="font-semibold text-ink">{tr('Tổng calo luyện tập của lộ trình')}</h3>
      <span className="text-xs text-muted">{totals.from_date} → {totals.to_date}</span>
    </div>
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {[[tr('Dự kiến cả lộ trình'), `~${number(totals.planned_kcal)} kcal`], [tr('Đã ghi Nhật ký'), `${number(totals.logged_kcal)} kcal`], [tr('Buổi theo lịch'), number(totals.planned_sessions)]].map(([label,value]) =>
        <div key={label} className="rounded-md bg-paper-3 p-3"><dt className="text-xs text-ink-2">{label}</dt><dd className="mt-1 text-lg font-bold text-accent-strong">{value}</dd></div>)}
    </dl>
    <p className="text-xs text-ink-2">{tr(totals.note)}</p>
  </section>;
}
