import { usePageTranslation } from '../lib/pageTranslations.js';
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import confetti from 'canvas-confetti';
import {
  CloudUpload, ImagePlus, ScanLine, AlertTriangle, RefreshCw, Utensils, Check, Calendar, Maximize2, Eye, X, Camera,
} from 'lucide-react';
import { api } from '../lib/api.js';
import WarningList from '../components/WarningList.jsx';
import PortionAdjuster, { portionTotals } from '../components/PortionAdjuster.jsx';
import { mealScanPayload } from '../lib/mealScan.js';
import { vnClock } from '../lib/dailyOverview.js';

import samplePho from '../assets/sample_pho.jpg';
import sampleSalad from '../assets/sample_salad.jpg';
import sampleChickenRice from '../assets/sample_chicken_rice.jpg';
import { saveScannedMealImage } from '../lib/mealImages.js';

const MEAL_TYPES = [
  { value: 'BREAKFAST', label: 'Bữa Sáng' },
  { value: 'LUNCH', label: 'Bữa Trưa' },
  { value: 'DINNER', label: 'Bữa Tối' },
  { value: 'SNACK', label: 'Bữa Phụ' },
];

const PORTIONS = [
  { value: 0.5, label: '0.5 phần' },
  { value: 1.0, label: '1 phần (chuẩn)' },
  { value: 1.5, label: '1.5 phần' },
  { value: 2.0, label: '2 phần' },
];

function getSuggestedMealType() {
  const hour = vnClock().minute / 60;
  if (hour >= 5 && hour < 10.5) return 'BREAKFAST';
  if (hour >= 10.5 && hour < 14) return 'LUNCH';
  if (hour >= 14 && hour < 17.5) return 'SNACK';
  return 'DINNER';
}

const SAMPLE_FOODS = [
  {
    name: 'Phở bò',
    img: samplePho,
  },
  {
    name: 'Salad Gà & Bơ',
    img: sampleSalad,
  },
  {
    name: 'Cơm Gà',
    img: sampleChickenRice,
  },
];

function mealScanSessionKey() {
  try {
    // Chỉ dùng sub để tách bản nháp giữa tài khoản, không dùng thông tin này để cấp quyền.
    const payload = localStorage.getItem('access_token')?.split('.')[1];
    const userId = JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/'))).sub;
    return userId ? `nutrismart_meal_scan_v3:${userId}` : null;
  } catch { return null; }
}

function loadMealScanSession(key) {
  try {
    return key ? JSON.parse(sessionStorage.getItem(key)) || {} : {};
  } catch {
    return {};
  }
}

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function fireConfetti() {
  try {
    confetti({
      particleCount: 80,
      spread: 70,
      origin: { y: 0.6 },
      colors: ['#10B981', '#059669', '#34D399', '#FBBF24', '#F59E0B', '#3B82F6'],
    });
  } catch {
    // Ignore if not supported
  }
}

export default function MealScan() {
  const { tr } = usePageTranslation();
  const navigate = useNavigate();
  const sessionKey = useRef(mealScanSessionKey());
  const sessionRef = useRef(loadMealScanSession(sessionKey.current));
  const [preview, setPreview] = useState(sessionRef.current.preview ?? null);
  const [result, setResult] = useState(sessionRef.current.result ?? null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [isSaved, setIsSaved] = useState(sessionRef.current.isSaved ?? false);
  const [savedMsg, setSavedMsg] = useState(sessionRef.current.savedMsg ?? '');
  const [saveError, setSaveError] = useState('');
  const [portion, setPortion] = useState(sessionRef.current.portion ?? 1.0);
  const [items, setItems] = useState(sessionRef.current.items ?? sessionRef.current.result?.components ?? []);
  const [mealType, setMealType] = useState(sessionRef.current.mealType ?? getSuggestedMealType());
  const [logDate, setLogDate] = useState(sessionRef.current.logDate ?? vnClock().date);
  const savingRef = useRef(false);
  const [dragging, setDragging] = useState(false);
  const [showLightbox, setShowLightbox] = useState(false);
  const galleryInputRef = useRef(null);
  const cameraInputRef = useRef(null);

  useEffect(() => {
    try {
      if (!sessionKey.current) return;
      if (!preview && !result) {
        sessionStorage.removeItem(sessionKey.current);
        return;
      }
      sessionStorage.setItem(
        sessionKey.current,
        JSON.stringify({ preview, result, items, portion, mealType, logDate, isSaved, savedMsg }),
      );
    } catch {
      // Ignore storage errors for large images
    }
  }, [preview, result, items, portion, mealType, logDate, isSaved, savedMsg]);

  async function handleFile(file) {
    if (!file || !file.type.startsWith('image/') || loading || savingRef.current) return;

    const dataUrl = await fileToDataUrl(file);
    setPreview(dataUrl);
    setResult(null);
    setIsSaved(false);
    setSavedMsg('');
    setSaveError('');
    setItems([]);
    setLogDate(vnClock().date);
    setPortion(1.0);
    setMealType(getSuggestedMealType());
    setLoading(true);

    try {
      const res = await api.analyzeMeal(file);
      setResult(res);
      setItems(res.components ?? []);
      if (res?.food_name) {
        saveScannedMealImage(res.food_name, dataUrl);
      }
    } catch (error) {
      setResult({ error: error.detail || tr("Dịch vụ phân tích ảnh chưa sẵn sàng. Vui lòng thử lại sau.") });
    } finally {
      setLoading(false);
    }
  }

  async function selectSample(sample) {
    setPreview(sample.img);
    setResult(null);
    setIsSaved(false);
    setSavedMsg('');
    setSaveError('');
    setItems([]);
    setLogDate(vnClock().date);
    setPortion(1.0);
    setMealType(getSuggestedMealType());
    setLoading(true);

    try {
      const res = await fetch(sample.img);
      const blob = await res.blob();
      const file = new File([blob], `${sample.name}.jpg`, { type: 'image/jpeg' });
      const apiResult = await api.analyzeMeal(file);
      setResult(apiResult);
      setItems(apiResult.components ?? []);
      if (apiResult?.food_name) {
        saveScannedMealImage(apiResult.food_name, sample.img);
      }
    } catch (error) {
      setResult({ error: error.detail || tr("Dịch vụ phân tích ảnh chưa sẵn sàng. Vui lòng thử lại sau.") });
    } finally {
      setLoading(false);
    }
  }

  function onFile(e) {
    handleFile(e.target.files?.[0]);
    e.target.value = '';
  }

  function onDrop(e) {
    e.preventDefault();
    setDragging(false);
    handleFile(e.dataTransfer.files?.[0]);
  }

  const confidence = Math.round((result?.confidence ?? 0) * 100);
  const baseKcal = result?.calories_kcal ?? result?.estimated_kcal ?? 0;
  // Có thành phần: tính theo gram đang chỉnh. Kết quả cũ không có thành phần: nhân theo số phần.
  const hasComponents = (result?.components?.length ?? 0) > 0;
  const sums = portionTotals(items);
  const kcalVal = hasComponents ? sums.kcal : Math.round(baseKcal * portion);
  const proteinVal = hasComponents ? sums.protein : (result?.protein_g ? Math.round(result.protein_g * portion * 10) / 10 : null);
  const carbVal = hasComponents ? sums.carb : ((result?.carb_g ?? result?.carbs_g) ? Math.round((result.carb_g ?? result.carbs_g) * portion * 10) / 10 : null);
  const fiberVal = hasComponents ? sums.fiber : (result?.fiber_g != null ? Math.round(result.fiber_g * portion * 10) / 10 : null);
  const fatVal = hasComponents ? sums.fat : (result?.fat_g ? Math.round(result.fat_g * portion * 10) / 10 : null);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="font-display text-2xl font-bold tracking-tight text-ink">{tr("Phân tích hình ảnh món ăn")}</h1>

      <div className="glass-card rounded-2xl p-6 sm:p-8">
        {!preview && (
          <label
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={[
              'relative flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed py-10 px-6 text-center transition-all duration-short ease-out',
              dragging
                ? 'border-accent-strong bg-accent-soft/50'
                : 'border-black/10 hover:border-accent-strong hover:bg-black/5',
            ].join(' ')}
          >
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-accent-soft text-accent-strong shadow-whisper">
              <CloudUpload size={28} />
            </span>

            <p className="mt-4 text-sm text-ink-2">{tr("Kéo thả,")}{' '}
              <span className="font-bold text-accent-strong underline decoration-accent/40 underline-offset-2">{tr("chọn")}{' '}</span>{' '}{tr("hoặc")}{' '}
              <span className="font-bold text-accent-strong">{tr("chụp trực tiếp")}{' '}</span>{' '}{tr("ảnh món ăn của bạn")}{' '}</p>

            <p className="mt-2 text-sm font-medium text-ink-2">{tr("Hỗ trợ định dạng")}{' '}<b>PNG, JPG</b>{tr(". Tải ảnh từ thư viện hoặc chụp trực tiếp.")}{' '}</p>

            <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => galleryInputRef.current?.click()}
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-full bg-accent-strong px-5 py-2 text-sm font-semibold text-white shadow-whisper transition-all duration-short ease-out hover:-translate-y-0.5 hover:shadow-card active:translate-y-0"
              >
                <ImagePlus size={17} />{tr("Chọn từ Album")}{' '}</button>
              <button
                type="button"
                onClick={() => cameraInputRef.current?.click()}
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-accent-strong bg-white px-5 py-2 text-sm font-semibold text-accent-strong shadow-hairline transition-all duration-short ease-out hover:-translate-y-0.5 hover:bg-accent-soft active:translate-y-0"
              >
                <Camera size={17} />{tr("Chụp ảnh ngay")}{' '}</button>
            </div>
          </label>
        )}

        {/* Input mở Album / Thư viện ảnh (không có capture -> mở thư viện ảnh) */}
        <input
          ref={galleryInputRef}
          type="file"
          accept="image/*"
          onChange={onFile}
          className="sr-only"
        />

        {/* Input mở trực tiếp Camera trên điện thoại */}
        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          onChange={onFile}
          className="sr-only"
        />

        {preview && (
          <div className="overflow-hidden rounded-xl bg-black/5 p-2 backdrop-blur-sm">
            <div
              className="group relative mx-auto max-h-72 cursor-pointer overflow-hidden rounded-lg"
              onClick={() => setShowLightbox(true)}
              title={tr("Bấm để phóng to ảnh")}
            >
              <img
                src={preview}
                alt={tr("Ảnh món ăn")}
                className="mx-auto max-h-72 rounded-lg object-contain transition-transform duration-300 group-hover:scale-105"
              />
              <div className="absolute inset-0 flex items-center justify-center bg-black/40 opacity-0 transition-opacity group-hover:opacity-100">
                <span className="flex items-center gap-1.5 rounded-full bg-black/75 px-3.5 py-1.5 text-xs font-semibold text-white shadow-md backdrop-blur-sm">
                  <Maximize2 size={14} />{' '}{tr("Phóng to ảnh")}{' '}</span>
              </div>
            </div>
            <div className="flex flex-wrap justify-center gap-2.5 p-3 pb-1">
              <button
                type="button"
                onClick={() => galleryInputRef.current?.click()}
                disabled={loading || saving}
                className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-full bg-white px-4 py-2 text-sm font-semibold text-accent-strong shadow-hairline transition-all duration-short ease-out hover:-translate-y-0.5 hover:shadow-card disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ImagePlus size={16} />{tr("Chọn từ Album")}{' '}</button>
              <button
                type="button"
                onClick={() => cameraInputRef.current?.click()}
                disabled={loading || saving}
                className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-full bg-accent-soft px-4 py-2 text-sm font-semibold text-accent-strong transition-all duration-short ease-out hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Camera size={16} />{tr("Chụp ảnh lại")}{' '}</button>
            </div>
          </div>
        )}
      </div>

      {!loading && !result && (
        <div className="space-y-3">
          <p className="text-sm font-medium text-ink-2">{tr("Hoặc thử với ảnh mẫu:")}</p>
          <div className="flex flex-wrap gap-4">
            {SAMPLE_FOODS.map((sample, idx) => (
              <button
                key={idx}
                onClick={() => selectSample(sample)}
                className="group flex flex-col items-center gap-1.5 transition-transform duration-short hover:scale-105"
              >
                <div className="h-16 w-16 overflow-hidden rounded-full border-2 border-white/60 shadow-whisper transition-all group-hover:border-accent-strong group-hover:shadow-card">
                  <img src={sample.img} alt={tr(sample.name)} className="h-full w-full object-cover" />
                </div>
                <span className="text-xs font-medium text-ink-2 group-hover:text-accent-strong">
                  {tr(sample.name)}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {loading && (
        <div className="glass-card flex items-center gap-4 rounded-xl p-5" aria-busy="true">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
            <ScanLine size={20} className="animate-pulse" />
          </span>
          <div>
            <p className="font-semibold text-ink">{tr("Gemini AI đang phân tích đĩa thức ăn…")}</p>
            <p className="text-sm font-medium text-ink-2">{tr("Nhận diện tên món, lượng calo và thành phần dinh dưỡng")}</p>
          </div>
        </div>
      )}

      {result && !result.error && result.is_food_image !== false && (
        <div className="glass-card space-y-5 rounded-2xl p-6">
          <header className="flex flex-wrap items-center justify-between gap-2 border-b border-black/5 pb-4">
            <div>
              <span className="text-xs font-semibold uppercase tracking-wide text-accent-strong">{tr("Món ăn nhận diện")}</span>
              <h2 className="font-display text-xl font-bold text-ink">{result.food_name ?? tr("Kết quả")}</h2>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-ink-2">{tr("Độ tin cậy")}</span>
              <span
                className="h-2 w-20 overflow-hidden rounded-full bg-black/10"
                role="img"
                aria-label={`${tr("Độ tin cậy")} ${confidence}%`}
              >
                <span
                  className="block h-full rounded-full bg-accent-strong transition-[width] duration-long ease-out"
                  style={{ width: `${confidence}%` }}
                />
              </span>
              <span className="text-xs font-bold text-ink-2 [font-variant-numeric:tabular-nums]">{confidence}%</span>
            </div>
          </header>

          {!isSaved && (
            <fieldset disabled={saving} className={`grid grid-cols-1 gap-4 rounded-xl border border-black/5 bg-black/5 p-4 ${hasComponents ? '' : 'sm:grid-cols-2'}`}>
              <div>
                <label htmlFor="scan-log-date" className="block text-xs font-semibold uppercase tracking-wide text-ink-2">{tr('Ngày ghi Nhật ký')}</label>
                <input id="scan-log-date" type="date" value={logDate} max={vnClock().date}
                  onChange={(e) => setLogDate(e.target.value)}
                  className="mt-2 min-h-10 rounded-lg border border-black/10 bg-paper-2 px-3 text-sm text-ink" />
              </div>
              {!hasComponents && <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-ink-2">{tr("Khẩu phần ăn")}</label>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {PORTIONS.map((p) => (
                    <button
                      key={p.value}
                      type="button"
                      onClick={() => setPortion(p.value)}
                      className={[
                        'rounded-lg px-3 py-1.5 text-xs font-semibold transition-all',
                        portion === p.value
                          ? 'bg-accent-strong text-white shadow-sm'
                          : 'bg-white text-ink-2 hover:bg-paper-3',
                      ].join(' ')}
                    >
                      {tr(p.label)}
                    </button>
                  ))}
                </div>
              </div>}

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-ink-2">{tr("Bữa ăn")}</label>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {MEAL_TYPES.map((m) => (
                    <button
                      key={m.value}
                      type="button"
                      onClick={() => setMealType(m.value)}
                      aria-pressed={mealType === m.value}
                      className={[
                        'rounded-lg px-3 py-1.5 text-xs font-semibold transition-all',
                        mealType === m.value
                          ? 'bg-accent-strong text-white shadow-sm'
                          : 'bg-white text-ink-2 hover:bg-paper-3',
                      ].join(' ')}
                    >
                      {tr(m.label)}
                    </button>
                  ))}
                </div>
              </div>
              <p className="text-xs text-ink-2">{tr('Chọn đúng ngày và bữa đã ăn. Nhật ký sẽ cập nhật bữa tương ứng nếu ngày này thuộc kỳ lộ trình đang mở.')}</p>
            </fieldset>
          )}

          {hasComponents && !isSaved && result.few_shot_used > 0 && (
            <p className="rounded-lg bg-accent-soft px-3 py-2 text-xs font-medium text-accent-strong">{tr("Khẩu phần đã tham khảo")}{' '}{result.few_shot_used}{' '}{tr("ca do chuyên gia duyệt.")}{' '}</p>
          )}
          {hasComponents && !isSaved && <fieldset disabled={saving}><PortionAdjuster items={items} onChange={setItems} /></fieldset>}

          <dl className="grid grid-cols-2 gap-3 sm:[grid-template-columns:repeat(4,minmax(0,1fr))]">
            <Macro label="Calo" value={kcalVal} unit="kcal" primary />
            <Macro label="Protein" value={proteinVal} unit="g" />
            <Macro label="Carb" value={carbVal} unit="g" />
            <Macro label="Fat" value={fatVal} unit="g" />
              <Macro label={tr("Chất xơ")} value={fiberVal} unit="g" />
          </dl>

          <WarningList warnings={result.warnings} showDisclaimer />

          {result.suitability_note && (
            <aside
              role="alert"
              className="flex gap-3 rounded-xl border-l-4 border-warning-strong bg-warning-soft/70 p-4"
            >
              <AlertTriangle size={20} className="mt-0.5 shrink-0 text-warning-strong" />
              <div className="min-w-0">
                <p className="text-sm font-semibold text-warning-strong">{tr("Lưu ý sức khỏe")}</p>
                <p className="mt-1 text-sm text-ink-2">{result.suitability_note}</p>
              </div>
            </aside>
          )}

          <div className="space-y-3 pt-2">
            {saveError && <p role="alert" className="rounded-lg bg-danger-soft p-3 text-sm text-danger">{saveError}</p>}
            {!isSaved ? (
              <button
                type="button"
                onClick={async () => {
                  if (savingRef.current) return;
                  savingRef.current = true;
                  try {
                    setSaving(true);
                    setSaveError('');
                    if (result?.food_name && preview) {
                      await saveScannedMealImage(result.food_name, preview);
                    }
                    const res = await api.logMeal(mealScanPayload({ result, items, portion, mealType, logDate }));
                    setIsSaved(true);
                    fireConfetti();
                    const mealLabel = MEAL_TYPES.find((m) => m.value === mealType)?.label || tr("Bữa ăn");
                    const planMsg = res.plan_synced
                      ? ` và đã cập nhật ${mealLabel} trên Lộ trình!`
                      : '!';
                    const amount = hasComponents ? '' : ` (${portion} phần)`;
                    setSavedMsg(`✅ Đã lưu ${result.food_name}${amount} vào Nhật ký (+${Math.round(res.added_calories)} kcal)${planMsg}`);
                  } catch (e) {
                    if (!e.planBlocked) setSaveError(e.message || tr('Không lưu được bữa ăn. Vui lòng thử lại.'));
                  } finally {
                    savingRef.current = false;
                    setSaving(false);
                  }
                }}
                disabled={saving || !logDate || (hasComponents && items.length === 0)}
                className="flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-accent-strong px-4 py-2.5 text-sm font-semibold text-white shadow-whisper transition-all duration-short ease-out hover:-translate-y-0.5 hover:shadow-card disabled:opacity-50"
              >
                <Utensils size={16} />
                {saving ? tr("Đang lưu...") : `${tr("Lưu")} (+${kcalVal} kcal)`}
              </button>
            ) : (
              <div className="space-y-3">
                <button
                  type="button"
                  disabled
                  className="flex min-h-11 w-full cursor-not-allowed items-center justify-center gap-2 rounded-xl bg-paper-3 px-4 py-2.5 text-sm font-semibold text-ink-2 opacity-90 shadow-hairline"
                >
                  <Check size={18} className="text-accent-strong" />{tr("Đã lưu vào Nhật ký bữa ăn (+")}{kcalVal} kcal)
                </button>
                <div className="flex gap-3">
                  <button
                    type="button"
                    onClick={() => navigate('/plan')}
                    className="flex min-h-10 flex-1 items-center justify-center gap-2 rounded-xl border border-black/10 bg-paper-2 px-4 py-2 text-sm font-semibold text-ink"
                  >{tr('Xem Lộ trình')}</button>
                  <button
                    type="button"
                    onClick={() => navigate('/diary')}
                    className="flex min-h-10 flex-1 items-center justify-center gap-2 rounded-xl bg-accent-strong px-4 py-2 text-sm font-semibold text-white shadow-whisper hover:bg-accent-strong/90"
                  >
                    <Calendar size={16} />{tr("Xem Nhật ký")}{' '}</button>
                  <button
                    type="button"
                    onClick={() => {
                      setPreview(null);
                      setResult(null);
                      setIsSaved(false);
                      setSavedMsg('');
                    }}
                    className="flex min-h-10 flex-1 items-center justify-center gap-2 rounded-xl border border-black/10 bg-white px-4 py-2 text-sm font-semibold text-ink-2 shadow-hairline hover:bg-paper-3"
                  >
                    <RefreshCw size={16} />{tr("Quét món khác")}{' '}</button>
                </div>
              </div>
            )}

            {savedMsg && (
              <p className="rounded-lg bg-accent-soft p-3 text-center text-xs font-semibold text-accent-strong">
                {savedMsg}
              </p>
            )}
          </div>
        </div>
      )}

      {result && result.is_food_image === false && (
        <div className="glass-card flex items-start gap-4 rounded-xl border-l-4 border-warning-strong p-5">
          <AlertTriangle size={24} className="mt-0.5 shrink-0 text-warning-strong" />
          <div className="space-y-1">
            <h3 className="font-semibold text-ink">{tr("Không nhận diện được món ăn")}</h3>
            <p className="text-sm text-ink-2">{tr("Ảnh tải lên dường như không phải là món ăn hoặc quá mờ. Vui lòng chụp rõ đĩa thức ăn và thử lại nhé!")}{' '}</p>
            <button
              type="button"
              onClick={() => {
                setPreview(null);
                setResult(null);
              }}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold text-accent-strong hover:underline"
            >
              <RefreshCw size={14} />{' '}{tr("Thử lại với ảnh khác")}{' '}</button>
          </div>
        </div>
      )}

      {result?.error && (
        <div className="glass-card flex items-start gap-4 rounded-xl border-l-4 border-danger p-5">
          <AlertTriangle size={24} className="mt-0.5 shrink-0 text-danger" />
          <div className="space-y-1">
            <h3 className="font-semibold text-ink">{tr("Lỗi phân tích hình ảnh")}</h3>
            <p className="text-sm text-ink-2">{result.error}</p>
            <button
              type="button"
              onClick={() => {
                setPreview(null);
                setResult(null);
              }}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold text-accent-strong hover:underline"
            >
              <RefreshCw size={14} />{' '}{tr("Thử lại")}{' '}</button>
          </div>
        </div>
      )}

      {/* Lightbox Modal cho ảnh món ăn đang quét */}
      {showLightbox && preview && (
        <div
          className="fixed inset-0 z-modal flex items-center justify-center bg-black/80 p-4 backdrop-blur-md animate-fade-in"
          onClick={() => setShowLightbox(false)}
        >
          <div className="relative max-h-[90vh] max-w-2xl overflow-hidden rounded-2xl bg-paper p-2 shadow-2xl animate-modal-in border border-white/20">
            <button
              type="button"
              onClick={() => setShowLightbox(false)}
              className="absolute right-4 top-4 z-10 flex h-9 w-9 items-center justify-center rounded-full bg-black/70 text-white backdrop-blur-sm transition-transform hover:scale-110 active:scale-95"
              aria-label={tr("Đóng")}
            >
              <X size={18} />
            </button>
            <img
              src={preview}
              alt={tr("Món ăn phóng to")}
              className="max-h-[75vh] w-full rounded-xl object-contain"
            />
            {result?.food_name && (
              <div className="p-3 text-center">
                <p className="font-display text-lg font-bold text-ink">{result.food_name}</p>
                <p className="text-sm font-medium text-ink-2">
                  {kcalVal} kcal · {proteinVal ?? 0}g protein · {carbVal ?? 0}g carb · {fatVal ?? 0}g fat
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function Macro({ label, value, unit, primary }) {
  return (
    <div
      className={[
        'rounded-xl p-3 text-center transition-all duration-short ease-out',
        primary
          ? 'border border-accent-strong/20 bg-accent-soft/80 shadow-whisper'
          : 'border border-black/5 bg-black/5',
      ].join(' ')}
    >
      <dt className="text-sm font-semibold uppercase tracking-wide text-ink-2">{label}</dt>
      <dd
        className={[
          'mt-1 font-display font-bold [font-variant-numeric:tabular-nums]',
          primary ? 'text-2xl text-accent-strong' : 'text-lg text-ink',
        ].join(' ')}
      >
        {value != null ? value : '-'}
        {value != null && <span className="ml-0.5 text-xs font-semibold text-ink-2">{unit}</span>}
      </dd>
    </div>
  );
}
