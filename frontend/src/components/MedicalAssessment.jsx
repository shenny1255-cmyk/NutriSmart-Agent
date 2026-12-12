import { usePageTranslation } from '../lib/pageTranslations.js';
import { SUITABILITY } from '../lib/medicalAssessment.js';

export default function MedicalAssessment({ result }) {
  const { tr, locale } = usePageTranslation();
  return <article className="space-y-3 rounded-lg border border-rule-2 bg-paper-2 p-4 text-sm">
    <p className="font-bold text-ink">{tr(SUITABILITY[result.suitability] || 'Đánh giá hồ sơ')}</p>
    {result.published_at && <p className="text-xs text-muted">{tr('Expert đã xác nhận')} · {new Date(result.published_at).toLocaleString(locale)}</p>}
    {result.applies_now === false && <p className="text-warning-strong">{tr('Một số hồ sơ nguồn đã ngừng áp dụng. Đánh giá này chỉ để xem lại.')}</p>}
    {result.plan_unchanged === false && result.plan_id && <p className="text-warning-strong">{tr('Lộ trình đã thay đổi. Cần Expert đánh giá lại độ phù hợp.')}</p>}
    <div><h4 className="font-semibold">{tr('Ăn uống và nhóm cần hạn chế')}</h4><p className="whitespace-pre-wrap text-ink-2">{result.nutrition_notes}</p></div>
    <div><h4 className="font-semibold">{tr('Vận động cần lưu ý')}</h4><p className="whitespace-pre-wrap text-ink-2">{result.exercise_notes}</p></div>
    {!!result.conflicts?.length && <ul className="list-disc space-y-2 pl-5">{result.conflicts.map((item,index) => <li key={index}><strong>{item.name}</strong> · {item.date || `${tr('Ngày')} ${item.day}`}<p>{item.reason}</p></li>)}</ul>}
  </article>;
}
