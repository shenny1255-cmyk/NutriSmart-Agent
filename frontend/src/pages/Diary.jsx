import { usePageTranslation } from '../lib/pageTranslations.js';
import { useEffect, useMemo, useRef, useState } from 'react';
import { vnClock, summaryTarget, remainingEnergy, isSyncedSteps } from '../lib/dailyOverview.js';
import { localizeFoodName } from '../lib/planText.js';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer,
} from 'recharts';
import {
  Plus, Trash2, UtensilsCrossed, Dumbbell, Scale, Target, TrendingDown, TrendingUp, Maximize2, Eye, X, Lightbulb,
} from 'lucide-react';
import StepEntry from '../components/StepEntry.jsx';
import DiaryNutrition from '../components/DiaryNutrition.jsx';
import DiaryTraining from '../components/DiaryTraining.jsx';
import MealSkipWarning from '../components/MealSkipWarning.jsx';
import { api } from '../lib/api.js';
import { isValidFoodName } from '../lib/validation.js';
import { Btn, Field, Select, Alert, Toast, useToast } from '../components/ui.jsx';

import samplePho from '../assets/sample_pho.jpg';
import sampleSalad from '../assets/sample_salad.jpg';
import sampleChickenRice from '../assets/sample_chicken_rice.jpg';
import { getCustomMealImage } from '../lib/mealImages.js';

function getFoodImage(name = '') {
  if (!name) return samplePho;
  // 1. Ưu tiên hiển thị ảnh thật người dùng đã chụp/tải lên khi quét món
  const custom = getCustomMealImage(name);
  if (custom) return custom;

  // 2. Fallback ảnh mẫu nếu là món chọn thủ công từ danh mục
  const n = (name || '').toLowerCase();
  if (n.includes('phở') || n.includes('pho') || n.includes('bún') || n.includes('hủ tiếu') || n.includes('mì') || n.includes('mi')) return samplePho;
  if (n.includes('salad') || n.includes('rau') || n.includes('gỏi') || n.includes('bơ') || n.includes('trái cây') || n.includes('hoa quả')) return sampleSalad;
  if (n.includes('cơm') || n.includes('gà') || n.includes('thịt') || n.includes('bò') || n.includes('heo') || n.includes('cá') || n.includes('trứng')) return sampleChickenRice;
  return samplePho;
}

const MEAL_TYPES = [
  ['BREAKFAST', 'Bữa sáng'],
  ['LUNCH', 'Bữa trưa'],
  ['DINNER', 'Bữa tối'],
  ['SNACK', 'Bữa phụ'],
];
const MEAL_LABEL = Object.fromEntries(MEAL_TYPES);
const SOURCE_LABEL = {
  PLAN: 'Lộ trình',
  VISION: 'Phân tích ảnh',
  MOBILE: 'Thiết bị',
  MANUAL: 'Thủ công',
  GYM: 'Luyện tập nâng cao',
};

const homNay = () => vnClock().date;

export default function Diary() {
  const { tr, lang } = usePageTranslation();
  const [ngay, setNgay] = useState(homNay());
  const [meals, setMeals] = useState([]);
  const [acts, setActs] = useState([]);
  const [weights, setWeights] = useState([]);
  const [foods, setFoods] = useState([]);
  const [exercises, setExercises] = useState([]);
  const [activePlan, setActivePlan] = useState(null);
  const [trainingDiary,setTrainingDiary]=useState(null);
  const [trainingError,setTrainingError]=useState(false);
  const [safetyRefresh,setSafetyRefresh]=useState(0);
  const [err, setErr] = useState(null);
  const [targetKcal, setTargetKcal] = useState(null);
  const [energyDate, setEnergyDate] = useState(null);
  const [mealsDate, setMealsDate] = useState(null);
  const diaryRequest = useRef(0);
  const { toast, show } = useToast();

  useEffect(() => {
    api.foods().then((res) => setFoods(Array.isArray(res) ? res : [])).catch(() => setFoods([]));
    api.exercises().then((res) => setExercises(Array.isArray(res) ? res : [])).catch(() => setExercises([]));
    api.activePlan().then((res) => setActivePlan(res)).catch(() => setActivePlan(null));
    taiCanNang();
  }, []);

  useEffect(() => {
    setMeals([]);
    setActs([]);
    taiNhatKy(ngay);
    const refresh = () => { if (!document.hidden) taiNhatKy(ngay); };
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      diaryRequest.current += 1;
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [ngay]);

  const taiNhatKy = async (d) => {
    const seq = ++diaryRequest.current;
    setEnergyDate(null);
    setMealsDate(null);
    setErr(null);
    setTrainingDiary(null);setTrainingError(false);
    // Same target as dashboard (current profile target). For old days, identify it as current.
    const today = homNay();
    const [m, a, summary, training] = await Promise.allSettled([
      api.meals(d), api.activities(d), api.dailySummary(1), api.trainingDiary(d),
    ]);
    if (seq !== diaryRequest.current) return;
    setTrainingDiary(training.status==='fulfilled'?training.value:null);
    setTrainingError(training.status!=='fulfilled');setSafetyRefresh(v=>v+1);
    const mealsOK = m.status === 'fulfilled' && Array.isArray(m.value);
    const actsOK = a.status === 'fulfilled' && Array.isArray(a.value);
    setMeals(mealsOK ? m.value : []);
    setMealsDate(mealsOK ? d : null);
    setActs(actsOK ? a.value : []);
    setTargetKcal(summary.status === 'fulfilled' ? summaryTarget(summary.value, today) : null);
    if (mealsOK && actsOK) setEnergyDate(d);
    else setErr(m.reason?.message || a.reason?.message || 'Không tải được nhật ký.');
  };

  const taiCanNang = () => {
    api.weightHistory(90).then((res) => setWeights(Array.isArray(res) ? res : [])).catch(() => setWeights([]));
  };

  const safeMeals = Array.isArray(meals) ? meals : [];
  const safeActs = Array.isArray(acts) ? acts : [];
  const tongNap = safeMeals.reduce((s, m) => s + (Number(m.calories_kcal) || 0), 0);
  const tongDot = safeActs.reduce((s, a) => s + (Number(a.calories_burned) || 0), 0);
  const energyReady = energyDate === ngay;
  const remaining = energyReady ? remainingEnergy(targetKcal, tongNap, tongDot) : null;
  const actualBurnedKcal = safeActs
    .filter((a) => a.source_type !== 'PLAN')
    .reduce((s, a) => s + (Number(a.calories_burned) || 0), 0);

  const targetExerciseKcal = (() => {
    if(trainingDiary?.training) return 0;
    const start = activePlan?.content?.schedule_version === 1 ? activePlan.start_date : (activePlan?.program?.started_at || activePlan?.start_date);
    const days = activePlan?.content?.days;
    if (!start || !Array.isArray(days) || !days.length) return 0;
    const diff = Math.round((new Date(`${ngay}T00:00:00`) - new Date(`${start}T00:00:00`)) / 86400000);
    const ex = days[((diff % days.length) + days.length) % days.length]?.exercise;
    if (ex && typeof ex === 'object') return Number(ex.calories_kcal || 0);
    const m = String(ex || '').match(/(\d+(?:[.,]\d+)?)\s*kcal/i);
    return m ? Number(m[1].replace(',', '.')) : 0;
  })();

  return (
    <div className="max-w-4xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-display text-2xl font-bold tracking-tight">{tr("Nhật ký hằng ngày")}</h1>
          <p className="mt-1 text-sm font-medium text-ink-2">{tr("Nhật ký dinh dưỡng hàng ngày (Ghi nhận thực tế nạp & tiêu hao trong ngày)")}</p>
          {lang !== 'vi' && <p className="mt-1 text-xs text-muted">{tr('Tên có dấu ≈ là máy dịch, tên gốc nằm trong ngoặc.')}</p>}
        </div>
        <label className="flex items-center gap-2 text-sm text-muted">{tr("Ngày")}{' '}<Field type="date" value={ngay} max={homNay()} onChange={(e) => setNgay(e.target.value || homNay())} />
        </label>
      </header>
      {ngay === homNay() && <StepEntry onSaved={() => {taiNhatKy(ngay); api.activePlan().then(setActivePlan).catch(()=>{});}} />}

      {err && <Alert tone="warning">{tr(err)}</Alert>}
      <MealSkipWarning refreshKey={safetyRefresh} />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <TongKet icon={Target} label={tr("Mục tiêu cần nạp")} value={energyReady ? targetKcal : null} tone="accent" />
        <TongKet icon={UtensilsCrossed} label={tr("Đã nạp")} value={energyReady ? tongNap : null} tone="accent" />
        <TongKet icon={Dumbbell} label={tr("Đã tiêu hao")} value={energyReady ? tongDot : null} tone="info" />
        <TongKet icon={Scale} label={tr(remaining != null && remaining < 0 ? "Dư thừa" : "Còn lại")} value={remaining == null ? null : Math.abs(remaining)} tone={remaining != null && remaining < 0 ? 'warning' : 'accent'} />
      </div>
      {ngay !== homNay() && <p className="text-xs text-muted">{tr("Mục tiêu kcal sử dụng mức hiện tại trong hồ sơ.")}</p>}
      <DiaryNutrition meals={mealsDate === ngay ? safeMeals : null} calories={mealsDate === ngay ? tongNap : null} today={ngay === homNay()} />

      <BuaAn
        ngay={ngay}
        meals={safeMeals}
        foods={Array.isArray(foods) ? foods : []}
        onSaved={(msg) => { taiNhatKy(ngay); show(msg); }}
        onError={(msg) => show(msg, 'danger')}
      />

      <DiaryTraining data={trainingDiary} error={trainingError} date={ngay} today={ngay===homNay()} normalExercise={(()=>{
        const start=activePlan?.content?.schedule_version===1?activePlan.start_date:(activePlan?.program?.started_at || activePlan?.start_date);
        const days=activePlan?.content?.days;
        if(!start || !days?.length || ngay<start || (activePlan.end_date && ngay>activePlan.end_date))return null;
        const index=Math.round((new Date(`${ngay}T00:00:00`)-new Date(`${start}T00:00:00`))/86400000);
        return days[index%days.length]?.exercise;
      })()} />
      <VanDong
        ngay={ngay}
        acts={safeActs}
        exercises={Array.isArray(exercises) ? exercises : []}
        actualBurnedKcal={actualBurnedKcal}
        targetExerciseKcal={targetExerciseKcal}
        onSaved={(msg) => { taiNhatKy(ngay); show(msg); }}
        onError={(msg) => show(msg, 'danger')}
      />

      <CanNang
        weights={Array.isArray(weights) ? weights : []}
        onSaved={(msg) => { taiCanNang(); show(msg); }}
        onError={(msg) => show(msg, 'danger')}
      />

      <Toast toast={toast} position="top" />
    </div>
  );
}

function TongKet({ icon: Icon, label, value, tone }) {
  const accent = tone === 'accent';
  const warning = tone === 'warning';
  return (
    <div className="flex items-center gap-3 rounded-md bg-paper-2 p-4 shadow-hairline">
      <span className={`flex h-10 w-10 items-center justify-center rounded-full ${warning ? 'bg-warning-soft text-warning-strong' : accent ? 'bg-accent-soft text-accent-strong' : 'bg-info-soft text-info'}`}>
        <Icon size={18} strokeWidth={2.2} />
      </span>
      <div>
        <p className="text-sm font-semibold uppercase tracking-wide text-ink-2">{label}</p>
        <p className="font-display text-2xl font-bold [font-variant-numeric:tabular-nums]">
          {value == null ? '—' : Math.round(value)}
          <span className="ml-1 font-body text-sm font-medium text-ink-2">kcal</span>
        </p>
      </div>
    </div>
  );
}

function KhungThe({ icon: Icon, title, subtitle, children }) {
  return (
    <section className="space-y-4 rounded-md bg-paper-2 p-5 shadow-hairline">
      <div className="flex items-center gap-2">
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
          <Icon size={17} strokeWidth={2.2} />
        </span>
        <div>
          <h2 className="font-display font-semibold">{title}</h2>
          {subtitle && <p className="text-sm font-medium text-ink-2">{subtitle}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

function DongNhatKy({ chinh, phu, tri, nguon, onOpenDetail, onDelete, dangXoa }) {
  const { tr } = usePageTranslation();
  const imgSrc = getFoodImage(chinh);
  return (
    <li className="flex items-center gap-3 rounded-sm px-3 py-2.5 transition-colors duration-short ease-out hover:bg-paper-3">
      {onOpenDetail ? (
        <button
          type="button"
          onClick={onOpenDetail}
          className="group relative h-11 w-11 shrink-0 overflow-hidden rounded-lg bg-paper-3 shadow-xs transition-transform duration-short hover:scale-105 active:scale-95"
          title={tr("Bấm để phóng to ảnh & xem dinh dưỡng chi tiết")}
        >
          <img src={imgSrc} alt={chinh} className="h-full w-full object-cover" />
          <div className="absolute inset-0 flex items-center justify-center bg-black/40 opacity-0 transition-opacity group-hover:opacity-100">
            <Eye size={14} className="text-white" />
          </div>
        </button>
      ) : null}
      <span className={`min-w-0 flex-1 ${onOpenDetail ? 'cursor-pointer' : ''}`} onClick={onOpenDetail}>
        <span className="block truncate text-sm font-semibold text-ink hover:text-accent-strong">{chinh}</span>
        <span className="flex flex-wrap items-center gap-1.5 text-sm font-medium text-ink-2">
          {phu}
          {nguon && (
            <span className="rounded-full bg-paper-3 px-2 py-0.5 font-medium text-ink-2">
              {tr(SOURCE_LABEL[nguon] || nguon)}
            </span>
          )}
        </span>
      </span>
      <span className="shrink-0 text-sm font-medium text-ink-2 [font-variant-numeric:tabular-nums]">{tri}</span>
      {onOpenDetail && (
        <Btn variant="subtle" size="sm" onClick={onOpenDetail} aria-label={tr("Xem chi tiết")}>
          <Maximize2 size={13} />
        </Btn>
      )}
      <Btn variant="danger-subtle" size="sm" onClick={onDelete} disabled={dangXoa} aria-label={tr("Xóa khỏi nhật ký")}>
        <Trash2 size={13} />
      </Btn>
    </li>
  );
}

function FoodLightboxModal({ meal, open, onClose, onSaved }) {
  const { tr, lang } = usePageTranslation();
  useEffect(() => {
    function handleKeyDown(e) {
      if (e.key === 'Escape') onClose();
    }
    if (open) window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose]);

  if (!open || !meal) return null;

  const imgSrc = getFoodImage(meal.food_name);

  return (
    <div
      className="fixed inset-0 z-modal flex items-center justify-center bg-black/75 p-4 backdrop-blur-md animate-fade-in"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        className="relative w-full max-w-md max-h-[90vh] overflow-y-auto rounded-2xl bg-paper p-0 shadow-2xl animate-modal-in border border-white/20"
      >
        <button
          type="button"
          onClick={onClose}
          className="absolute right-3 top-3 z-10 flex h-9 w-9 items-center justify-center rounded-full bg-black/60 text-white backdrop-blur-sm transition-transform hover:scale-110 active:scale-95"
          aria-label={tr("Đóng")}
        >
          <X size={18} />
        </button>

        <div className="relative aspect-video w-full overflow-hidden bg-black/10">
          <img
            src={imgSrc}
            alt={localizeFoodName(meal.food_name, lang)}
            className="h-full w-full object-cover transition-transform duration-500 hover:scale-105"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent" />
          <div className="absolute bottom-4 left-4 right-4 text-white">
            <span className="inline-block rounded-full bg-accent-strong px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider text-white shadow-sm">
              {tr(MEAL_LABEL[meal.meal_type] ?? meal.meal_type)}
            </span>
            <h3 className="mt-1 font-display text-xl font-bold text-white">{localizeFoodName(meal.food_name, lang)}</h3>
          </div>
        </div>

        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule-2 pb-3 text-xs text-muted">
            <div className="flex items-center gap-1.5">
              <span>{tr("Nguồn:")}</span>
              <span className="font-semibold text-ink-2">{tr(SOURCE_LABEL[meal.source_type] || meal.source_type || "Thủ công")}</span>
            </div>
            <div>
              <span>{tr("Khẩu phần:")}{' '}</span>
              <b className="text-ink-2">{meal.quantity}{' '}{tr("phần")}</b>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-center">
            <div className="rounded-xl bg-accent-soft/60 p-2.5 border border-accent/20">
              <span className="block text-xs font-semibold text-accent-strong uppercase">Calo</span>
              <span className="font-display text-lg font-bold text-accent-strong [font-variant-numeric:tabular-nums]">
                {Math.round(meal.calories_kcal || 0)}
              </span>
              <span className="block text-[10px] text-muted">kcal</span>
            </div>
            <div className="rounded-xl bg-paper-2 p-2.5 border border-rule-2">
              <span className="block text-xs font-medium text-muted uppercase">{tr("Đạm")}</span>
              <span className="font-display text-base font-bold text-ink [font-variant-numeric:tabular-nums]">
                {meal.protein_g != null ? `${meal.protein_g}g` : '-'}
              </span>
            </div>
            <div className="rounded-xl bg-paper-2 p-2.5 border border-rule-2">
              <span className="block text-xs font-medium text-muted uppercase">Carbs</span>
              <span className="font-display text-base font-bold text-ink [font-variant-numeric:tabular-nums]">
                {meal.carb_g != null ? `${meal.carb_g}g` : '-'}
              </span>
            </div>
            <div className="rounded-xl bg-paper-2 p-2.5 border border-rule-2">
              <span className="block text-xs font-medium text-muted uppercase">{tr("Béo")}</span>
              <span className="font-display text-base font-bold text-ink [font-variant-numeric:tabular-nums]">
                {meal.fat_g != null ? `${meal.fat_g}g` : '-'}
              </span>
            </div>
            <div className="rounded-xl bg-paper-2 p-2.5 border border-rule-2">
              <span className="block text-xs font-medium text-muted uppercase">{tr('Chất xơ')}</span>
              <span className="font-bold">{meal.fiber_g != null ? `${meal.fiber_g}g` : '—'}</span>
            </div>
          </div>

          <IngredientEditor key={meal.id} meal={meal} onSaved={onSaved} />
          <div className="flex justify-end pt-1">
            <Btn variant="primary" size="sm" onClick={onClose} className="w-full">{tr("Đóng xem ảnh")}{' '}</Btn>
          </div>
        </div>
      </div>
    </div>
  );
}

function BuaAn({ ngay, meals, foods, onSaved, onError }) {
  const { tr, lang } = usePageTranslation();
  const [foodId, setFoodId] = useState('');
  const [tenMoi, setTenMoi] = useState('');
  const [kcal, setKcal] = useState('');
  const [loai, setLoai] = useState('LUNCH');
  const [phan, setPhan] = useState('1');
  const [dangLuu, setDangLuu] = useState(false);
  const [selectedMeal, setSelectedMeal] = useState(null);

  const monMoi = foodId === '__new__';
  const monDaChon = (foods || []).find((f) => f.id === foodId);
  const tenMonHopLe = isValidFoodName(tenMoi);
  const kcalNumber = Number(kcal);
  const kcalHopLe = kcal !== '' && Number.isFinite(kcalNumber) && kcalNumber >= 1 && kcalNumber <= 5000;
  const phanNumber = Number(phan);
  const phanHopLe = phan !== '' && Number.isFinite(phanNumber) && phanNumber >= 0.5 && phanNumber <= 20;

  async function them() {
    if (!hopLe) return;
    setDangLuu(true);
    try {
      const payload = {
        meal_type: loai,
        quantity: phanNumber,
        log_date: ngay,
        ...(monMoi
          ? { food_name: tenMoi.trim(), calories_kcal: kcalNumber }
          : { food_id: foodId }),
      };
      const res = await api.addMeal(payload);
      setTenMoi(''); setKcal(''); setPhan('1');
      // Chỉ báo đã cập nhật Lộ trình khi backend xác nhận thật sự đồng bộ (bữa phụ hoặc chưa có lộ trình thì không).
      onSaved(res.plan_synced
        ? tr("Đã lưu vào Nhật ký & tự động cập nhật tiến độ bên Lộ trình!")
        : `Đã ghi ${res.food_name} (+${Math.round(res.calories_kcal)} kcal) vào Nhật ký.`);
    } catch (e) {
      if (e.planBlocked) return;
      if (e.status === 422) onError(tr("Thông tin món ăn chưa hợp lệ. Vui lòng kiểm tra tên món, kcal và số phần."));
      else onError(typeof e.detail === 'string' ? e.detail : tr("Không ghi được bữa ăn. Vui lòng thử lại."));
    } finally {
      setDangLuu(false);
    }
  }

  const hopLe = phanHopLe && (monMoi ? tenMonHopLe && kcalHopLe : !!foodId);

  return (
    <KhungThe icon={UtensilsCrossed} title={tr("Bữa ăn")} subtitle={tr("Chọn món có sẵn hoặc tự nhập món mới (bấm vào món để phóng to ảnh chi tiết)")}>
      <div className="flex flex-wrap items-start gap-2">
        <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Món ăn")}{' '}<Select value={foodId} onChange={(e) => setFoodId(e.target.value)} className="w-52">
            <option value="">{tr("- Chọn món -")}</option>
            {(foods || []).map((f) => (
              <option key={f.id} value={f.id}>{localizeFoodName(f.name, lang)} ({Math.round(f.calories_kcal)} kcal)</option>
            ))}
            <option value="__new__">{tr("+ Món khác…")}</option>
          </Select>
        </label>

        {monMoi && (
          <>
            <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Tên món")}{' '}<Field
                value={tenMoi}
                maxLength={100}
                onChange={(e) => setTenMoi(e.target.value)}
                aria-invalid={tenMoi !== '' && !tenMonHopLe}
                placeholder={tr("VD: Bánh xèo")}
                className={`w-40 ${tenMoi !== '' && !tenMonHopLe ? 'outline outline-2 outline-danger' : ''}`}
              />
              {tenMoi !== '' && !tenMonHopLe && (
                <span className="max-w-44 text-danger">{tr("Tên món từ 2-100 ký tự, không chứa emoji hoặc ký tự đặc biệt")}</span>
              )}
            </label>
            <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Kcal / phần")}{' '}<Field
                type="number" min="1" max="5000" step="1" value={kcal}
                onChange={(e) => setKcal(e.target.value)}
                aria-invalid={kcal !== '' && !kcalHopLe}
                className={`w-24 ${kcal !== '' && !kcalHopLe ? 'outline outline-2 outline-danger' : ''}`}
              />
              {kcal !== '' && !kcalHopLe && (
                <span className="max-w-32 text-danger">{tr("Nhập từ 1-5.000 kcal")}</span>
              )}
            </label>
          </>
        )}

        <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Bữa")}{' '}<Select value={loai} onChange={(e) => setLoai(e.target.value)} className="w-32">
            {MEAL_TYPES.map(([v, l]) => <option key={v} value={v}>{tr(l)}</option>)}
          </Select>
        </label>

        <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Số phần")}{' '}<Field
            type="number" min="0.5" max="20" step="0.5" value={phan}
            onChange={(e) => setPhan(e.target.value)}
            aria-invalid={!phanHopLe}
            className={`w-20 ${!phanHopLe ? 'outline outline-2 outline-danger' : ''}`}
          />
          {!phanHopLe && <span className="max-w-28 text-danger">{tr("Từ 0,5-20 phần")}</span>}
        </label>

        <Btn variant="primary" onClick={them} disabled={!hopLe || dangLuu} className="mt-5">
          <Plus size={15} />{tr("Thêm")}{' '}</Btn>
      </div>

      {monDaChon && !monMoi && (
        <p className="text-sm font-medium text-ink-2">
          {monDaChon.serving_desc ? `${monDaChon.serving_desc} · ` : ''}
          {Math.round(monDaChon.calories_kcal)}{' '}{tr("kcal/phần → tổng")}{' '}
          <b className="text-ink">{Math.round(monDaChon.calories_kcal * (Number(phan) || 1))} kcal</b>
        </p>
      )}

      {(!meals || meals.length === 0) ? (
        <p className="text-sm font-medium text-ink-2">{tr("Chưa ghi bữa nào trong ngày này.")}</p>
      ) : (
        <ul className="divide-y divide-rule-2">
          {meals.map((m) => (
            <DongNhatKy
              key={m.id}
              chinh={localizeFoodName(m.food_name, lang)}
              phu={`${tr(MEAL_LABEL[m.meal_type] ?? m.meal_type)} · ${m.quantity} ${tr("phần")}`}
              nguon={m.source_type}
              tri={`${Math.round(m.calories_kcal || 0)} kcal`}
              onOpenDetail={() => setSelectedMeal(m)}
              onDelete={async () => {
                try {
                  await api.deleteMeal(m.id);
                  onSaved(tr("Đã xóa khỏi nhật ký."));
                } catch (e) { onError(`Không xóa được: ${e.message}`); }
              }}
            />
          ))}
        </ul>
      )}

      <FoodLightboxModal
        meal={selectedMeal}
        onSaved={() => { setSelectedMeal(null); onSaved(); }}
        open={Boolean(selectedMeal)}
        onClose={() => setSelectedMeal(null)}
      />
    </KhungThe>
  );
}

function VanDong({ ngay, acts, exercises, actualBurnedKcal = 0, targetExerciseKcal = 0, onSaved, onError }) {
  const { tr, locale, lang } = usePageTranslation();
  const [exId, setExId] = useState('');
  const [customExerciseName,setCustomExerciseName]=useState('');
  const customExercise=exId==='custom';
  const customNameValid=customExerciseName.trim().length>=2 && customExerciseName.trim().length<=200 && /\p{L}/u.test(customExerciseName);
  const [phut, setPhut] = useState('30');
  const [kcal, setKcal] = useState('');
  const [dungKcalThietBi, setDungKcalThietBi] = useState(false);
  const [dangLuu, setDangLuu] = useState(false);
  const soPhut = Number(phut);
  const kcalNhap = Number(kcal);
  const phutHopLe = phut !== '' && Number.isInteger(soPhut) && soPhut >= 1 && soPhut <= 600;
  const kcalHopLe = (!customExercise && !dungKcalThietBi)
    || (kcal !== '' && Number.isFinite(kcalNhap) && kcalNhap >= 1 && kcalNhap <= 5000);

  async function them() {
    if (!exId || !phutHopLe || !kcalHopLe || (customExercise && !customNameValid)) {
      onError(tr("Vui lòng kiểm tra lại số phút và kcal vận động."));
      return;
    }
    setDangLuu(true);
    try {
      const payload = {
        ...(customExercise ? {exercise_name:customExerciseName.trim()} : {exercise_id:Number(exId)}),
        duration_min: soPhut,
        started_at: `${ngay}T12:00:00+07:00`,
        ...((customExercise || dungKcalThietBi) && kcal ? { calories_burned: kcalNhap } : {}),
      };
      const res = await api.addActivity(payload);
      setPhut('30'); setKcal(''); setDungKcalThietBi(false);
      // Báo theo kết quả đồng bộ thật từ backend (không có lộ trình đang chạy thì plan_remaining_kcal = null)
      const daGhi = `Đã ghi buổi tập (-${Math.round(res.calories_burned)} kcal)`;
      onSaved(res.plan_synced
        ? `${daGhi} & đã hoàn thành bài tập hôm nay trong Lộ trình!`
        : res.plan_remaining_kcal > 0
          ? `${daGhi}. Còn ${Math.round(res.plan_remaining_kcal)} kcal nữa để hoàn thành bài tập trong Lộ trình.`
          : `${daGhi}.`);
    } catch (e) {
      if (e.planBlocked) return;
      if (e.status === 422) onError(e.message || tr("Thông tin bài tập chưa hợp lệ. Vui lòng kiểm tra thời lượng và calo."));
      else onError(typeof e.detail === 'string' ? e.detail : tr("Không ghi được vận động. Vui lòng thử lại."));
    } finally {
      setDangLuu(false);
    }
  }

  const exChon = (exercises || []).find((e) => e.id === Number(exId));

  return (
    <KhungThe icon={Dumbbell} title={tr("Vận động & Thể thao")} subtitle={tr("Chọn bài tập để tự tính calo tiêu hao")}>
      <p className="flex items-start gap-2 rounded-md bg-accent-soft px-3 py-2 text-sm text-ink-2">
        <Lightbulb size={16} className="mt-0.5 shrink-0 text-accent-strong" aria-hidden="true" />
        <span>
          <span className="font-semibold text-ink">{tr("Mẹo:")}</span>{' '}{tr("Bạn chỉ cần chọn bài tập và số phút, hệ thống sẽ tự động tính lượng calo tiêu hao dựa trên hệ số MET và cân nặng hiện tại của bạn.")}{' '}</span>
      </p>
      <div className="flex flex-wrap items-start gap-2">
        <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Bài tập")}{' '}<Select value={exId} onChange={(e) => setExId(e.target.value)} className="w-56">
            <option value="">{tr("- Chọn bài tập -")}</option>
            {(exercises || []).map((e) => (
              <option key={e.id} value={e.id}>{localizeFoodName(e.name, lang)}</option>
            ))}
            <option value="custom">{tr('+ Bài tập khác…')}</option>
          </Select>
        </label>

        {customExercise && <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr('Tên bài tập khác')}<Field value={customExerciseName} maxLength={200} placeholder={tr('VD: Leo cầu thang tại nhà')} onChange={e=>setCustomExerciseName(e.target.value)} aria-invalid={!customNameValid} className="w-64" /></label>}

        <label className="flex flex-col gap-1 text-sm font-semibold text-ink-2">{tr("Thời lượng (phút)")}{' '}<Field
            type="number" min="1" max="600" step="5" value={phut}
            onChange={(e) => setPhut(e.target.value)}
            aria-invalid={!phutHopLe}
            className={`w-28 ${!phutHopLe ? 'outline outline-2 outline-danger' : ''}`}
          />
          {!phutHopLe && <span className="max-w-36 text-danger">{tr("Từ 1-600 phút")}</span>}
        </label>

        <div className="flex flex-col gap-1 text-sm text-ink-2">
          <label className="flex items-center gap-1.5 pt-5 font-medium">
            <input
              type="checkbox"
              checked={customExercise || dungKcalThietBi}
              onChange={(e) => setDungKcalThietBi(e.target.checked)}
              className="accent-accent-strong"
              disabled={customExercise}
            />{tr(customExercise?'Kcal thực tế · bắt buộc':'Tùy chọn: dùng kcal từ đồng hồ')}{' '}</label>
          {!customExercise && !dungKcalThietBi && (
            <span className="max-w-44 text-xs text-muted">{tr("Không bắt buộc, chỉ dùng khi có số đo từ thiết bị đeo.")}</span>
          )}
          {(customExercise || dungKcalThietBi) && (
            <Field
              type="number" min="1" max="5000" step="1" value={kcal}
              placeholder="VD: 180"
              aria-label={tr('Calo vận động (kcal)')}
              onChange={(e) => setKcal(e.target.value)}
              aria-invalid={!kcalHopLe}
              className={`w-28 ${!kcalHopLe ? 'outline outline-2 outline-danger' : ''}`}
            />
          )}
          {(customExercise || dungKcalThietBi) && !kcalHopLe && (
            <span className="max-w-32 text-danger">{tr("Từ 1-5.000 kcal")}</span>
          )}
        </div>

        <Btn variant="primary" onClick={them} disabled={!exId || !phutHopLe || !kcalHopLe || (customExercise && !customNameValid) || dangLuu} className="mt-5">
          <Plus size={15} />{tr("Thêm")}{' '}</Btn>
      </div>

      {customExercise && <p className="text-sm text-muted">{tr('Bài tập tự nhập chưa có hệ số MET. Nhập kcal từ thiết bị hoặc số liệu bạn đã biết; hệ thống không tự đoán calo. Bài chỉ lưu trong Nhật ký của bạn, không thêm vào danh mục chung.')}</p>}

      {exChon && !dungKcalThietBi && (
        <p className="text-sm font-medium text-ink-2">{tr("Hệ số MET:")}{' '}<b className="text-ink">{exChon.met_value}</b>{' '}{tr("· Ước tính tiêu hao theo cân nặng hiện tại")}{' '}</p>
      )}

      {targetExerciseKcal > 0 && (
        <div className="rounded-md bg-paper-2 p-3 shadow-hairline">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
            <span className="text-ink-2">{tr("Đã đốt")}{' '}<b className="text-ink">{Math.round(actualBurnedKcal)} / {Math.round(targetExerciseKcal)} kcal</b>{' '}{tr("mục tiêu hôm nay")}{' '}</span>
            {actualBurnedKcal >= targetExerciseKcal ? (
              <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-accent-strong">{tr("Đã đạt ngưỡng · Tự động hoàn thành Lộ trình")}{' '}</span>
            ) : (
              <span className="text-muted">{tr("Còn thiếu")}{' '}{Math.max(1, Math.round(targetExerciseKcal - actualBurnedKcal))} kcal
              </span>
            )}
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-paper-3">
            <div
              className="h-full rounded-full bg-info transition-all duration-300"
              style={{ width: `${Math.min(100, Math.round((actualBurnedKcal / targetExerciseKcal) * 100))}%` }}
            />
          </div>
        </div>
      )}

      {(!acts || acts.length === 0) ? (
        <p className="text-sm font-medium text-ink-2">{tr("Chưa ghi vận động nào trong ngày này.")}</p>
      ) : (
        <ul className="divide-y divide-rule-2">
          {acts.map((a) => (
            <DongNhatKy
              key={a.id}
              chinh={isSyncedSteps(a) ? `${Number(a.steps).toLocaleString(locale)} ${tr("bước chân")}` : (localizeFoodName(a.item_name_snapshot || a.exercise_name, lang) || (a.steps ? `${a.steps} ${tr("bước")}` : tr("Hoạt động")))}
              phu={isSyncedSteps(a) ? (lang === 'vi' ? '0p' : lang === 'zh' ? '0分钟' : '0 min') : `${a.duration_min || 0} ${tr("phút")}${a.steps ? ` · ${a.steps} ${tr("bước")}` : ''}`}
              nguon={a.source_type}
              tri={`-${Math.round(a.calories_burned || 0)} kcal`}
              onDelete={async () => {
                try {
                  await api.deleteActivity(a.id);
                  onSaved(tr("Đã xóa khỏi nhật ký."));
                } catch (e) { onError(`Không xóa được: ${e.message}`); }
              }}
            />
          ))}
        </ul>
      )}
    </KhungThe>
  );
}

function CanNang({ weights, onSaved, onError }) {
  const { tr } = usePageTranslation();
  const [kg, setKg] = useState('');
  const [dangLuu, setDangLuu] = useState(false);
  const kgNumber = Number(kg);
  const kgHopLe = kg !== '' && Number.isFinite(kgNumber) && kgNumber >= 20 && kgNumber <= 300;

  async function them() {
    if (!kgHopLe) return;
    setDangLuu(true);
    try {
      await api.updateWeight({ weight_kg: kgNumber });
      setKg('');
      onSaved(`Đã ghi cân nặng ${kgNumber} kg.`);
    } catch (e) {
      if (e.status === 422) onError(tr("Cân nặng không hợp lệ. Vui lòng nhập từ 20-300 kg."));
      else onError(typeof e.detail === 'string' ? e.detail : tr("Không ghi được cân nặng. Vui lòng thử lại."));
    } finally {
      setDangLuu(false);
    }
  }

  const safeWeights = Array.isArray(weights) ? weights : [];
  const sorted = [...safeWeights].sort((a, b) => new Date(a.recorded_at || a.log_date) - new Date(b.recorded_at || b.log_date));
  const chartData = sorted.map((w) => ({
    date: new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit' }).format(new Date(w.recorded_at || w.log_date)),
    kg: Number(w.weight_kg),
  }));

  const ganNhat = sorted[sorted.length - 1]?.weight_kg;
  const truocDo = sorted[sorted.length - 2]?.weight_kg;
  const chenh = ganNhat && truocDo ? (ganNhat - truocDo).toFixed(1) : null;

  return (
    <KhungThe icon={Scale} title={tr("Cân nặng")} subtitle={tr("Theo dõi xu hướng cân nặng qua thời gian")}>
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm font-semibold text-ink-2">{tr("Cân nặng hôm nay")}{' '}<Field
            type="number" min="20" max="300" step="0.1" value={kg}
            placeholder="VD: 65.5"
            onChange={(e) => setKg(e.target.value)}
            aria-invalid={kg !== '' && !kgHopLe}
            className={`w-28 ${kg !== '' && !kgHopLe ? 'outline outline-2 outline-danger' : ''}`}
          />
          kg
        </label>
        <Btn variant="primary" onClick={them} disabled={!kgHopLe || dangLuu}>
          <Plus size={15} />{tr("Ghi nhận")}{' '}</Btn>
        {kg !== '' && !kgHopLe && (
          <span className="text-xs text-danger">{tr("Nhập cân nặng từ 20-300 kg")}</span>
        )}

        {ganNhat && (
          <div className="ml-auto flex items-center gap-2 text-sm">
            <span className="font-medium text-ink-2">{tr("Gần nhất:")}</span>
            <span className="font-display font-bold text-ink">{ganNhat} kg</span>
            {chenh && (
              <span className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-xs font-semibold ${
                Number(chenh) < 0 ? 'bg-accent-soft text-accent-strong' : Number(chenh) > 0 ? 'bg-warning-soft text-warning-strong' : 'bg-paper-3 text-muted'
              }`}>
                {Number(chenh) < 0 ? <TrendingDown size={12} /> : <TrendingUp size={12} />}
                {Number(chenh) > 0 ? `+${chenh}` : chenh} kg
              </span>
            )}
          </div>
        )}
      </div>

      {chartData.length >= 2 ? (
        <div className="h-48 w-full pt-2">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
              <XAxis dataKey="date" tick={{ fill: '#374151', fontSize: 11 }} />
              <YAxis domain={['dataMin - 1', 'dataMax + 1']} tick={{ fill: '#374151', fontSize: 11 }} />
              <Tooltip
                formatter={(val) => [`${val} kg`, tr("Cân nặng")]}
                contentStyle={{
                  backgroundColor: '#ffffff',
                  borderColor: '#e5e7eb',
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Line
                type="monotone"
                dataKey="kg"
                stroke="#10b981"
                strokeWidth={2.5}
                dot={{ r: 3, fill: '#10b981' }}
                activeDot={{ r: 5 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="text-sm font-medium text-ink-2">{tr("Cần ít nhất 2 lần ghi nhận để hiển thị biểu đồ xu hướng.")}</p>
      )}
    </KhungThe>
  );
}


function IngredientEditor({ meal, onSaved }) {
  const [items, setItems] = useState(() => (meal.components || []).map(c => ({ name: c.name, grams: c.grams })));
  const [names, setNames] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.ingredientNames().then(setNames).catch(e => setError(e.message)); }, []);
  const change = (index, patch) => setItems(rows => rows.map((row, i) => i === index ? { ...row, ...patch } : row));
  async function save() {
    setBusy(true); setError('');
    try { await api.updateMealIngredients(meal.id, items.map(c => ({ name: c.name, grams: Number(c.grams) }))); onSaved(); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <section className="space-y-2 border-t border-rule pt-3">
    <h3 className="font-semibold">Nguyên liệu thực tế</h3>
    <p className="text-xs text-muted">Chọn nguyên liệu và khối lượng phần ăn được (g). Dinh dưỡng tính lại theo dữ liệu tham chiếu.</p>
    <datalist id={`ingredients-${meal.id}`}>{names.map(name => <option key={name} value={name} />)}</datalist>
    {items.map((item, i) => <div key={i} className="flex gap-2">
      <input aria-label={`Nguyên liệu ${i + 1}`} list={`ingredients-${meal.id}`} value={item.name} onChange={e => change(i, { name: e.target.value })} className="min-w-0 flex-1 rounded border border-rule bg-paper px-2 py-1" />
      <input aria-label={`Khối lượng nguyên liệu ${i + 1} (g)`} type="number" min="0.1" max="3000" step="0.1" value={item.grams} onChange={e => change(i, { grams: e.target.value })} className="w-20 rounded border border-rule bg-paper px-2" />
      <button aria-label={`Xóa nguyên liệu ${i + 1}`} disabled={busy} onClick={() => setItems(rows => rows.filter((_, j) => j !== i))}><Trash2 size={16} /></button>
    </div>)}
    {error && <Alert tone="warning">{error}</Alert>}
    <div className="flex gap-2">
      <Btn size="sm" disabled={busy || items.length >= 15} onClick={() => setItems(rows => [...rows, { name: '', grams: 100 }])}>Thêm nguyên liệu</Btn>
      <Btn size="sm" disabled={busy || !items.length || items.some(c => !c.name.trim() || !(Number(c.grams) > 0))} onClick={save}>{busy ? 'Đang lưu…' : 'Lưu & tính lại'}</Btn>
    </div>
  </section>;
}
