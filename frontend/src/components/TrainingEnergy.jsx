import SourceButton from './SourceButton.jsx';
import SourceDisclosure from './SourceDisclosure.jsx';

export default function TrainingEnergy({ energy }) {
  if (!energy) return null;
  const review = energy.status === 'EXPERT_REVIEW_REQUIRED';
  const retained = energy.status === 'DIRECTIVE_RETAINED';
  const missing = energy.status === 'MISSING_PROFILE';
  return <section aria-label="Nhu cầu năng lượng theo lịch tập" className={`space-y-2 rounded-lg border border-rule-2 p-4 text-sm ${review || missing ? 'bg-warning-soft' : 'bg-accent-soft'}`}>
    <h3 className="font-semibold text-ink">{missing ? 'Chưa đủ dữ liệu tính năng lượng' : review ? 'Mức cần nạp cần Expert duyệt' : retained ? 'Mức cần nạp theo chỉ định đang áp dụng' : 'Nhu cầu đã tính theo lịch đang áp dụng'}</h3>
    {!missing && <p className="font-semibold text-ink">{energy.previous_target} → {energy.applied_target} kcal/ngày {review && `(đề xuất ${energy.proposed_target} kcal/ngày)`}</p>}
    <p className="text-ink-2">{energy.message}</p>
    {!missing && !review && !retained && <p className="text-xs text-ink-2">Điều chỉnh so với mức nền: {energy.delta_kcal > 0 ? '+' : ''}{energy.delta_kcal} kcal/ngày. Phân bổ bình quân theo tuần, không cộng toàn bộ kcal buổi tập vào mức còn cần nạp.</p>}
    {energy.meal_effective_from && <p className="text-xs text-ink-2">Khẩu phần mới áp dụng từ {energy.meal_effective_from}. Những ngày đã ghi món và lượng đã ăn trong Nhật ký được giữ nguyên.</p>}
    <SourceDisclosure><div className="flex flex-wrap gap-3"><SourceButton sourceId="pa-weight-health" label="Năng lượng và vận động" /><SourceButton sourceId="pa-who" label="Nguồn vận động" /></div></SourceDisclosure>
  </section>;
}
