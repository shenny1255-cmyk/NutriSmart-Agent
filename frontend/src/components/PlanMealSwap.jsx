import { useEffect, useState } from 'react';
import { UtensilsCrossed } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { localizeFoodName, localizePlanWarning } from '../lib/planText.js';
import { Btn, Modal } from './ui.jsx';
import CustomPlanMeal from './CustomPlanMeal.jsx';
import PlanIngredientRemove from './PlanIngredientRemove.jsx';
import phoPhoto from '../assets/sample_pho.jpg';
import chickenPhoto from '../assets/sample_chicken_rice.jpg';
import saladPhoto from '../assets/sample_salad.jpg';

function searchKey(value) {
  return String(value || '').toLocaleLowerCase('vi').normalize('NFD')
    .replace(/\p{Diacritic}/gu, '').replace(/đ/g, 'd').trim();
}

export function PlanMealImage({ name }) {
  const key = searchKey(name);
  const src = key.startsWith('pho ga') ? phoPhoto
    : key.startsWith('com ga rau cu') ? chickenPhoto
    : key.startsWith('salad ga') ? saladPhoto : null;
  return src ? <img src={src} alt="" title="Ảnh minh họa" className="h-10 w-12 shrink-0 rounded-md object-cover" /> : null;
}

export function PlanMealNutrition({ meal }) {
  const { tr, locale } = usePageTranslation();
  const values = [
    ['Protein', 'protein_g'], ['Carb', 'carb_g'], ['Chất béo', 'fat_g'], ['Chất xơ', 'fiber_g'],
  ];
  const format = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
  const hasValues = values.some(([, field]) => meal?.nutrition?.[field] != null);
  return (
    <span className="mt-1 flex flex-wrap gap-x-2 gap-y-1 text-xs text-ink-2">
      {values.map(([label, field]) => (
        <span key={field}>{tr(label)} {meal?.nutrition?.[field] == null ? '—' : `${format.format(meal.nutrition[field])} g`}{meal?.nutrition_partial?.includes(field) ? ' *' : ''}</span>
      ))}
      <span>· {tr(hasValues ? 'Ước tính từ bảng thành phần thực phẩm' : 'Chưa đủ dữ liệu dinh dưỡng')}</span>
      {!!meal?.nutrition_partial?.length && <span>{tr('* Chỉ tính các thành phần tra được')}</span>}
    </span>
  );
}

export default function PlanMealSwap({ planId, date, slot, onClose, onApplied }) {
  const { tr, locale, lang } = usePageTranslation();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [mode, setMode] = useState('recommended');
  const [query, setQuery] = useState('');
  const [choice, setChoice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [scope, setScope] = useState('DAY');
  const [customName, setCustomName] = useState('');
  const listing = mode === 'recommended' || mode === 'manual';

  useEffect(() => {
    let live = true;
    api.planMealAlternatives(planId, date, slot)
      .then((result) => { if (live) setData(result); })
      .catch((failure) => { if (live) setError(failure.message); });
    return () => { live = false; };
  }, [planId, date, slot, attempt]);

  async function confirm() {
    if (busy || !choice || choice.reason) return;
    setBusy(true);
    setError('');
    try {
      const update = await api.replacePlanMeal(planId, date, slot, {
        source_index: choice.source_index, current_token: data.current_token, candidate_token: choice.token, scope,
      });
      onApplied(update);
    } catch (failure) {
      setChoice(null);
      setData(null);
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const choices = mode === 'recommended'
    ? data?.choices.filter((item) => !item.reason).slice(0, 3)
    : data?.choices.filter((item) => [item.meal.name, localizeFoodName(item.meal.name, lang)]
      .some((name) => searchKey(name).includes(searchKey(query))));
  const kcal = (value) => `${new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(value)} kcal`;

  return (
    <Modal open onClose={() => { if (!busy) onClose(); }} icon={<UtensilsCrossed size={18} />} title={tr('Đổi món')}
      footer={listing && choice && !choice.reason ? (
        <div className="flex flex-wrap justify-end gap-2">
          <Btn disabled={busy} onClick={() => setChoice(null)}>{tr('Chọn món khác')}</Btn>
          <Btn disabled={busy} variant="primary" onClick={confirm}>{tr('Xác nhận đổi món')}</Btn>
        </div>
      ) : null}
    >
      <div className="flex flex-wrap gap-2" role="group">
        <Btn aria-pressed={listing} onClick={() => setMode('recommended')}>{lang === 'en' ? 'From library' : lang === 'zh' ? '从食谱库选择' : 'Đề xuất từ kho'}</Btn>
        <Btn aria-pressed={mode === 'custom'} onClick={() => setMode('custom')}>{lang === 'en' ? 'Enter your meal' : lang === 'zh' ? '自行输入餐食' : 'Tự nhập món'}</Btn>
        <Btn aria-pressed={mode === 'remove'} onClick={() => setMode('remove')}>{lang === 'en' ? 'Remove ingredients' : lang === 'zh' ? '去掉食材' : 'Bỏ thành phần'}</Btn>
      </div>
      {mode === 'custom' && <CustomPlanMeal planId={planId} date={date} slot={slot} onApplied={onApplied} initialName={customName} />}
      {mode === 'remove' && <PlanIngredientRemove planId={planId} date={date} slot={slot} onApplied={onApplied}
        onAnalyze={(name) => { setCustomName(name.slice(0, 500)); setMode('custom'); }} />}
      {listing && error && (
        <div role="alert" className="space-y-2 rounded-md bg-danger-soft p-3 text-sm text-danger">
          <p>{error === 'Not Found'
            ? (lang === 'en' ? 'Meal options are temporarily unavailable. Please try again later.' : lang === 'zh' ? '餐食选项暂时不可用，请稍后重试。' : 'Chưa thể tải danh sách món gợi ý. Vui lòng thử lại sau.')
            : localizePlanWarning(tr(error), lang)}</p>
          <Btn onClick={() => { setError(''); setAttempt((n) => n + 1); }}>{tr('Tải lại danh sách món')}</Btn>
        </div>
      )}
      {listing && !data && !error && <p role="status" className="text-sm">{tr('Đang kiểm tra món phù hợp…')}</p>}
      {listing && data && (
        <>
          <div className="space-y-1 rounded-md bg-paper-3 p-3 text-sm">
            <p className="text-xs font-semibold text-ink-2">{tr('Món hiện tại')}</p>
            <p className="font-semibold">{localizeFoodName(data.current.name, lang)} · {kcal(data.current.kcal)}</p>
            <PlanMealNutrition meal={data.current} />
          </div>
          {choice ? (
            <div className={`space-y-2 rounded-md p-3 text-sm ${choice.reason ? 'bg-danger-soft text-danger' : 'bg-accent-soft'}`}>
              <p className="font-bold">{choice.reason ? tr('Món không hợp lệ') : tr('Món thay thế')}</p>
              <p>{localizeFoodName(choice.meal.name, lang)} · {kcal(choice.meal.kcal)}</p>
              {choice.reason ? (
                <>
                  <p role="alert">{localizePlanWarning(tr(choice.reason), lang)}</p>
                  <Btn onClick={() => setChoice(null)}>{tr('Chọn món khác')}</Btn>
                </>
              ) : (
                <>
                  <PlanMealNutrition meal={choice.meal} />
                  <p>{tr('Tổng năng lượng trong ngày')}: {kcal(data.day_kcal)} → {kcal(data.day_kcal - Number(data.current.kcal) + Number(choice.meal.kcal))}</p>
                  <fieldset className="space-y-1 border-t border-rule-2 pt-2">
                    <legend className="text-xs font-semibold text-ink-2">{tr('Món này có thể lặp lại ở nhiều ngày. Bạn muốn áp dụng thế nào?')}</legend>
                    <label className="flex items-center gap-2"><input type="radio" name="swap-scope" checked={scope === 'DAY'} onChange={() => setScope('DAY')} />{tr('Chỉ đổi riêng ngày này')}</label>
                    <label className="flex items-center gap-2"><input type="radio" name="swap-scope" checked={scope === 'ALL'} onChange={() => setScope('ALL')} />{tr('Áp dụng cho tất cả các ngày có món này (từ hôm nay)')}</label>
                  </fieldset>
                </>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <Btn aria-pressed={mode === 'recommended'} variant={mode === 'recommended' ? 'primary' : 'subtle'} onClick={() => setMode('recommended')}>{tr('Món được đề xuất')}</Btn>
                <Btn aria-pressed={mode === 'manual'} variant={mode === 'manual' ? 'primary' : 'subtle'} onClick={() => setMode('manual')}>{tr('Tự chọn món')}</Btn>
              </div>
              <p className="text-xs text-ink-2">{tr('Chọn từ các món của cùng bữa trong lộ trình hiện tại.')}</p>
              {mode === 'manual' && (
                <input type="search" value={query} onChange={(event) => setQuery(event.target.value)}
                  aria-label={tr('Tìm món')} placeholder={tr('Tìm món')} className="w-full rounded-md border border-rule-2 bg-paper px-3 py-2 text-sm" />
              )}
              {!choices?.length && <p className="text-sm text-ink-2">{tr('Không tìm thấy món thay thế phù hợp.')}</p>}
              <ul className="max-h-64 space-y-2 overflow-y-auto">
                {choices?.map((item) => (
                  <li key={`${item.source_index}:${item.token}`}>
                    <button type="button" onClick={() => setChoice(item)} className="flex w-full items-start gap-2 rounded-md border border-rule-2 p-3 text-left text-sm hover:bg-paper-3">
                      <PlanMealImage name={item.meal.name} />
                      <span>
                        {item.library && <span className="block text-xs font-semibold text-accent-strong">{lang === 'en' ? 'Your food library' : lang === 'zh' ? '您的食物库' : 'Món bạn đã thêm'}</span>}
                        <span className="block font-bold">{localizeFoodName(item.meal.name, lang)} · {kcal(item.meal.kcal)}</span>
                        {item.reason ? <span className="text-xs text-danger">{tr('Món không hợp lệ')} · {tr('Xem lý do')}</span> : <PlanMealNutrition meal={item.meal} />}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </Modal>
  );
}
