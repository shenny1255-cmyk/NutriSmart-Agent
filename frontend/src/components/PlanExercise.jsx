// Hiển thị vận động trong lộ trình: từng hoạt động, ngày nghỉ, tỷ lệ sở thích và nguồn tham khảo.
import { BedDouble } from 'lucide-react';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { usePreferences } from '../lib/preferences.jsx';
import { localizeFoodName } from '../lib/planText.js';
import SourceButton from './SourceButton.jsx';
import SourceDisclosure from './SourceDisclosure.jsx';

const SOURCE_LABELS = {
  'pa-moh-vn': 'Nguồn: Bộ Y tế Việt Nam',
  'pa-who': 'Nguồn: WHO',
  'pa-weight-loss': 'Nguồn: giảm cân (ACSM)',
  'pa-weight-health': 'Nguồn: cân nặng (CDC)',
  'pa-strength': 'Nguồn: tập sức mạnh (ACSM)',
  'pa-older': 'Nguồn: người cao tuổi (CDC)',
};

function Sources({ ids = [] }) {
  const { tr } = usePageTranslation();
  if (!ids.length) return null;
  return (
    <SourceDisclosure><div className="flex flex-wrap gap-3">
      {ids.map((id) => <SourceButton key={id} sourceId={id} label={tr(SOURCE_LABELS[id] || 'Xem nguồn')} />)}
    </div></SourceDisclosure>
  );
}

export function PlanExerciseDetails({ exercise, sources }) {
  const { tr } = usePageTranslation();
  const { lang } = usePreferences();
  const activities = exercise?.activities || [];
  if (!activities.length) return null;
  return (
    <div className="mx-3 mb-2 space-y-1.5 rounded-md bg-paper-3 px-3 py-2">
      <ul className="space-y-1 text-sm text-ink-2">
        {activities.map((item, index) => (
          <li key={index} className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {localizeFoodName(item.name, lang)}
              <span className="ml-2 rounded-full bg-paper-2 px-2 py-0.5 text-xs text-muted">
                {item.favorite ? tr('Bạn thích') : item.kind === 'STRENGTH' ? tr('Sức mạnh') : item.kind === 'BALANCE' ? tr('Thăng bằng') : tr('Bổ trợ')}
              </span>
            </span>
            <span className="[font-variant-numeric:tabular-nums]">{item.duration_min} {tr('phút')} · {item.calories_kcal} kcal</span>
          </li>
        ))}
      </ul>
      <Sources ids={sources} />
    </div>
  );
}

export function PlanRestDay() {
  const { tr } = usePageTranslation();
  return (
    <li className="relative py-1">
      <span className="absolute -left-[1.72rem] top-1/2 h-3 w-3 -translate-y-1/2 rounded-full border-2 border-paper-2 bg-rule" />
      <div className="flex items-center gap-3 rounded-md bg-paper-3 p-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-info-soft text-info"><BedDouble size={17} /></span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold text-ink">{tr('Ngày nghỉ')}</span>
          <span className="block text-xs text-ink-2">{tr('Cơ thể cần hồi phục. Hôm nay không cần tick vận động; đi lại nhẹ nhàng nếu bạn muốn.')}</span>
        </span>
      </div>
    </li>
  );
}

export function PlanExerciseSummary({ meta }) {
  const { tr } = usePageTranslation();
  if (!meta) return null;
  return (
    <div className="mt-3 space-y-2 rounded-lg border border-rule-2 bg-paper-3 p-3 text-sm text-ink-2">
      <p className="font-semibold text-ink">{tr('Kế hoạch vận động')}</p>
      <div className="flex flex-wrap gap-2 text-xs">
        <span className="rounded-full bg-paper-2 px-2.5 py-1 font-medium">{meta.train_days_per_week} {tr('buổi tập/tuần')}</span>
        <span className="rounded-full bg-paper-2 px-2.5 py-1 font-medium">{meta.weekly_minutes} {tr(meta.mode === 'ADVANCED' ? 'phút/tuần' : 'phút ở tuần cuối')}</span>
        {meta.weekly_kcal != null && <span className="rounded-full bg-paper-2 px-2.5 py-1 font-medium">~{meta.weekly_kcal} kcal/tuần (dự kiến)</span>}
        {meta.favorites?.length > 0 && (
          <span className="rounded-full bg-accent-soft px-2.5 py-1 font-medium text-accent-strong">
            {meta.favorite_minutes_pct}% {tr('thời lượng cho môn bạn thích')}
          </span>
        )}
      </div>
      <ul className="list-disc space-y-0.5 pl-4 text-xs">
        {(meta.notes || []).map((note, index) => <li key={index}>{tr(note)}</li>)}
      </ul>
      {meta.mix && <div className="space-y-1 rounded-md bg-paper-2 p-3 text-xs">
        <p className="font-semibold text-ink">{tr('Phân bổ bài chính theo hình thức')}</p>
        {[...new Set([...Object.keys(meta.mix.requested_pct), ...Object.keys(meta.mix.actual_pct)])].map(key => <p key={key}>{tr(({weight:'Tạ, máy',calisthenics:'Tự trọng',cardio:'Cardio'})[key] || key)}: {tr('mục tiêu')} {meta.mix.requested_pct[key] || 0}% · {tr('lịch thực tế')} {meta.mix.actual_pct[key] || 0}%</p>)}
        <p className="text-muted">{tr(meta.mix.note)} {tr('Khởi động:')} {meta.mix.warmup_minutes} {tr('phút/tuần')}.</p>
      </div>}
      <Sources ids={meta.sources} />
    </div>
  );
}
