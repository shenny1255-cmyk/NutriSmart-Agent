import { usePageTranslation } from '../lib/pageTranslations.js';
import { useState } from 'react';
import { BookOpen, Calculator, ExternalLink } from 'lucide-react';
import { Btn, Modal } from './ui.jsx';
import {
  ACTIVITY_LEVELS,
  GOAL_ADJUSTMENTS,
  TDEE_REFERENCES,
  calculateBmr,
  findActivityLevel,
} from '../lib/activityLevels.js';

/** Nút mở Modal giải thích công thức TDEE, 5 mức độ vận động và nguồn bài báo khoa học. */
export default function TdeeReferenceModal({
  gender,
  age,
  heightCm,
  weightKg,
  activityLevel,
  goal = 'MAINTAIN',
  tdee = null,
}) {
  const { tr, lang, locale, trf } = usePageTranslation();
  const [open, setOpen] = useState(false);

  const levelInfo = findActivityLevel(activityLevel);
  const goalInfo = GOAL_ADJUSTMENTS[goal] || GOAL_ADJUSTMENTS.MAINTAIN;
  const bmr = calculateBmr({
    gender,
    age,
    height_cm: heightCm,
    weight_kg: weightKg,
  });
  const safetyFloor = gender === 'MALE' ? 1500 : 1200;
  const computedTarget = tdee ? Math.max(tdee + goalInfo.delta, safetyFloor) : null;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1 rounded-sm border border-rule-2 bg-paper px-2.5 py-1.5 text-xs font-semibold text-accent-strong transition-colors hover:bg-accent-soft"
      >
        <BookOpen size={13} aria-hidden="true" />
        {tr('Công thức & nguồn khoa học')}
      </button>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        icon={<Calculator size={18} />}
        title={tr("Cách tính TDEE & Nguồn dữ liệu khoa học")}
        footer={
          <Btn variant="primary" size="md" onClick={() => setOpen(false)}>
            {tr("Đã hiểu")}
          </Btn>
        }
      >
        <div className="space-y-4 text-sm text-ink-2">
          {/* Phép tính minh họa theo chỉ số hiện tại */}
          <div className="space-y-1.5 rounded-sm bg-paper-3 p-3 text-xs">
            <p className="font-semibold text-ink">{tr("1. Công thức áp dụng cho hồ sơ của bạn (Mifflin-St Jeor):")}</p>
            <p>
              • <b>BMR</b> = 10 × {tr('cân nặng')} + 6.25 × {tr('chiều cao')} - 5 × {tr('tuổi')}{' '}
              {gender === 'MALE' ? tr('+ 5 (Nam)') : gender === 'FEMALE' ? tr('- 161 (Nữ)') : tr('- 78 (Khác)')}
              {bmr ? ` ≈ ${bmr} ${tr('kcal/ngày')}` : ''}
            </p>
            <p>
              • <b>TDEE</b> = BMR × {tr('hệ số vận động')} (<b>{tr(levelInfo.name)}</b>: ×{levelInfo.multiplier})
              {tdee ? ` ≈ ${tdee} ${tr('kcal/ngày')}` : ''}
            </p>
            <p>
              • <b>{tr('Mục tiêu calo')} ({tr(goalInfo.label)}):</b> TDEE {goalInfo.delta >= 0 ? `+ ${goalInfo.delta}` : `- ${Math.abs(goalInfo.delta)}`} kcal ({tr(goalInfo.note)}), {tr('không thấp hơn sàn an toàn')} {safetyFloor} {tr('kcal/ngày')}
              {computedTarget ? ` → ≈ ${computedTarget} ${tr('kcal/ngày')}` : ''}.
            </p>
          </div>

          {/* Bảng 5 mức vận động */}
          <div className="space-y-1.5">
            <p className="text-xs font-semibold text-ink">{tr("2. Bảng 5 mức độ vận động (hệ số PAL):")}</p>
            <div className="space-y-1.5">
              {ACTIVITY_LEVELS.map((lv) => {
                const isCurrent = lv.value === levelInfo.value;
                return (
                  <div
                    key={lv.value}
                    className={`rounded-sm border p-2 text-xs ${
                      isCurrent ? 'border-accent-strong bg-accent-soft/60 text-ink' : 'border-rule-2 bg-paper'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 font-semibold">
                      <span>{lv.value}. {tr(lv.name)}</span>
                      <span className="font-mono text-accent-strong">×{lv.multiplier}</span>
                    </div>
                    <p className="mt-0.5 text-ink-2">{tr(lv.shortDesc)}</p>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Nguồn bài báo khoa học */}
          <div className="space-y-1.5">
            <p className="text-xs font-semibold text-ink">{tr('3. Nguồn bài báo & chuẩn y khoa tham chiếu:')}</p>
            <ul className="space-y-2 text-xs">
              {TDEE_REFERENCES.map((ref) => (
                <li key={ref.id} className="rounded-sm bg-paper-3 p-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold text-ink">{tr(ref.title)}</span>
                    {ref.url && (
                      <a
                        href={ref.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex shrink-0 items-center gap-1 font-semibold text-accent-strong underline underline-offset-2"
                      >
                        {tr("Bài báo")} <ExternalLink size={11} aria-hidden="true" />
                      </a>
                    )}
                  </div>
                  <p className="text-[11px] text-muted">{tr(ref.journal)}</p>
                  <p className="mt-0.5 text-ink-2">{tr(ref.note)}</p>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </Modal>
    </>
  );
}
