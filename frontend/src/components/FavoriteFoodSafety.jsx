import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { FOOD_PREFERENCE_LABELS } from '../lib/foodPreferences.js';
import { usePageTranslation } from '../lib/pageTranslations.js';

const copy = {
  vi: { title: 'Lưu ý về món ăn yêu thích', allergy: 'Dị ứng', condition: 'Bệnh nền',
    direct: 'Không ưu tiên mục này khi tạo lộ trình.', partial: 'Một số món trong nhóm cần được kiểm tra.',
    alternative: 'HealthyRoute sẽ đề xuất những món ăn phù hợp hơn với hồ sơ sức khỏe của bạn.',
    loading: 'Đang tải quy tắc kiểm tra sở thích…', unavailable: 'Chưa thể kiểm tra sở thích lúc này. Hệ thống vẫn kiểm tra an toàn khi tạo lộ trình.',
    unknown: 'Một số bệnh nền hoặc dị ứng chưa có quy tắc nhận diện đầy đủ. Hãy kiểm tra thành phần và tham khảo chuyên viên.',
    examples: 'Ví dụ' },
  en: { title: 'Favorite food safety notice', allergy: 'Allergy', condition: 'Health condition',
    direct: 'This preference will not be prioritized in your plan.', partial: 'Some dishes in this group require review.',
    alternative: 'HealthyRoute will suggest meals that better match your health profile.',
    loading: 'Loading preference safety rules…', unavailable: 'Preference checks are unavailable. Plan generation still applies safety checks.',
    unknown: 'Some conditions or allergies are not fully covered by the rules. Check ingredients and consult a professional.', examples: 'Examples' },
  zh: { title: '喜爱食物安全提示', allergy: '过敏', condition: '基础疾病',
    direct: '制定计划时不会优先推荐此项。', partial: '此类食物中的部分菜品需要检查。',
    alternative: 'HealthyRoute 将推荐更符合您健康档案的食物。',
    loading: '正在加载食物偏好安全规则…', unavailable: '暂时无法检查偏好，生成计划时仍会执行安全检查。',
    unknown: '部分疾病或过敏尚未被规则充分覆盖，请核实配料并咨询专业人士。', examples: '例如' },
};
const norm = x => String(x || '').normalize('NFC').trim().toLowerCase();
const esc = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const words = (s, p) => p && new RegExp('(?:^|[^\\p{L}\\p{N}_])' + esc(p) + '(?=$|[^\\p{L}\\p{N}_])', 'u').test(s);
function resolve(name, kind, rules) {
  const n = norm(name), group = rules.filter(r => r.kind === kind);
  if (kind === 'CONDITION') return group.find(r => r.aliases.some(a => n.includes(norm(a))));
  const exact = group.find(r => r.aliases.some(a => norm(a) === n)) || group.find(r => r.keywords.some(a => norm(a) === n));
  if (exact) return exact;
  let best, length = 0;
  for (const r of group) {
    if (r.negatives.some(a => words(n, norm(a)))) continue;
    for (const a of [...r.aliases, ...r.keywords]) if (words(n, norm(a)) && a.length > length) { best = r; length = a.length; }
  }
  return best;
}
export default function FavoriteFoodSafety({ foodPreferences = [], healthConditions = [], healthAllergens = [] }) {
  const { tr, lang } = usePageTranslation();
  const t = copy[lang] || copy.vi;
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    api.favoriteFoodRules().then(value => { if (active) setData(value); }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);
  if (!foodPreferences.length || (!healthConditions.length && !healthAllergens.length)) return null;
  if (!data) return <p role="status" className="text-xs text-muted">{failed ? t.unavailable : t.loading}</p>;
  const notices = [];
  let unknown = false;
  for (const [kind, names] of [['ALLERGEN', healthAllergens], ['CONDITION', healthConditions]]) {
    for (const name of [...new Set(names.filter(Boolean))]) {
      if (kind === 'ALLERGEN' && data.non_food_allergens.includes(norm(name))) continue;
      const rule = resolve(name, kind, data.rules);
      if (!rule) { unknown = true; continue; }
      for (const hit of rule.hits) if (foodPreferences.includes(hit.code)) notices.push({ ...hit, kind, name });
    }
  }
  if (!notices.length && !unknown) return null;
  return <div role="status" aria-live="polite" className="space-y-2 rounded-sm border border-warning-strong bg-warning-soft p-3 text-sm text-ink">
    <p className="font-semibold text-warning-strong">{t.title}</p>
    {notices.map(n => <div key={`${n.kind}:${n.name}:${n.code}`} className="rounded-sm bg-paper-2 p-2">
      <p className={n.kind === 'ALLERGEN' && n.direct ? 'font-semibold text-danger' : 'font-semibold text-warning-strong'}>{tr(FOOD_PREFERENCE_LABELS[n.code])} — {n.kind === 'ALLERGEN' ? t.allergy : t.condition}: {tr(n.name)}</p>
      <p className="text-xs text-ink-2">{n.direct ? t.direct : t.partial}</p>
      {!!n.examples.length && <p className="text-xs text-ink-2">{t.examples}: {n.examples.map(tr).join(', ')}</p>}
    </div>)}
    {!!notices.length && <p className="font-medium">{t.alternative}</p>}
    {unknown && <p className="text-xs text-ink-2">{t.unknown}</p>}
  </div>;
}
