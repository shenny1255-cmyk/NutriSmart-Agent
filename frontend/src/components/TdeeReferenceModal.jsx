import { usePageTranslation } from '../lib/pageTranslations.js';
import { useState } from 'react';
import { BookOpen, Calculator, ExternalLink, Check } from 'lucide-react';
import { Btn, Modal } from './ui.jsx';
import SourceButton from './SourceButton.jsx';
import { ACTIVITY_LEVELS, GOAL_ADJUSTMENTS, TDEE_REFERENCES, calculateEnergyEstimate, findActivityLevel } from '../lib/activityLevels.js';
import { energyCopy } from '../lib/energyCopy.js';

/** Giải thích từng bước bằng dữ liệu đang nhập; mức y tế luôn là tham khảo trước duyệt. */
export default function TdeeReferenceModal({ gender, age, heightCm, weightKg, activityLevel, goal = 'MAINTAIN', storedTarget = null }) {
  const { tr, lang, locale } = usePageTranslation();
  const c = energyCopy(lang);
  const [open, setOpen] = useState(false);
  const estimate = calculateEnergyEstimate({gender, age, height_cm:heightCm, weight_kg:weightKg, activity_level:activityLevel, goal});
  const level = estimate?.level || findActivityLevel(activityLevel);
  const goalInfo = estimate?.goal || GOAL_ADJUSTMENTS[goal] || GOAL_ADJUSTMENTS.MAINTAIN;
  const fmt = (value) => new Intl.NumberFormat(locale, {maximumFractionDigits:4}).format(value);
  const unit = c('unit');
  const signed = (value) => `${value >= 0 ? '+' : '−'} ${fmt(Math.abs(value))}`;
  const stepClass = 'rounded-md border border-rule-2 bg-paper p-4';

  return <>
    <button type="button" onClick={() => setOpen(true)}
      className="inline-flex items-center gap-1 rounded-sm border border-rule-2 bg-paper px-2.5 py-1.5 text-xs font-semibold text-accent-strong transition-colors hover:bg-accent-soft">
      <BookOpen size={13} aria-hidden="true" />{tr('Công thức & nguồn khoa học')}
    </button>
    <Modal open={open} onClose={() => setOpen(false)} motion closeLabel={tr('Đóng')}
      panelClassName="sm:max-w-2xl" icon={<Calculator size={18} />} title={c('title')}
      footer={<Btn variant="primary" onClick={() => setOpen(false)}>{tr('Đã hiểu')}</Btn>}>
      <div className="space-y-4 text-sm text-ink-2">
        <p>{c('intro')}</p>
        {estimate ? <>
          <div className="rounded-md bg-accent-soft p-4 text-accent-strong">
            <p className="text-xs font-semibold uppercase tracking-wide">{c(estimate.medicalReference ? 'medicalTarget' : 'result')}</p>
            <p className="mt-1 text-3xl font-bold tabular-nums">{fmt(estimate.target)} <span className="text-sm font-medium">{unit}</span></p>
            <p className="mt-2 text-xs">{tr(goalInfo.label)} · {tr(level.name)}</p>
          </div>
          <div>
            <p className="mb-2 text-xs font-semibold text-ink">{c('inputs')}</p>
            <div className="grid grid-cols-3 gap-2 text-center text-sm tabular-nums">
              {[`${fmt(weightKg)} kg`, `${fmt(heightCm)} cm`, `${fmt(age)} ${c('years')}`].map((value) => <span key={value} className="rounded-sm bg-paper-3 px-2 py-2">{value}</span>)}
            </div>
          </div>
          {estimate.provisionalSex && <p className="rounded-sm bg-warning-soft p-3 text-xs text-ink">{c('other')}</p>}
          {!estimate.adult && <p className="rounded-sm bg-warning-soft p-3 text-xs text-ink">{c('minor')}</p>}
          <section className={stepClass}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h4 className="font-bold text-ink">{c('rest')}</h4>
              <SourceButton sourceId="CALC_BMR_MIFFLIN" label={tr('Xem nguồn BMR')} />
            </div>
            <p className="mb-2 text-xs">{c('restHelp')}</p>
            <p className="break-words font-mono text-sm tabular-nums">10 × {fmt(weightKg)} + {fmt(6.25)} × {fmt(heightCm)} − 5 × {fmt(age)} {signed(estimate.coefficient)}</p>
            <p className="mt-2 font-bold text-accent-strong">= {fmt(estimate.bmr)} {unit}</p>
          </section>
          <section className={stepClass}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h4 className="font-bold text-ink">{c('daily')}</h4>
              <SourceButton sourceId="CALC_MACRO_VN" label={tr('Nguồn khuyến nghị')} />
            </div>
            <p className="tabular-nums">{fmt(estimate.bmr)} × {fmt(level.multiplier)} = <b>{fmt(estimate.tdee)} {unit}</b></p>
            <p className="mt-2 text-xs">{c('activityHelp')}</p>
          </section>
          <section className={stepClass}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h4 className="font-bold text-ink">{c(estimate.medicalReference ? 'medicalTarget' : 'target')}</h4>
              <SourceButton sourceId="WARN_CALORIE_FLOOR" label={tr('Nguồn ngưỡng calo')} />
            </div>
            <p className="tabular-nums">{fmt(estimate.tdee)} {signed(goalInfo.delta)} = <b>{fmt(estimate.unclampedTarget)} {unit}</b></p>
            <p className="mt-2 text-xs">{c('floor', fmt(estimate.floor))}</p>
            <p className="mt-2 text-xs">{c('rounding')}</p>
            {estimate.floorApplied && <p className="mt-2 rounded-sm bg-warning-soft p-2 text-xs text-ink">{c('floorApplied', signed(estimate.actualAdjustment))}</p>}
            <p className="mt-3 border-t border-rule-2 pt-3 text-lg font-bold text-accent-strong">→ {fmt(estimate.target)} {unit}</p>
            <p className="mt-2 text-xs">{c(({LOSE_WEIGHT:'loss', GAIN_MUSCLE:'gain', GAIN_WEIGHT:'gainWeight', MEDICAL:'medical'})[goal] || 'maintain')}</p>
          </section>
        </> : <p className="rounded-sm bg-paper-3 p-3">{c('missing')}</p>}
        {Number(storedTarget) > 0 && <div className="rounded-sm bg-paper-3 p-3 text-xs">
          <p className="font-semibold text-ink">{c('saved', fmt(storedTarget))}</p><p className="mt-1">{c('saveHelp')}</p>
        </div>}
        <details className="rounded-md border border-rule-2 bg-paper p-4">
          <summary className="cursor-pointer font-bold text-ink">{c('levels')}</summary>
          <p className="my-3 text-xs">{c('levelHelp')}</p>
          <div className="space-y-2">{ACTIVITY_LEVELS.map((lv) => <div key={lv.value}
            className={`rounded-sm border p-3 text-xs ${lv.value === level.value ? 'border-accent-strong bg-accent-soft' : 'border-rule-2'}`}>
            <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-ink">
              <span>{lv.value}. {tr(lv.name)}</span><span className="tabular-nums">× {fmt(lv.multiplier)}</span>
            </div>
            <p className="mt-1">{tr(lv.shortDesc)}</p>
            {lv.value === level.value && <span className="mt-2 inline-flex items-center gap-1 font-semibold text-accent-strong"><Check size={12} aria-hidden="true" />{c('selected')}</span>}
          </div>)}</div>
        </details>
        <details className="rounded-md border border-rule-2 bg-paper p-4">
          <summary className="cursor-pointer font-bold text-ink">{c('sources')}</summary>
          <ul className="mt-3 space-y-3 text-xs">{TDEE_REFERENCES.map((ref) => <li key={ref.id} className="rounded-sm bg-paper-3 p-3">
            <p className="font-semibold text-ink">{tr(ref.title)}</p><p className="mt-1 text-muted">{ref.journal}</p>
            <p className="my-2">{c(ref.noteKey)}</p>
            {ref.sourceId ? (
              <SourceButton sourceId={ref.sourceId} label={tr('Xem nguồn nội bộ')} />
            ) : (
              <a href={ref.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-accent-strong underline underline-offset-2">{c('sourceLink')}<ExternalLink size={12} aria-hidden="true" /></a>
            )}
          </li>)}</ul>
        </details>
        <p className="text-xs text-muted">{c('scope')}</p>
      </div>
    </Modal>
  </>;
}
