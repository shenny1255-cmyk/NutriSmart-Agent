// Tóm tắt metadata cá nhân hóa & chống lặp của lộ trình (content.meta / plan.meta).
// Lộ trình cũ không có meta -> không hiển thị (trả null), vẫn đọc bình thường.
import { useState } from 'react';
import { AlertTriangle, ChevronDown, Info, Sparkles } from 'lucide-react';
import { usePageTranslation } from '../lib/pageTranslations.js';

export default function PlanMetaSummary({ plan }) {
  const { tr } = usePageTranslation();
  const [showDupList, setShowDupList] = useState(false);
  const meta = plan?.meta || plan?.content?.meta;
  if (!meta) return null;

  const daysCount = plan?.content?.days?.length || 7;
  const totalMeals = daysCount * 3;
  const dupMains = Array.isArray(meta.duplicate_mains) ? meta.duplicate_mains : [];
  const rawReasons = Array.isArray(meta.reasons) ? meta.reasons : [];
  // Khi đã hiện banner cảnh báo lặp món, ẩn dòng lý do lặp trùng nội dung ở danh sách bên dưới
  const reasons = meta.variety_ok === false
    ? rawReasons.filter((r) => !/món chính bị lặp/i.test(String(r)))
    : rawReasons;

  return (
    <div className="mt-3 space-y-2 rounded-lg border border-rule-2 bg-paper-3 p-3 text-sm text-ink-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
          <Sparkles size={15} className="text-accent-strong" aria-hidden="true" />
          {tr('Cá nhân hóa lộ trình')}
        </span>
        {meta.fallback_used && (
          <span className="rounded-full bg-paper-2 px-2.5 py-0.5 text-xs font-medium text-ink-2">
            {tr('Thực đơn dự phòng an toàn')}
          </span>
        )}
      </div>

      <div className="flex flex-wrap gap-2 text-xs">
        {Number(meta.preference_target) > 0 && (
          <span className="rounded-full bg-accent-soft px-2.5 py-1 font-medium text-accent-strong">
            {meta.preference_meal_hits}/{totalMeals} {tr('bữa có món bạn thích')}
          </span>
        )}
        {Number(meta.exercise_pref_hits) > 0 && (
          <span className="rounded-full bg-paper-2 px-2.5 py-1 font-medium text-ink-2">
            {meta.exercise_pref_hits}/{daysCount} {tr('ngày tập theo sở thích')}
          </span>
        )}
        {Number(meta.dislike_violations_fixed) > 0 && (
          <span className="rounded-full bg-info-soft px-2.5 py-1 font-medium text-info">
            {tr('Đã đổi')} {meta.dislike_violations_fixed} {tr('món thuộc nhóm Không ăn')}
          </span>
        )}
      </div>

      {meta.variety_ok === false && (
        <div className="space-y-1 text-xs font-medium text-warning-strong">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5">
              <AlertTriangle size={14} className="shrink-0" aria-hidden="true" />
              {tr('Có')} {dupMains.length || 1} {tr('món chính lặp trong chu kỳ 7 ngày để ưu tiên an toàn dinh dưỡng.')}
            </span>
            {dupMains.length > 0 && (
              <button
                type="button"
                onClick={() => setShowDupList((v) => !v)}
                className="inline-flex items-center gap-1 underline underline-offset-2 hover:opacity-80"
                aria-expanded={showDupList}
              >
                <ChevronDown size={13} className={showDupList ? 'rotate-180 transition-transform' : 'transition-transform'} />
                {showDupList ? tr('Thu gọn') : tr('Xem danh sách')}
              </button>
            )}
          </div>
          {showDupList && dupMains.length > 0 && (
            <p className="pl-5 text-xs font-normal text-ink-2">
              {dupMains.join(', ')}
            </p>
          )}
        </div>
      )}

      {reasons.length > 0 && (
        <ul className="space-y-1 pt-0.5 text-xs text-ink-2">
          {reasons.map((reason, idx) => (
            <li key={idx} className="flex items-start gap-1.5">
              <Info size={13} className="mt-0.5 shrink-0 text-info" aria-hidden="true" />
              <span>{reason}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
