import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { localizeFoodName, localizePlanText, localizePlanWarning } from '../lib/planText.js';
import { Btn } from './ui.jsx';

// Bỏ bớt thành phần nhưng vẫn giữ món (ví dụ hamburger bỏ phô mai).
export default function PlanIngredientRemove({ planId, date, slot, onApplied, onAnalyze }) {
  const { lang } = usePageTranslation();
  const t = (vi, en, zh) => (lang === 'en' ? en : lang === 'zh' ? zh : vi);
  const [data, setData] = useState(null);
  const [removed, setRemoved] = useState([]);
  const [scope, setScope] = useState('DAY');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let live = true;
    api.planMealIngredients(planId, date, slot)
      .then((result) => { if (live) setData(result); })
      .catch((failure) => { if (live) setError(failure.message); });
    return () => { live = false; };
  }, [planId, date, slot]);

  async function save() {
    setBusy(true); setError('');
    try {
      onApplied(await api.removePlanMealIngredients(planId, date, slot, { current_token: data.current_token, removed, scope }));
    } catch (failure) { setError(localizePlanWarning(failure.message, lang)); }
    finally { setBusy(false); }
  }

  if (!data) return error ? <p role="alert" className="text-sm text-danger">{error}</p> : <p role="status" className="text-sm">{t('Đang tải thành phần…', 'Loading ingredients…', '正在加载食材…')}</p>;
  const analyzeButton = (
    <Btn onClick={() => onAnalyze(data.current.name)}>{t('Nhờ AI tách thành phần', 'Ask AI to list ingredients', '让 AI 列出食材')}</Btn>
  );
  if (data.items.length < 2) {
    return (
      <div className="space-y-2 text-sm">
        <p>{t('Món này chưa có danh sách thành phần.', 'This meal has no ingredient list yet.', '该餐暂无食材清单。')}</p>
        {analyzeButton}
      </div>
    );
  }
  return (
    <div className="space-y-3 text-sm">
      <p className="font-semibold">{localizeFoodName(data.current.name, lang)} · {Math.round(data.current.kcal)} kcal</p>
      <fieldset className="space-y-1">
        <legend className="mb-1 text-xs text-ink-2">{t('Đánh dấu thành phần bạn không muốn ăn', 'Tick the ingredients to leave out', '勾选要去掉的食材')}</legend>
        {data.items.map((item) => (
          <label key={item.index} className="flex min-h-11 items-center gap-2 rounded-md border border-rule-2 px-3">
            <input type="checkbox" checked={removed.includes(item.index)} disabled={busy}
              onChange={() => setRemoved((list) => list.includes(item.index) ? list.filter((i) => i !== item.index) : [...list, item.index])} />
            <span className={`flex-1 ${removed.includes(item.index) ? 'text-muted line-through' : ''}`}>{localizePlanText(item.label, lang)}</span>
            <span className="text-xs text-ink-2">{item.kcal == null ? '—' : `${Math.round(item.kcal)} kcal`}</span>
          </label>
        ))}
      </fieldset>
      <fieldset className="space-y-1">
        <label className="flex items-center gap-2"><input type="radio" name="remove-scope" checked={scope === 'DAY'} onChange={() => setScope('DAY')} />{t('Chỉ ngày này', 'This day only', '仅这一天')}</label>
        <label className="flex items-center gap-2"><input type="radio" name="remove-scope" checked={scope === 'ALL'} onChange={() => setScope('ALL')} />{t('Mọi ngày có món này (từ hôm nay)', 'Every day with this meal (from today)', '今天起所有含此餐的日期')}</label>
      </fieldset>
      {error && <p role="alert" className="rounded-md bg-danger-soft p-3 text-danger">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <Btn variant="primary" disabled={busy || !removed.length || removed.length >= data.items.length} onClick={save}>{t('Bỏ thành phần đã chọn', 'Remove selected', '去掉所选食材')}</Btn>
        {analyzeButton}
      </div>
    </div>
  );
}
