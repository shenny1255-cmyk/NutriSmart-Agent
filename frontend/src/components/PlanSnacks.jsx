import { useEffect, useState } from 'react';
import { Cookie, Plus, Trash2 } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { localizeFoodName, localizePlanWarning } from '../lib/planText.js';
import { Btn, Modal } from './ui.jsx';
import CustomPlanMeal from './CustomPlanMeal.jsx';

// Bữa phụ tùy chọn của một ngày: danh sách đã ăn, chọn từ kho món hoặc tự nhập.
export default function PlanSnacks({ planId, date, editable, onChanged }) {
  const { lang } = usePageTranslation();
  const t = (vi, en, zh) => (lang === 'en' ? en : lang === 'zh' ? zh : vi);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState('library');
  const [query, setQuery] = useState('');
  const [manual, setManual] = useState({ name: '', kcal: '' });
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let live = true;
    api.planSnacks(planId, date)
      .then((result) => { if (live) { setData(result); setError(''); } })
      .catch((failure) => { if (live) setError(failure.message); });
    return () => { live = false; };
  }, [planId, date, version]);

  function refresh() {
    setOpen(false);
    setManual({ name: '', kcal: '' });
    setVersion((n) => n + 1);
    onChanged?.();
  }

  async function run(action) {
    setBusy(true); setError('');
    try { await action(); refresh(); } catch (failure) { setError(localizePlanWarning(failure.message, lang)); }
    finally { setBusy(false); }
  }

  const addFood = (foodId) => run(() => api.addMeal({ food_id: foodId, meal_type: 'SNACK', log_date: date }));
  const addManual = () => run(() => api.addMeal({
    food_name: manual.name.trim(), calories_kcal: Number(manual.kcal), meal_type: 'SNACK', log_date: date,
  }));
  const search = (value) => String(value).toLocaleLowerCase('vi').normalize('NFD').replace(/\p{Diacritic}/gu, '').replace(/đ/g, 'd');
  const suggestions = (data?.suggestions || []).filter((food) => search(food.name).includes(search(query.trim())));
  const total = (data?.logged || []).reduce((sum, row) => sum + row.kcal, 0);
  const input = 'w-full rounded-md border border-rule-2 bg-paper px-3 py-2 text-sm';

  return (
    <section className="mt-3 rounded-md border border-rule-2 p-3" aria-label={t('Bữa phụ', 'Snacks', '加餐')}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-bold">
          <Cookie size={16} className="text-accent-strong" aria-hidden="true" />
          {t('Bữa phụ · tùy chọn', 'Snacks · optional', '加餐 · 可选')} · {Math.round(total)} kcal
        </p>
        {editable && <Btn size="sm" onClick={() => setOpen(true)}><Plus size={14} />{t('Thêm món phụ', 'Add snack', '添加加餐')}</Btn>}
      </div>
      <p className="mt-1 text-xs text-muted">{t(
        'Không ăn bữa phụ vẫn tính hoàn thành ngày. Nếu bỏ bữa chính, năng lượng bữa phụ được cộng để bù.',
        'Skipping snacks never fails the day. If you skip a main meal, snack energy counts toward it.',
        '不吃加餐不影响当天完成；若跳过正餐，加餐热量可用于补足。')}</p>
      {data?.logged.length ? (
        <ul className="mt-2 space-y-1">
          {data.logged.map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-2 rounded-sm bg-paper-3 px-3 py-2 text-sm">
              <span className="min-w-0 flex-1">{localizeFoodName(row.name, lang)}</span>
              <strong>{Math.round(row.kcal)} kcal</strong>
              {editable && !row.from_plan && (
                <button type="button" disabled={busy} onClick={() => run(() => api.deleteMeal(row.id))}
                  aria-label={`${t('Xóa', 'Remove', '删除')} ${row.name}`} className="flex h-9 w-9 items-center justify-center text-danger">
                  <Trash2 size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
      ) : <p className="mt-2 text-sm text-ink-2">{t('Chưa có món phụ.', 'No snacks yet.', '还没有加餐。')}</p>}
      {!!data?.planned.length && (
        <p className="mt-2 text-xs text-ink-2">{t('Lộ trình gợi ý', 'Plan suggestion', '计划建议')}: {data.planned.map((m) => `${localizeFoodName(m.name, lang)} (${Math.round(m.kcal)} kcal)`).join('; ')}</p>
      )}
      {error && !open && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}

      <Modal open={open} onClose={() => { if (!busy) setOpen(false); }} icon={<Cookie size={18} />} title={t('Thêm món phụ', 'Add snack', '添加加餐')}>
        <div className="flex flex-wrap gap-2" role="group">
          <Btn aria-pressed={mode === 'library'} variant={mode === 'library' ? 'primary' : 'subtle'} onClick={() => setMode('library')}>{t('Chọn từ kho', 'From library', '从食物库选择')}</Btn>
          <Btn aria-pressed={mode === 'custom'} variant={mode === 'custom' ? 'primary' : 'subtle'} onClick={() => setMode('custom')}>{t('Tự nhập món', 'Enter your own', '自行输入')}</Btn>
        </div>
        {error && <p role="alert" className="rounded-md bg-danger-soft p-3 text-sm text-danger">{error}</p>}
        {mode === 'library' ? (
          <>
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} className={input}
              aria-label={t('Tìm món', 'Search', '搜索')} placeholder={t('Tìm món', 'Search', '搜索')} />
            <ul className="max-h-64 space-y-2 overflow-y-auto">
              {suggestions.map((food) => (
                <li key={food.food_id}>
                  <button type="button" disabled={busy || Boolean(food.reason)} onClick={() => addFood(food.food_id)}
                    className="w-full rounded-md border border-rule-2 p-3 text-left text-sm hover:bg-paper-3 disabled:opacity-60">
                    <span className="block font-bold">{localizeFoodName(food.name, lang)} · {Math.round(food.kcal)} kcal</span>
                    <span className="text-xs text-ink-2">{food.reason ? localizePlanWarning(food.reason, lang)
                      : [food.serving, food.mine ? t('Bạn đã thêm', 'Added by you', '您添加的') : null].filter(Boolean).join(' · ')}</span>
                  </button>
                </li>
              ))}
              {!suggestions.length && <li className="text-sm text-ink-2">{t('Không tìm thấy món.', 'Nothing found.', '未找到。')}</li>}
            </ul>
          </>
        ) : (
          <>
            <CustomPlanMeal
              analyzeMeal={(name) => api.analyzePlanSnack(planId, date, name)}
              saveMeal={(body) => api.savePlanSnack(planId, date, body)}
              onApplied={refresh}
              saveLabel={t('Thêm vào bữa phụ', 'Add to snacks', '添加到加餐')}
            />
            <div className="space-y-2 border-t border-rule-2 pt-3">
              <p className="text-sm font-bold">{t('Hoặc nhập nhanh nếu đã biết calo', 'Or enter calories directly', '或直接输入热量')}</p>
              <input value={manual.name} maxLength={200} onChange={(e) => setManual({ ...manual, name: e.target.value })} className={input} aria-label={t('Tên món', 'Name', '名称')} placeholder={t('Tên món', 'Name', '名称')} />
              <input type="number" min="1" max="5000" value={manual.kcal} onChange={(e) => setManual({ ...manual, kcal: e.target.value })} className={input} aria-label="kcal" placeholder="kcal" />
              <Btn disabled={busy || !manual.name.trim() || !(Number(manual.kcal) >= 1)} onClick={addManual}>{t('Thêm', 'Add', '添加')}</Btn>
            </div>
          </>
        )}
      </Modal>
    </section>
  );
}
