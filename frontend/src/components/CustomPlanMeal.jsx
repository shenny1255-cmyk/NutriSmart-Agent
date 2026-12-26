import { useState } from 'react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { localizeFoodName, localizePlanWarning } from '../lib/planText.js';
import { Btn } from './ui.jsx';
import WarningList from './WarningList.jsx';

export default function CustomPlanMeal({ planId, date, slot, onApplied, initialName = '', analyzeMeal, saveMeal, saveLabel }) {
  const { lang } = usePageTranslation();
  const i = lang === 'en' ? 1 : lang === 'zh' ? 2 : 0;
  const t = (...values) => values[i];
  const [name, setName] = useState(initialName);
  const [analysis, setAnalysis] = useState(null);
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function analyze() {
    setBusy(true); setError(''); setAnalysis(null);
    try {
      const result = await (analyzeMeal ? analyzeMeal(name.trim()) : api.analyzeCustomPlanMeal(planId, date, slot, name.trim()));
      setAnalysis(result); setItems(result.components);
    } catch (failure) {
      setError(failure.status === 404
        ? t('Tính năng phân tích món tạm thời chưa khả dụng. Vui lòng thử lại sau.', 'Meal analysis is temporarily unavailable. Please try again later.', '餐食分析功能暂时不可用，请稍后重试。')
        : failure.message);
    } finally { setBusy(false); }
  }
  async function save() {
    setBusy(true); setError('');
    try {
      const body = { analysis_token: analysis.analysis_token, grams: items.map((item) => (item.removed ? 0 : item.grams)) };
      const result = await (saveMeal ? saveMeal(body) : api.saveCustomPlanMeal(planId, date, slot, body));
      onApplied(result);
    } catch (failure) { setError(localizePlanWarning(failure.message, lang)); }
    finally { setBusy(false); }
  }
  const kept = items.filter((c) => !c.removed);
  const total = (key) => kept.some(c => c.per_100g[key] == null) ? '—' : kept.reduce((sum, c) => sum + c.per_100g[key] * c.grams / 100, 0).toFixed(1);
  // Tỉ lệ hợp lý: mỗi thành phần tối đa ~2x tổng AI ước lượng của cả món (vd mì ý ~450g thì sợi mì không vượt ~900g).
  const aiTotal = items.reduce((sum, c) => sum + (Number(c.ai_grams) || 0), 0);
  const ref = aiTotal > 0 ? Math.max(aiTotal, 400) : 0;
  const itemMax = ref > 0 ? Math.min(3000, Math.round(ref * 2)) : 3000;
  const keptSum = kept.reduce((s, c) => s + Number(c.grams), 0);
  const over = ref > 0 && (kept.some((c) => Number(c.grams) > itemMax) || keptSum > ref * 3);
  // Cảnh báo ĐỎ (dị ứng) chặn lưu; cảnh báo CAM (bệnh nền) chỉ nhắc, vẫn cho lưu.
  const blocked = (analysis?.warnings || []).some((w) => w.level === 'DANGER');
  const sourceLabel = (src) => ({
    'Kho dữ liệu': t('Nguồn: kho dữ liệu món ăn', 'Source: food database', '来源：食物数据库'),
    'Bảng thành phần thực phẩm': t('Nguồn: Bảng thành phần thực phẩm', 'Source: food composition table', '来源：食物成分表'),
    'AI ước tính': t('Nguồn: AI ước tính thành phần', 'Source: AI-estimated ingredients', '来源：AI 估算食材'),
  })[src] || '';
  return (
    <section className="space-y-3">
      <label className="block text-sm font-bold">
        {t('Món bạn muốn ăn', 'Meal you want to eat', '您想吃的餐食')}
        <textarea value={name} disabled={busy} maxLength={500} rows={2}
          onChange={(event) => { setName(event.target.value); setAnalysis(null); setItems([]); }}
          className="mt-2 w-full rounded-md border border-rule-2 bg-paper p-3 font-normal" />
      </label>
      <Btn disabled={busy || name.trim().length < 3} onClick={analyze}>
        {busy ? t('Đang xử lý…', 'Processing…', '处理中…') : t('AI phân tích thành phần', 'Analyze ingredients with AI', 'AI 分析食材')}
      </Btn>
      {error && <p role="alert" className="rounded-md bg-danger-soft p-3 text-sm text-danger">{error}</p>}
      {analysis && (
        <>
          {analysis.warnings?.length > 0 && <WarningList warnings={analysis.warnings} />}
          {analysis.source && (
            <p className="text-xs font-semibold text-ink-2">
              {analysis.matched_name && analysis.matched_name.trim().toLowerCase() !== name.trim().toLowerCase()
                ? `${t('Khớp món:', 'Matched:', '匹配：')} ${analysis.matched_name} · ${sourceLabel(analysis.source)}`
                : sourceLabel(analysis.source)}
            </p>
          )}
          <p className="text-xs text-ink-2">{t('Kiểm tra thành phần rồi kéo thanh để chỉnh gram.', 'Review the ingredients and adjust the gram sliders.', '核对食材并拖动滑块调整克数。')}</p>
          {items.map((item, index) => (
            <div key={index} className={`rounded-md bg-paper-3 p-3 text-sm ${item.removed ? 'opacity-60' : ''}`}>
              <span className="flex justify-between gap-2"><span className={item.removed ? 'line-through' : ''}>{localizeFoodName(item.name, lang)}</span><strong>{item.removed ? 0 : item.grams} g</strong></span>
              <input type="range" min="1" max={itemMax} step="1" value={Math.min(item.grams, itemMax)} disabled={busy || item.removed}
                aria-label={`${item.name} (g)`}
                className="mt-2 w-full accent-green-700"
                onChange={(event) => setItems(items.map((c, n) => n === index ? { ...c, grams: Number(event.target.value) } : c))} />
              <span className="text-xs text-ink-2">{item.source === 'FCT'
                ? t('Bảng thành phần thực phẩm', 'Food composition table', '食物成分表')
                : t('AI ước tính', 'AI estimate', 'AI 估算')}</span>
              <button type="button" disabled={busy} className="ml-3 min-h-9 text-xs font-semibold text-accent-strong underline"
                onClick={() => setItems(items.map((c, n) => n === index ? { ...c, removed: !c.removed } : c))}>
                {item.removed ? t('Thêm lại', 'Add back', '恢复') : t('Bỏ thành phần', 'Leave out', '去掉')}
              </button>
            </div>
          ))}
          <p className="rounded-md bg-accent-soft p-3 text-sm font-bold">
            {total('energy_kcal')} kcal · Protein {total('protein_g')} g · Carb {total('carb_g')} g · {t('Chất béo', 'Fat', '脂肪')} {total('fat_g')} g · {t('Chất xơ', 'Fiber', '膳食纤维')} {total('fiber_g')} g
          </p>
          {blocked && (
            <p className="text-xs font-semibold text-danger">{t('Món có cảnh báo đỏ (dị ứng) nên không thể lưu. Hãy chọn món khác.', 'This meal has a red (allergy) warning and cannot be saved. Choose another meal.', '该餐食有红色（过敏）警告，无法保存。请另选。')}</p>
          )}
          {over && (
            <p className="text-xs font-semibold text-warning-strong">{t(
              `Khối lượng thành phần chưa hợp lý so với cả món (ước lượng ~${Math.round(aiTotal)}g). Mỗi thành phần nên dưới ~${itemMax}g.`,
              `Ingredient weights look disproportionate for this dish (≈${Math.round(aiTotal)}g). Keep each under ~${itemMax}g.`,
              `食材克数与整道菜（约${Math.round(aiTotal)}克）不成比例。每种请控制在约${itemMax}克以内。`)}</p>
          )}
          <Btn variant="primary" disabled={busy || !kept.length || blocked || over} onClick={save}>{saveLabel || t('Xác nhận thay món', 'Confirm meal replacement', '确认替换餐食')}</Btn>
        </>
      )}
    </section>
  );
}
