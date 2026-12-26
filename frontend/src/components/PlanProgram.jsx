import TrainingTotals from './TrainingTotals.jsx';
import { PLAN_GENERATION_MESSAGE, PLAN_PENDING_MESSAGE } from '../lib/planStatus.js';
import TrainingEnergy from './TrainingEnergy.jsx';
import TrainingProgressSummary from './TrainingProgressSummary.jsx';
import { withTraining } from '../lib/trainingProgress.js';
import TrainingEntry from './TrainingEntry.jsx';
import { requiredPlanKeys, isPlanDayComplete } from '../lib/planCompletion.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { usePreferences } from '../lib/preferences.jsx';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import confetti from 'canvas-confetti';
import {
  ArrowRight, CalendarClock, Camera, Check, CheckCircle2, Cookie, Footprints, MessageSquare, Target,
  HelpCircle, Lightbulb, LockKeyhole, Moon, RefreshCw, RotateCcw, Save, Sun,
  Sunrise, UserCheck, UtensilsCrossed,
} from 'lucide-react';
import { api } from '../lib/api.js';
import { planDayIndex } from '../lib/planCalendar.js';
import { localizeFoodName, localizePlanText } from '../lib/planText.js';
import PlanDailyNutrition from './PlanDailyNutrition.jsx';
import PlanHealthSetup from './PlanHealthSetup.jsx';
import MealSkipWarning from './MealSkipWarning.jsx';
import PlanMealSwap, { PlanMealImage, PlanMealNutrition } from './PlanMealSwap.jsx';
import PlanSnacks from './PlanSnacks.jsx';
import ProgramOverview, { programRange } from './ProgramOverview.jsx';
import WarningList from './WarningList.jsx';
import SourceButton from './SourceButton.jsx';
import SourceDisclosure from './SourceDisclosure.jsx';
import { PlanExerciseDetails, PlanExerciseSummary, PlanRestDay } from './PlanExercise.jsx';
import PlanMetaSummary from './PlanMetaSummary.jsx';
import { Btn, Field, Modal, Select, Toast, useToast } from './ui.jsx';

function fireConfetti() {
  try {
    confetti({
      particleCount: 80,
      spread: 70,
      origin: { y: 0.6 },
      colors: ['#10B981', '#059669', '#34D399', '#FBBF24', '#F59E0B', '#3B82F6'],
    });
  } catch {
    // Ignore if not supported in environment
  }
}

const PLAN_JOB_KEY = 'nutrismart_plan_job';
const SHOW_DEMO_RESULT_BUTTONS = false;
const ITEM_KEYS = ['meal:0', 'meal:1', 'meal:2', 'meal:3', 'exercise'];

function readStorage(key) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key, value) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Bỏ qua khi localStorage bị chặn hoặc đầy dung lượng
  }
}

function removeStorage(key) {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Bỏ qua khi localStorage bị chặn
  }
}
const MEAL_ICONS = [
  [/sáng|breakfast/i, Sunrise],
  [/trưa|lunch/i, Sun],
  [/tối|dinner/i, Moon],
  [/phụ|snack|xế/i, Cookie],
];

function parseDate(value) {
  return new Date(`${value}T00:00:00`);
}

function toDateKey(value) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function todayKey() {
  return toDateKey(new Date());
}

function datesInPeriod(checkin) {
  if (!checkin) return [];
  const result = [];
  const cursor = parseDate(checkin.start_date);
  const end = parseDate(checkin.period_end);
  while (cursor <= end) {
    result.push(toDateKey(cursor));
    cursor.setDate(cursor.getDate() + 1);
  }
  return result;
}

function dateLabel(value) {
  if (value === todayKey()) return 'Hôm nay';
  return new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit' }).format(parseDate(value));
}

function fullDateLabel(value) {
  return new Intl.DateTimeFormat('vi-VN', {
    day: '2-digit', month: '2-digit', year: 'numeric',
  }).format(parseDate(value));
}

function progressLabel(status, count, total) {
  if (status === 'COMPLETED') {
    return count === total && total > 0
      ? `Hoàn thành ${count}/${total}`
      : `Đã ghi nhận ${count}/${total}`;
  }
  return `${count}/${total} mục`;
}

function mealIcon(type = '') {
  return MEAL_ICONS.find(([pattern]) => pattern.test(type))?.[1] ?? UtensilsCrossed;
}

function exerciseData(value) {
  if (value && typeof value === 'object') {
    const duration = Number(value.duration_min || 0);
    let calories = Number(value.calories_kcal || 0);
    if (!calories && duration) {
      calories = Math.round((3.5 * 3.5 * 60 / 200) * duration);
    }
    return {
      name: value.name || 'Vận động theo lộ trình',
      duration,
      calories,
    };
  }
  const text = String(value || '').trim();
  if (!text) return { name: 'Vận động theo lộ trình', duration: 0, calories: 0 };
  const durationMatch = text.match(/(\d+(?:[.,]\d+)?)\s*(?:phút|phut|minutes?|mins?)/i);
  const caloriesMatch = text.match(/(\d+(?:[.,]\d+)?)\s*kcal/i);
  const metricStarts = [durationMatch?.index, caloriesMatch?.index]
    .filter((index) => Number.isInteger(index));
  const name = metricStarts.length
    ? text.slice(0, Math.min(...metricStarts)).replace(/[\s\---·,:]+$/u, '')
    : text;
  const duration = durationMatch ? Math.trunc(Number(durationMatch[1].replace(',', '.'))) : 0;
  let calories = caloriesMatch ? Number(caloriesMatch[1].replace(',', '.')) : 0;
  if (!calories && duration) {
    calories = Math.round((3.5 * 3.5 * 60 / 200) * duration);
  }
  return {
    name: name || 'Vận động theo lộ trình',
    duration,
    calories,
  };
}

export default function PlanProgram({ CheckinPanel, CheckinHistory, CheckinResult }) {
  const { tr, trf, lang } = usePageTranslation();
  const { t } = usePreferences();
  const [plan, setPlan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [history, setHistory] = useState([]);
  const [activeDate, setActiveDate] = useState(null);
  const [checkedByDate, setCheckedByDate] = useState({});
  const [diaryByDate, setDiaryByDate] = useState({});
  const [actualMeals, setActualMeals] = useState([]);
  const [statusByDate, setStatusByDate] = useState({});
  const [burnedByDate, setBurnedByDate] = useState({});
  const [progressBusy, setProgressBusy] = useState(false);
  const [missingItems, setMissingItems] = useState(null);
  const [mealSwap, setMealSwap] = useState(null);
  const [generatorOpen, setGeneratorOpen] = useState(false);
  const [medicalDocuments, setMedicalDocuments] = useState([]);
  const [selectedMedicalIds, setSelectedMedicalIds] = useState([]);
  const [generatorBusy, setGeneratorBusy] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [demoModal, setDemoModal] = useState(null);
  const [demoLoading, setDemoLoading] = useState(false);
  const [demoError, setDemoError] = useState('');
  const [demoPlanSummary, setDemoPlanSummary] = useState(null);
  const [demoCheckin, setDemoCheckin] = useState(null);
  const [demoEditing, setDemoEditing] = useState(false);
  const [demoAdjusting, setDemoAdjusting] = useState(false);
  const [demoForm, setDemoForm] = useState({
    actual_weight_kg: '',
    actual_activity_level: 3,
    adherence_pct: 85,
    notes: '',
  });
  const [demoFormError, setDemoFormError] = useState('');
  const [extendMonths, setExtendMonths] = useState(1);
  const [extending, setExtending] = useState(false);
  const [profileWeight, setProfileWeight] = useState(null);
  const [profileGoal, setProfileGoal] = useState('MAINTAIN');
  const [healthForm,setHealthForm] = useState(null), [healthConfirmed,setHealthConfirmed] = useState(false);
  const [healthCatalog,setHealthCatalog] = useState({conditions:[],allergens:[]});
  const healthOriginal = useRef('');
  const [planMedicalConsent,setPlanMedicalConsent] = useState(false);
  const [enableAdvanced,setEnableAdvanced] = useState(false);
  const advancedActive = useRef(false);
  const [medicalStatus, setMedicalStatus] = useState(null);
  const [medicalNote, setMedicalNote] = useState('');
  const [medicalBusy, setMedicalBusy] = useState(false);
  const [generatorForm, setGeneratorForm] = useState({
    height_cm: '', weight_kg: '', duration_months: 3, checkin_count: 6,
    target_weight_kg: '', goal_weeks: 12, accept_risk: false,
  });
  const [riskResult, setRiskResult] = useState(null);
  const [riskError, setRiskError] = useState('');
  const [skippedByDate, setSkippedByDate] = useState({});
  const [skipSafety,setSkipSafety]=useState(null);
  const [durationOpen, setDurationOpen] = useState(false);
  const [durationForm, setDurationForm] = useState({ current_weight_kg: '', remaining_weeks: 8, accept_risk: false });
  const [durationRisk, setDurationRisk] = useState(null);
  const [durationBusy, setDurationBusy] = useState(false);
  const [finishOpen, setFinishOpen] = useState(false);
  const [finishWeight, setFinishWeight] = useState('');
  const [finishBusy, setFinishBusy] = useState(false);
  const [finishWarning, setFinishWarning] = useState('');
  const generationRun = useRef(0);
  const checkinRef = useRef(null);
  useEffect(() => {
    let live = true;
    setActualMeals([]);
    if (!plan?.id || !activeDate) return undefined;
    api.meals(activeDate).then(rows => {
      if (live) setActualMeals((Array.isArray(rows) ? rows : []).filter(row => row.source_type !== 'PLAN'));
    }).catch(() => {});
    return () => { live = false; };
  }, [plan?.id, plan?.daily_progress, activeDate]);
  // Bản checked_items mới nhất từ server - để biết ngày nào người dùng đang sửa dở chưa lưu
  const serverCheckedRef = useRef({});
  const [refreshTick, setRefreshTick] = useState(0);
  const { toast, show: showToast } = useToast();

  function hydratePlan(nextPlan, { preserveLocal = false } = {}) {
    setPlan(nextPlan);
    const checked = {};
    const statuses = {};
    const diary = {};
    const skipped = {};
    for (const row of nextPlan.daily_progress || []) {
      skipped[row.progress_date] = row.skipped_items || [];
      checked[row.progress_date] = row.checked_items || [];
      statuses[row.progress_date] = row.status;
      diary[row.progress_date] = row.diary_items || [];
    }
    setSkippedByDate(skipped);
    const previousServer = serverCheckedRef.current;
    serverCheckedRef.current = checked;
    if (preserveLocal) {
      // Làm mới nền: giữ các ngày người dùng đang tick dở (khác bản server cũ), còn lại lấy bản mới
      setCheckedByDate((current) => {
        const merged = { ...checked };
        for (const [date, items] of Object.entries(current)) {
          const before = previousServer[date] || [];
          const dirty = items.length !== before.length || items.some((k) => !before.includes(k));
          if (dirty) merged[date] = items;
        }
        return merged;
      });
    } else {
      setCheckedByDate(checked);
    }
    setDiaryByDate(diary);
    setStatusByDate(statuses);
    const dates = datesInPeriod(nextPlan.current_checkin);
    const range = programRange(nextPlan);
    setActiveDate((current) => {
      // Giữ ngày đang xem nếu vẫn nằm trong chương trình (kể cả Đợt khác khi xem lại)
      if (current && range && current >= range.start && current <= range.end) return current;
      if (current && dates.includes(current)) return current;
      const today = todayKey();
      if (dates.includes(today)) return today;
      return dates.find((item) => item >= today) || dates.at(-1) || null;
    });
  }

  async function fetchPlan(options) {
    try {
      const nextPlan = await api.activePlan();
      hydratePlan(nextPlan, options);
      setError(null);
    } catch (requestError) {
      setPlan(null);
      setError(requestError.status === 404 ? null : requestError.message);
    } finally {
      setLoading(false);
    }
  }

  async function fetchMedicalStatus() {
    try {
      const ms = await api.medicalStatus();
      setMedicalStatus(ms);
    } catch {
      // Bỏ qua nếu endpoint không khả dụng
    }
  }

  async function fetchHistory() {
    try {
      setHistory(await api.checkinHistory());
    } catch {
      setHistory([]);
    }
  }

  async function waitForPlan(jobId, runId) {
    setIsGenerating(true);
    try {
      let job = { status: 'QUEUED' };
      while (job.status === 'QUEUED' || job.status === 'RUNNING') {
        await new Promise((resolve) => window.setTimeout(resolve, 3000));
        if (generationRun.current !== runId) return;
        job = await api.generatePlanStatus(jobId);
      }
      if (generationRun.current !== runId) return;
      if (job.status !== 'DONE') throw new Error(job.error_message || job.error || tr("Không thể tạo lộ trình"));
      window.dispatchEvent(new Event('plan-history-changed'));
      removeStorage(PLAN_JOB_KEY);
      if (job.plan_status === 'PENDING_EXPERT_REVIEW') {
        await Promise.all([fetchPlan(), fetchMedicalStatus(), fetchHistory()]);
        setError(null);
        showToast(tr(PLAN_PENDING_MESSAGE));
        return;
      }
      const newPlan = await api.activePlan();
      hydratePlan(newPlan);
      await fetchMedicalStatus();
      await fetchHistory();
      setError(null);
      showToast(tr("Đã tạo chương trình và lộ trình cá nhân hóa mới."));
    } catch (requestError) {
      if (generationRun.current !== runId) return;
      removeStorage(PLAN_JOB_KEY);
      const msg = requestError.status === 404
        ? tr("Tác vụ tạo lộ trình không còn tồn tại (có thể do máy chủ khởi động lại). Vui lòng thử tạo lại.")
        : requestError.message;
      setError(`Có lỗi khi tạo lộ trình: ${msg}`);
      showToast(msg, 'danger');
    } finally {
      if (generationRun.current === runId) setIsGenerating(false);
    }
  }

  useEffect(() => {
    fetchPlan();
    fetchMedicalStatus();
    fetchHistory();
    api.me().then((me) => {
      if (me?.profile?.weight_kg != null) setProfileWeight(Number(me.profile.weight_kg));
      if (me?.profile?.goal) setProfileGoal(me.profile.goal);
    }).catch(() => {});
    const runId = ++generationRun.current;
    const jobId = readStorage(PLAN_JOB_KEY);
    if (jobId) waitForPlan(jobId, runId);
    return () => {
      if (generationRun.current === runId) generationRun.current += 1;
    };
  }, []);

  useEffect(() => {
    if (!activeDate) return undefined;
    let active = true;
    api.activities(activeDate)
      .then((rows) => {
        if (!active || !Array.isArray(rows)) return;
        const totalBurned = rows
          .filter((a) => a.source_type !== 'PLAN')
          .reduce((sum, a) => sum + (Number(a.calories_burned) || 0), 0);
        setBurnedByDate((prev) => ({ ...prev, [activeDate]: totalBurned }));
      })
      .catch(() => {});
    return () => { active = false; };
  }, [activeDate, plan, refreshTick]);

  // Quay lại tab (vd vừa ghi Nhật ký ở tab khác) → làm mới tick + kcal đã đốt
  useEffect(() => {
    function onVisible() {
      if (document.visibilityState !== 'visible') return;
      setRefreshTick((t) => t + 1);
      fetchPlan({ preserveLocal: true });
    }
    window.addEventListener('focus', onVisible);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener('focus', onVisible);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);

  useEffect(() => {
    if (plan?.current_checkin?.feedback_status !== 'PENDING') return undefined;
    const timer = window.setInterval(() => fetchPlan({ preserveLocal: true }), 15000);
    return () => window.clearInterval(timer);
  }, [plan?.current_checkin?.feedback_status]);

  function showPendingCheckin() {
    setGeneratorOpen(false);
    setError(tr('Vui lòng chốt quyết định check-in trước khi tạo chương trình mới'));
    checkinRef.current?.focus();
  }

  async function openGenerator() {
    if (plan?.requires_checkin_decision_before_recreate) {
      showPendingCheckin();
      return;
    }
    setGeneratorBusy(true);
    setError(null);
    try {
      const [me, documents, conditions, allergens, status, training] = await Promise.all([api.me(), api.medicalDocuments(),api.conditions(),api.allergens(),api.medicalStatus(),api.training().catch(()=>({active:false}))]);
      advancedActive.current = Boolean(training?.active);
      setEnableAdvanced(Boolean(training?.active));
      const profile=me.profile || {};
      const setup={goal:profile.goal || 'MAINTAIN',condition_ids:(profile.conditions || []).map(c=>c.id),allergen_ids:(profile.allergens || []).map(a=>a.id),custom_conditions:profile.custom_conditions || [],custom_allergens:profile.custom_allergens || [],
        food_preferences:profile.food_preferences || [],food_dislikes:profile.food_dislikes || [],
        food_favorite_items:profile.food_favorite_items || [],food_dislike_items:profile.food_dislike_items || [],
        exercise_preferences:profile.exercise_preferences || [],custom_exercise_preferences:profile.custom_exercise_preferences || []};
      setHealthForm(setup); healthOriginal.current=JSON.stringify(setup);setHealthConfirmed(false);
      setHealthCatalog({conditions,allergens});setPlanMedicalConsent(Boolean(status.has_medical_review_consent));
      setMedicalDocuments(documents);
      setSelectedMedicalIds(documents.filter(d => d.is_active !== false).map(d => d.id));
      const height = me.profile?.height_cm ?? '';
      const weight = me.profile?.weight_kg ?? '';
      const goal = me.profile?.goal ?? 'MAINTAIN';
      setProfileWeight(weight === '' ? null : Number(weight));
      setProfileGoal(goal);
      // Dùng sẵn cân nặng/số tuần mong muốn đã lưu trong Hồ sơ (nếu có)
      const savedTarget = me.profile?.target_weight_kg;
      const savedWeeks = Math.max(1, Math.min(52, Number(me.profile?.goal_weeks) || 12));
      const savedMonths = Math.max(1, Math.min(12, Math.ceil(savedWeeks * 7 / 30)));
      setGeneratorForm({ height_cm: height, weight_kg: weight, duration_months: savedTarget != null ? savedMonths : 3, checkin_count: savedTarget != null ? savedMonths * 2 : 6, target_weight_kg: savedTarget ?? '', goal_weeks: savedTarget != null ? savedWeeks : 12, accept_risk: false });
      setRiskResult(null);
      setRiskError('');
      setGeneratorOpen(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setGeneratorBusy(false);
    }
  }

  async function submitGenerator() {
    if (!healthConfirmed) return;
    setGeneratorBusy(true);
    setError(null);
    try {
      if (profileGoal === 'MEDICAL' && (!planMedicalConsent || !medicalDocuments.length)) {
        throw new Error(tr('Cần tải hồ sơ y tế và đồng ý cho Expert xem trước khi chọn chỉ định y tế.'));
      }
      if (JSON.stringify(healthForm) !== healthOriginal.current) {
        if (profileGoal === 'MEDICAL') await api.updateConsent('MEDICAL_REVIEW',true,'PLAN');
        // Backend nhận 'food_favorite_codes'/'food_dislike_codes' (danh sách mã), không phải _items (object)
        const { food_favorite_items, food_dislike_items, ...rest } = healthForm;
        await api.updateProfile({
          ...rest,
          food_favorite_codes: (food_favorite_items || []).map(i => i.code),
          food_dislike_codes: (food_dislike_items || []).map(i => i.code),
        });
        healthOriginal.current=JSON.stringify(healthForm);
        const status=await api.medicalStatus();setMedicalStatus(status);
        if (status.access?.can_generate === false) {
          setGeneratorOpen(false);await fetchPlan();showToast(status.access.message || tr('Hồ sơ đang chờ Expert duyệt.'));
          return;
        }
      }
      const replacingActive = plan?.status === 'ACTIVE';
      const job = await api.generatePlan({
        medical_document_ids: selectedMedicalIds,
        height_cm: Number(generatorForm.height_cm),
        weight_kg: Number(generatorForm.weight_kg),
        duration_months: Number(generatorForm.duration_months),
        checkin_count: Number(generatorForm.checkin_count),
        confirm_recreate: replacingActive,
        expected_active_plan_id: replacingActive ? plan.id : null,
        ...(usesTarget ? {
          target_weight_kg: Number(generatorForm.target_weight_kg),
          goal_weeks: Number(generatorForm.goal_weeks),
          accept_risk: Boolean(generatorForm.accept_risk),
        } : {}),
      });
      // Luyện tập nâng cao: bật bằng cấu hình mặc định (tùy chỉnh sau tại trang Luyện tập) hoặc tắt nếu đang bật
      try {
        if (enableAdvanced && !advancedActive.current) {
          await api.saveTraining({ forms: ['weight'], priority_groups: [], level: 'beginner', days_per_week: 3, equipment: 'gym' });
        } else if (!enableAdvanced && advancedActive.current) {
          await api.stopTraining();
        }
        advancedActive.current = enableAdvanced;
      } catch { /* không chặn tạo lộ trình nếu bật/tắt nâng cao lỗi */ }
      const runId = ++generationRun.current;
      writeStorage(PLAN_JOB_KEY, job.job_id);
      setGeneratorOpen(false);
      await waitForPlan(job.job_id, runId);
    } catch (requestError) {
      if (requestError.status === 409 && requestError.detail === 'Vui lòng chốt quyết định check-in trước khi tạo chương trình mới') {
        showPendingCheckin();
        fetchPlan({ preserveLocal: true });
      } else {
        setError(requestError.message);
        showToast(requestError.message, 'danger');
      }
    } finally {
      setGeneratorBusy(false);
    }
  }

  const periodDates = datesInPeriod(plan?.current_checkin);
  const checkedItems = checkedByDate[activeDate] || [];
  const diaryItems = diaryByDate[activeDate] || [];
  const progressStatus = statusByDate[activeDate] || 'IN_PROGRESS';
  const futureDate = activeDate > todayKey();
  const pastDate = Boolean(activeDate && activeDate < todayKey());
  const periodLocked = plan?.current_checkin?.status !== 'OPEN';
  // Ngày thuộc Đợt đã qua hoặc Đợt sắp tới: chỉ xem, không sửa được
  const outsidePeriod = Boolean(activeDate && periodDates.length && !periodDates.includes(activeDate));
  const progressLocked = futureDate || periodLocked || outsidePeriod;
  const templateIndex = planDayIndex(plan, activeDate);
  const day = withTraining(plan, plan?.content?.days?.[templateIndex], activeDate);
  const parsedExercise = exerciseData(day?.exercise);
  // Ưu tiên ngưỡng kcal backend (MET bài tập × cân nặng thật) - cùng con số logic tự tick dùng
  const backendTarget = Number(plan?.exercise_targets?.[templateIndex]) || 0;
  const exercise = backendTarget > 0
    ? { ...parsedExercise, calories: Math.round(backendTarget) }
    : parsedExercise;
  const requiredItems = requiredPlanKeys(day);
  const totalItems = requiredItems.length;
  const requiredChecked = requiredItems.filter(key => checkedItems.includes(key)).length;
  // Bữa phụ ghi tay; bữa phụ do lộ trình tick (meal:3) cũng nằm trong diary_snacks.
  const snackKcalOf = (date) => (plan?.diary_snacks || []).filter((s) => s.date === date).reduce((sum, s) => sum + (Number(s.kcal) || 0), 0);
  const energyOf = (date) => ({ snackKcal: snackKcalOf(date), targetKcal: Number(plan?.daily_kcal_target) || 0 });
  const isDayDone = (entry, checked, date) => isPlanDayComplete(withTraining(plan, entry, date), checked, energyOf(date));
  const dayDone = isDayDone(day, checkedItems, activeDate);
  const coveredBySnacks = dayDone && requiredChecked < totalItems;
  // Người dùng được sửa món tự do (kể cả ngày tương lai), không cần duyệt lại.
  const canSwapMeal = (!progressLocked || futureDate) && plan?.status === 'ACTIVE' && plan.content?.schedule_version === 1
    && progressStatus !== 'COMPLETED' && Boolean(activeDate) && activeDate >= todayKey();

  function applyMealSwap(result) {
    const { planId, slot } = mealSwap;
    setMealSwap(null);
    setPlan((current) => {
      if (current?.id !== planId) return current;
      const days = current.content.days.map((entry, index) => index !== result.day_index ? entry : {
        ...entry,
        meals: entry.meals.map((meal, item) => item === slot ? result.meal : meal),
      });
      return { ...current, content: { ...current.content, days } };
    });
    showToast(tr('Đã cập nhật món trong thực đơn hôm nay.'));
    api.activePlan().then((updated) => hydratePlan(updated, { preserveLocal: true })).catch(() => {});
  }

  const completedStreak = useMemo(() => {
    let streak = 0;
    const sortedDates = [...periodDates].filter((d) => d <= todayKey()).sort().reverse();
    for (const d of sortedDates) {
      if (statusByDate[d] === 'COMPLETED' || (checkedByDate[d] && isDayDone(plan?.content?.days?.[planDayIndex(plan, d)], checkedByDate[d], d))) {
        streak += 1;
      } else if (d < todayKey()) {
        break;
      }
    }
    return streak;
  }, [periodDates, statusByDate, checkedByDate, totalItems]);

  function toggleItem(key) {
    if (progressLocked) return;
    setCheckedByDate((current) => {
      const selected = new Set(current[activeDate] || []);
      if (selected.has(key)) selected.delete(key);
      else selected.add(key);
      return { ...current, [activeDate]: ITEM_KEYS.filter((item) => selected.has(item)) };
    });
  }

  function applyProgress(result) {
    serverCheckedRef.current = { ...serverCheckedRef.current, [result.progress_date]: result.checked_items || [] };
    setRefreshTick((t) => t + 1);
    setCheckedByDate((current) => ({ ...current, [result.progress_date]: result.checked_items }));
    setDiaryByDate((current) => ({ ...current, [result.progress_date]: result.diary_items || [] }));
    setStatusByDate((current) => ({ ...current, [result.progress_date]: result.status }));
    if (result.status === 'COMPLETED' || (result.checked_items && isDayDone(day, result.checked_items, result.progress_date))) {
      fireConfetti();
    }
  }

  function deltaText(result) {
    const parts = [];
    if (result.kcal_intake_delta) parts.push(`${result.kcal_intake_delta > 0 ? '+' : ''}${result.kcal_intake_delta} kcal nạp`);
    if (result.kcal_burned_delta) parts.push(`${result.kcal_burned_delta > 0 ? '+' : ''}${result.kcal_burned_delta} kcal tiêu hao`);
    return parts.length ? ` (${parts.join(', ')})` : '';
  }

  async function runProgress(action) {
    if (!activeDate || !plan) return;
    setProgressBusy(true);
    setError(null);
    try {
      let result;
      if (action === 'save') {
        result = await api.savePlanDayProgress(plan.id, activeDate, checkedItems);
        showToast(`Đã lưu tiến độ${deltaText(result)}.`);
      } else if (action === 'complete') {
        result = await api.completePlanDay(plan.id, activeDate, checkedItems);
        showToast(`Đã ghi nhận ngày ${dateLabel(activeDate)}${deltaText(result)}.`);
      } else {
        if (!window.confirm(tr("Đặt lại tiến độ ngày này? Các nhật ký do lộ trình tạo sẽ được xóa."))) return;
        result = await api.resetPlanDay(plan.id, activeDate);
        showToast(`Đã đặt lại tiến độ${deltaText(result)}.`);
      }
      applyProgress(result);
      if (action === 'complete') {
        const nextDate = periodDates.find((value) => (
          value > activeDate && value <= todayKey() && statusByDate[value] !== 'COMPLETED'
        ));
        if (nextDate) setActiveDate(nextDate);
      }
    } catch (requestError) {
      setError(requestError.message);
      showToast(requestError.message, 'danger');
    } finally {
      setProgressBusy(false);
    }
  }

  function requestComplete() {
    if (dayDone) { runProgress('complete'); return; }
    const missing = [];
    for (let index = 0; index < (day?.meals || []).length; index += 1) {
      if (!checkedItems.includes(`meal:${index}`)) {
        missing.push(day.meals[index].name || `Bữa ăn ${index + 1}`);
      }
    }
    if (requiredItems.includes('exercise') && !checkedItems.includes('exercise')) missing.push(exercise.name);
    if (missing.length) setMissingItems(missing);
    else runProgress('complete');
  }

  async function extendProgram() {
    setExtending(true);
    setError(null);
    try {
      await api.extendProgram(Number(extendMonths));
      await fetchPlan();
      await fetchHistory();
      showToast(`Đã gia hạn thêm ${extendMonths} tháng và mở Đợt tiếp theo.`);
    } catch (requestError) {
      setError(requestError.message);
      showToast(requestError.message, 'danger');
    } finally {
      setExtending(false);
    }
  }

  async function handleGrantMedicalConsent() {
    setMedicalBusy(true);
    setError(null);
    try {
      await api.updateConsent('MEDICAL_REVIEW', true, 'PLAN');
      await fetchMedicalStatus();
      showToast('Đã đồng ý cho chuyên gia xem hồ sơ ẩn danh để duyệt y tế.');
    } catch (e) {
      setError(e.message);
      showToast(e.message, 'danger');
    } finally {
      setMedicalBusy(false);
    }
  }

  async function handleSubmitMedicalReview(isResubmit = false) {
    setMedicalBusy(true);
    setError(null);
    try {
      const payload = medicalNote.trim() ? { note: medicalNote.trim() } : {};
      if (isResubmit) {
        await api.resubmitMedicalReview(payload);
        showToast('Đã gửi yêu cầu duyệt lại sau khi thăm khám.');
      } else {
        await api.submitMedicalReview(payload);
        showToast('Đã gửi thông tin vào hàng đợi chuyên gia duyệt.');
      }
      setMedicalNote('');
      await Promise.all([fetchMedicalStatus(), fetchPlan()]);
    } catch (e) {
      setError(e.message);
      showToast(e.message, 'danger');
    } finally {
      setMedicalBusy(false);
    }
  }

  async function handleMedicalResume() {
    setMedicalBusy(true);
    setError(null);
    try {
      const res = await api.medicalResume();
      await fetchMedicalStatus();
      if (res.action === 'NEED_NEW_PLAN') {
        showToast(res.message || 'Cần tạo lộ trình mới theo chỉ định đã duyệt.');
        await openGenerator();
      } else {
        await Promise.all([fetchPlan(), fetchHistory()]);
        showToast(res.message || 'Đã cập nhật tiến trình sau khi duyệt.');
      }
    } catch (e) {
      setError(e.message);
      showToast(e.message, 'danger');
    } finally {
      setMedicalBusy(false);
    }
  }

  const height = Number(generatorForm.height_cm);
  const weight = Number(generatorForm.weight_kg);
  const heightValid = height > 50 && height < 250;
  const weightValid = weight >= 20 && weight <= 300;
  const generatorValid = heightValid && weightValid;
  const modalProjection = buildGoalProjection({
    goal: profileGoal,
    durationMonths: Number(generatorForm.duration_months) || 3,
    weightKg: weightValid ? weight : null,
    bmi: heightValid && weightValid ? weight / ((height / 100) ** 2) : null,
  });
  const usesTarget = ['LOSE_WEIGHT', 'GAIN_WEIGHT', 'GAIN_MUSCLE'].includes(profileGoal);
  const targetWeight = Number(generatorForm.target_weight_kg);
  const goalWeeks = Number(generatorForm.goal_weeks);
  useEffect(() => {
    if (!generatorOpen || !usesTarget || !weightValid || !(targetWeight >= 20) || !(goalWeeks >= 1 && goalWeeks <= 52)) {
      setRiskResult(null);
      setRiskError('');
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      api.goalRisk({ goal:profileGoal, current_weight_kg: weight, target_weight_kg: targetWeight, goal_weeks: goalWeeks, ...(heightValid ? { height_cm: height } : {}) })
        .then((res) => { if (!cancelled) { setRiskResult(res); setRiskError(''); } })
        .catch((e) => { if (!cancelled) { setRiskResult(null); setRiskError(e.message); } });
    }, 300);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [generatorOpen, profileGoal, usesTarget, weight, weightValid, targetWeight, goalWeeks, height, heightValid]);
  function setGoalWeeks(value) {
    const weeks = Math.max(1, Math.min(52, Number(value) || 1));
    const months = Math.max(1, Math.min(12, Math.ceil(weeks * 7 / 30)));
    setGeneratorForm((form) => ({ ...form, goal_weeks: weeks, duration_months: months, checkin_count: months * 2, accept_risk: false }));
  }
  const riskBlocked = usesTarget && (!riskResult || riskResult.blocked || (riskResult.requires_acceptance && !generatorForm.accept_risk));
  async function finishProgram(confirmNotAchieved = false) {
    setFinishBusy(true);
    try {
      const res = await api.finishProgram({ current_weight_kg: Number(finishWeight), confirm_not_achieved: confirmNotAchieved });
      setFinishOpen(false);
      setFinishWarning('');
      if (res.achieved) {
        confetti({ particleCount: 120, spread: 70, origin: { y: 0.7 } });
        showToast(res.message);
      } else {
        showToast(res.message);
      }
      setRefreshTick((tick) => tick + 1);
    } catch (e) {
      if (e.status === 409 && (e.detail?.code === 'GOAL_NOT_ACHIEVED' || e.detail?.code === 'RAPID_WEIGHT_CHANGE')) {
        setFinishWarning(e.detail.message);
      } else {
        showToast(e.message, 'danger');
      }
    } finally {
      setFinishBusy(false);
    }
  }
  async function toggleSkip(slot) {
    const key = `meal:${slot}`;
    const isSkipped = (skippedByDate[activeDate] || []).includes(key);
    try {
      const res = await api.skipMeal(plan.id, activeDate, slot, !isSkipped);
      setSkippedByDate((current) => ({ ...current, [activeDate]: res.skipped_items || [] }));
      setRefreshTick(t=>t+1);
      if (res.warning) showToast(res.warning);
    } catch (e) {
      setRefreshTick(t=>t+1);
      showToast(e.message, 'danger');
    }
  }
  const programTarget = plan?.program?.target_weight_kg;
  const durationChange = plan?.program ? (plan.meta || plan.content?.meta)?.duration_change : null;
  // Thực đơn phần còn lại được sinh ở nền sau khi Expert duyệt: tự tải lại cho tới khi xong
  useEffect(() => {
    if (durationChange?.status !== 'UPDATING') return undefined;
    const timer = setInterval(() => setRefreshTick((tick) => tick + 1), 15000);
    return () => clearInterval(timer);
  }, [durationChange?.status]);
  useEffect(() => {
    if (!durationOpen || !(Number(durationForm.current_weight_kg) >= 20)) { setDurationRisk(null); return undefined; }
    let cancelled = false;
    const timer = setTimeout(() => {
      api.goalRisk({ current_weight_kg: Number(durationForm.current_weight_kg), target_weight_kg: programTarget, goal_weeks: Number(durationForm.remaining_weeks) || 1 })
        .then((res) => { if (!cancelled) setDurationRisk(res); })
        .catch(() => { if (!cancelled) setDurationRisk(null); });
    }, 300);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [durationOpen, durationForm.current_weight_kg, durationForm.remaining_weeks, programTarget]);
  async function submitDuration() {
    setDurationBusy(true);
    try {
      const res = await api.changeDuration({ current_weight_kg: Number(durationForm.current_weight_kg), remaining_weeks: Number(durationForm.remaining_weeks), accept_risk: durationForm.accept_risk });
      setDurationOpen(false);
      showToast(res.message);
      setRefreshTick((tick) => tick + 1);
    } catch (e) {
      showToast(e.message, 'danger');
    } finally {
      setDurationBusy(false);
    }
  }
  const openDemoPlan = async () => {
    setDemoModal('plan');
    setDemoLoading(true);
    setDemoError('');
    setDemoPlanSummary(null);
    try {
      const summary = await api.currentProgramSummary();
      if (summary?.blocked) {
        setDemoError(summary.message || tr('Hiện chưa xem được tổng kết chương trình.'));
      } else {
        setDemoPlanSummary(summary);
      }
    } catch (e) {
      setDemoError(
        typeof e.detail === 'string'
          ? e.detail
          : (e.message || tr('Chưa có chương trình nào để tính kết quả lộ trình.')),
      );
    } finally {
      setDemoLoading(false);
    }
  };

  const runDemoCheckinPreview = async (payload) => {
    setDemoLoading(true);
    setDemoError('');
    try {
      const result = await api.previewCheckin(payload);
      setDemoCheckin(result);
      setDemoForm({
        actual_weight_kg: String(result.actual_weight_kg),
        actual_activity_level: result.actual_activity_level ?? 3,
        adherence_pct: result.adherence_pct ?? 85,
        notes: result.notes ?? '',
      });
      setDemoEditing(false);
      return result;
    } catch (e) {
      const msg = typeof e.detail === 'string'
        ? e.detail
        : (e.message || tr('Không tính được kết quả check-in từ dữ liệu hiện tại.'));
      setDemoError(msg);
      return null;
    } finally {
      setDemoLoading(false);
    }
  };

  const openDemoCheckin = async () => {
    setDemoModal('checkin');
    setDemoEditing(false);
    setDemoAdjusting(false);
    setDemoFormError('');
    const seedWeight = plan?.current_checkin?.actual_weight_kg
      ?? profileWeight
      ?? plan?.current_checkin?.baseline_weight_kg;
    if (seedWeight == null) {
      setDemoCheckin(null);
      setDemoError(tr('Chưa có dữ liệu cân nặng trong hồ sơ để tính kết quả check-in.'));
      return;
    }
    const seedActivity = plan?.current_checkin?.actual_activity_level ?? 3;
    const seedAdherence = plan?.current_checkin?.adherence_pct ?? 85;
    await runDemoCheckinPreview({
      actual_weight_kg: Number(seedWeight),
      actual_activity_level: Number(seedActivity),
      adherence_pct: Number(seedAdherence),
      notes: plan?.current_checkin?.notes ?? null,
    });
  };

  const handleDemoReopen = () => {
    if (!demoCheckin) return;
    setDemoForm({
      actual_weight_kg: String(demoCheckin.actual_weight_kg ?? ''),
      actual_activity_level: demoCheckin.actual_activity_level ?? 3,
      adherence_pct: demoCheckin.adherence_pct ?? 85,
      notes: demoCheckin.notes ?? '',
    });
    setDemoFormError('');
    setDemoEditing(true);
  };

  const handleDemoSaveEdit = async (event) => {
    event.preventDefault();
    const weight = Number(demoForm.actual_weight_kg);
    if (!Number.isFinite(weight) || weight < 20 || weight > 300) {
      setDemoFormError(tr('Vui lòng nhập cân nặng từ 20 đến 300 kg.'));
      return;
    }
    setDemoFormError('');
    const updated = await runDemoCheckinPreview({
      actual_weight_kg: weight,
      actual_activity_level: Number(demoForm.actual_activity_level),
      adherence_pct: Number(demoForm.adherence_pct),
      notes: String(demoForm.notes || '').trim() || null,
    });
    if (updated) {
      showToast(tr('Đã cập nhật kết quả check-in theo số liệu mới.'));
    }
  };

  const handleDemoDecide = (action) => {
    if (!demoCheckin) return;
    if (action === 'CONTINUE') {
      setDemoCheckin((current) => ({ ...current, decision: 'CONTINUE' }));
      showToast(tr('Đã chọn tiếp tục lộ trình hiện tại (xem trước — không ghi DB).'));
      return;
    }
    if (action === 'APPLY_ADJUSTMENT') {
      const kcal = demoCheckin.proposed_kcal_target;
      setDemoAdjusting(true);
      window.setTimeout(() => {
        setDemoCheckin((current) => ({ ...current, decision: 'APPLY_ADJUSTMENT' }));
        setDemoAdjusting(false);
        showToast(`Đã mô phỏng áp dụng mức ${kcal} kcal/ngày (không ghi DB).`);
      }, 600);
    }
  };

  const durationBlocked = !durationRisk || durationRisk.blocked || (durationRisk.requires_acceptance && !durationForm.accept_risk);
  const needsProfile = error?.includes('hoàn thiện hồ sơ') || error?.includes('cập nhật');

  if (loading) {
    return (
      <div className="max-w-4xl space-y-4" aria-busy="true">
        <div className="h-8 w-56 animate-pulse rounded-sm bg-paper-3" />
        <div className="h-24 animate-pulse rounded-md bg-paper-3" />
        <div className="h-64 animate-pulse rounded-md bg-paper-3" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {mealSwap && (
        <PlanMealSwap key={`${mealSwap.planId}:${mealSwap.date}:${mealSwap.slot}`}
          {...mealSwap} onClose={() => setMealSwap(null)} onApplied={applyMealSwap} />
      )}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
          <h1 className="font-display text-2xl font-bold tracking-tight">{t('Lộ trình cá nhân hóa')}</h1>
          <button
            type="button"
            onClick={() => setHelpOpen(true)}
            className="flex h-8 items-center gap-1.5 rounded-full bg-paper-3 px-2.5 text-xs font-semibold text-ink-2 shadow-xs transition-colors hover:bg-accent-soft hover:text-accent-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
            aria-label={tr("Xem hướng dẫn vận hành lộ trình")}
            title={tr("Cách hoạt động của lộ trình")}
          >
            <HelpCircle size={15} />
            <span className="hidden sm:inline">{tr("Hướng dẫn")}</span>
          </button>
          </div>
          <p className="mt-1 text-sm font-medium text-ink-2">{tr("Kế hoạch dinh dưỡng & tập luyện theo từng đợt")}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {SHOW_DEMO_RESULT_BUTTONS && (
            <>
              <button
                type="button"
                onClick={openDemoPlan}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-md border border-dashed border-accent-strong/60 bg-accent-soft/50 px-3 text-sm font-semibold text-accent-strong transition-colors hover:bg-accent-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
              >
                <Target size={16} />
                {tr("Demo kết quả lộ trình")}
              </button>
              <button
                type="button"
                onClick={openDemoCheckin}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-md border border-dashed border-info/60 bg-info-soft/60 px-3 text-sm font-semibold text-info transition-colors hover:bg-info-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
              >
                <CheckCircle2 size={16} />
                {tr("Demo kết quả đợt check-in")}
              </button>
            </>
          )}
          <Link to="/diary" className="inline-flex min-h-11 items-center rounded-md border border-rule-2 bg-paper-2 px-4 text-sm font-bold hover:bg-paper-3">{tr("Mở nhật ký")}</Link>
          <GenerateButton primary loading={isGenerating || generatorBusy} onClick={openGenerator}>
            {tr(plan?.requires_checkin_decision_before_recreate ? 'Chốt check-in trước' : 'Tạo lộ trình mới')}
          </GenerateButton>
        </div>
      </header>

      {error && (
        <div className="space-y-2">
          <p className="rounded-sm bg-danger-soft px-3 py-2 text-sm text-danger">{tr(error)}</p>
          {needsProfile && (
            <Link to="/profile" className="inline-flex min-h-11 items-center rounded-sm bg-accent-strong px-4 py-2 text-sm font-semibold text-accent-ink">{tr("Cập nhật hồ sơ sức khỏe")}{' '}</Link>
          )}
        </div>
      )}

      {medicalStatus && (medicalStatus.under_medical_control || medicalStatus.needs_medical_review || medicalStatus.access?.reason_code === 'MEDICAL_ACCESS_UNAVAILABLE') && (
        <MedicalReviewBanner
          status={medicalStatus}
          note={medicalNote}
          onChangeNote={setMedicalNote}
          busy={medicalBusy}
          onGrantConsent={handleGrantMedicalConsent}
          onSubmit={handleSubmitMedicalReview}
          onResume={handleMedicalResume}
          onOpenGenerator={openGenerator}
        />
      )}

      {!plan ? (
        <section className="space-y-6 rounded-md bg-paper-2 p-6 sm:p-8 shadow-hairline">
          <div className="border-b border-rule pb-4">
            <h2 className="font-body text-xl font-bold text-ink">{tr("3 bước để nhận lộ trình dinh dưỡng cá nhân")}</h2>
            <p className="mt-1 font-body text-sm text-ink-2">{tr("Hệ thống sẽ thiết kế thực đơn khoa học phù hợp với thể trạng và mục tiêu sức khỏe của bạn.")}{' '}</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Bước 1 */}
            <div className="rounded-lg bg-paper-3 p-5 shadow-hairline flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent-strong text-accent-ink font-bold text-sm">
                    1
                  </span>
                  <span className="rounded-md bg-accent-soft p-2 text-accent-strong">
                    <UserCheck size={18} />
                  </span>
                </div>
                <h3 className="font-body font-bold text-base mb-2 text-ink">{tr("Cập nhật hồ sơ sức khỏe")}</h3>
                <p className="font-body text-sm leading-relaxed text-ink-2">{tr("Khai báo mục tiêu, dị ứng và bệnh lý nền để hệ thống tính calo và loại trừ món không an toàn.")}{' '}</p>
              </div>
              <div className="mt-4 pt-3 border-t border-rule/50">
                <Link to="/profile" className="inline-flex items-center gap-1 font-body text-sm font-semibold text-accent-strong hover:underline">{tr("Kiểm tra hồ sơ")}{' '}<ArrowRight size={14} />
                </Link>
              </div>
            </div>

            {/* Bước 2 */}
            <div className="rounded-lg bg-paper-3 p-5 shadow-hairline flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent-strong text-accent-ink font-bold text-sm">
                    2
                  </span>
                  <span className="rounded-md bg-accent-soft p-2 text-accent-strong">
                    <UtensilsCrossed size={18} />
                  </span>
                </div>
                <h3 className="font-body font-bold text-base mb-2 text-ink">{tr("Tạo lộ trình thực đơn")}</h3>
                <p className="font-body text-sm leading-relaxed text-ink-2">{tr("Bấm nút tạo lộ trình để nhận thực đơn cá nhân hóa kèm gợi ý vận động phù hợp.")}{' '}</p>
              </div>
              <div className="mt-4 pt-3 border-t border-rule/50">
                <span className="font-body text-sm text-ink-2 font-medium">{tr("Thiết kế theo thể trạng")}</span>
              </div>
            </div>

            {/* Bước 3 */}
            <div className="rounded-lg bg-paper-3 p-5 shadow-hairline flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent-strong text-accent-ink font-bold text-sm">
                    3
                  </span>
                  <span className="rounded-md bg-accent-soft p-2 text-accent-strong">
                    <Camera size={18} />
                  </span>
                </div>
                <h3 className="font-body font-bold text-base mb-2 text-ink">{tr("Ghi nhận nhật ký bữa ăn")}</h3>
                <p className="font-body text-sm leading-relaxed text-ink-2">{tr("Chụp hoặc tải ảnh món ăn ở tab Nhật ký. Hệ thống sẽ tự động tính calo và đánh dấu hoàn thành bữa ăn tương ứng.")}{' '}</p>
              </div>
              <div className="mt-4 pt-3 border-t border-rule/50">
                <Link to="/diary" className="inline-flex items-center gap-1 font-body text-sm font-semibold text-accent-strong hover:underline">{tr("Đến trang Nhật ký")}{' '}<ArrowRight size={14} />
                </Link>
              </div>
            </div>
          </div>

          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3">
            <GenerateButton primary loading={isGenerating || generatorBusy} onClick={openGenerator}>{tr("Tạo lộ trình AI ngay")}{' '}</GenerateButton>
          </div>
        </section>
      ) : plan.pending_review ? (
        <section role="status" className="space-y-3 rounded-md bg-paper-2 p-6">
          <h2 className="font-bold text-lg">{tr(PLAN_PENDING_MESSAGE)}</h2>
          <p>AI đã tạo bản nháp. Thực đơn và lịch check-in chỉ được áp dụng sau khi chuyên gia phê duyệt.</p>
          <button className="underline" onClick={() => window.location.reload()}>Kiểm tra trạng thái duyệt</button>
        </section>
      ) : plan.blocked ? (
        <section role="alert" className="space-y-4 rounded-md border border-danger/30 bg-danger-soft p-6 shadow-hairline">
          <div className="space-y-2">
            <h2 className="font-display text-lg font-bold text-danger">{tr("Lộ trình hiện tại đang tạm khóa vì lý do an toàn")}</h2>
            <p className="text-sm font-medium text-ink">{plan.block_message || tr("Hồ sơ sức khỏe của bạn đã thay đổi khiến lộ trình cũ không còn phù hợp.")}</p>
            {plan.warnings?.length > 0 && (
              <WarningList warnings={plan.warnings} showDisclaimer />
            )}
          </div>
          {(!medicalStatus || medicalStatus.access?.can_generate !== false) && (
            <div className="flex flex-wrap gap-3">
              <GenerateButton primary loading={isGenerating || generatorBusy} onClick={openGenerator}>
                {tr("Tạo lại lộ trình")}
              </GenerateButton>
            </div>
          )}
        </section>
      ) : (
        <>
          <PlanDailyNutrition date={todayKey()} refreshKey={`${refreshTick}:${plan.daily_kcal_target}`} />
          <MealSkipWarning refreshKey={refreshTick} onChange={setSkipSafety} />
          <TrainingEnergy energy={plan.training_energy} />
          <TrainingTotals totals={plan.exercise_totals} />

          {plan.warnings?.length > 0 && (
            <section aria-label={tr("Cảnh báo an toàn của thực đơn")} className="space-y-3 rounded-md bg-paper-2 p-5 shadow-hairline">
              <h2 className="font-display font-semibold">{tr("Cảnh báo an toàn")}</h2>
              <WarningList warnings={plan.warnings} showDisclaimer />
            </section>
          )}
          <p className="rounded-sm bg-paper-3 px-3 py-2 text-xs font-medium text-ink-2">{tr("Lưu ý: Không có cảnh báo không chứng minh món ăn không chứa dị nguyên; mức calo trên thực đơn là giá trị ước tính tham khảo.")}{' '}</p>

          {periodDates.length > 0 && (
            <ProgramOverview
              plan={plan}
              today={todayKey()}
              activeDate={activeDate}
              onPick={setActiveDate}
              checkedByDate={checkedByDate}
              statusByDate={statusByDate}
              totalItems={totalItems}
              renderDetail={() => day ? (
                <section className="rounded-md bg-paper p-4 shadow-hairline sm:p-5">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-3">
                      <div>
                        <h3 className="font-display font-semibold">{activeDate === todayKey() ? tr("Hôm nay") : tr("Ngày")} · {fullDateLabel(activeDate)}</h3>
                        <p className="text-sm font-medium text-ink-2">{tr("Thực đơn theo từng ngày và thời lượng đợt đã chọn.")}</p>
                        {lang !== 'vi' && <p className="text-xs text-muted">{tr('Tên có dấu ≈ là máy dịch, tên gốc nằm trong ngoặc.')}</p>}
                        {(day.meals || []).length > 0 && (
                          <p className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-bold text-accent-strong">
                            {tr("Tổng calo thực đơn đề xuất")}: {(day.meals || []).slice(0, 3).reduce((sum, meal) => sum + (Number(meal.kcal) || 0), 0)} kcal
                          </p>
                        )}
                      </div>
                      {completedStreak > 0 && !outsidePeriod && (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-warning-soft px-3 py-1 text-xs font-bold text-warning-strong shadow-xs">{tr("🔥 Chuỗi")}{' '}{completedStreak}{' '}{tr("ngày kiên trì")}{' '}</span>
                      )}
                    </div>
                    {progressStatus === 'COMPLETED' && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-strong">
                        <CheckCircle2 size={14} /> {progressLabel(progressStatus, requiredChecked, totalItems)}
                      </span>
                    )}
                  </div>
                  {outsidePeriod && !futureDate && (
                    <p className="mb-3 flex items-center gap-2 rounded-sm bg-paper-3 px-3 py-2 text-sm font-medium text-ink-2">
                      <LockKeyhole size={15} />{' '}{tr("Ngày này thuộc Đợt đã kết thúc nên chỉ xem lại được.")}{' '}</p>
                  )}
                  {futureDate && (
                    <p className="mb-3 rounded-sm bg-warning-soft px-3 py-2 text-sm text-warning-strong">{tr("Xem trước thực đơn và hoạt động đề xuất. Tiến độ hôm nay không thay đổi.")}</p>
                  )}
                  {pastDate && !periodLocked && !outsidePeriod && (
                    <p className="mb-3 flex items-center gap-2 rounded-sm bg-info-soft px-3 py-2 text-sm text-info">
                      <CalendarClock size={15} />{' '}{tr("Bạn đang cập nhật tiến độ ngày")}{' '}{fullDateLabel(activeDate)}.
                    </p>
                  )}
                  {periodLocked && !outsidePeriod && (
                    <p className="mb-3 flex items-center gap-2 rounded-sm bg-paper-3 px-3 py-2 text-sm font-medium text-ink-2">
                      <LockKeyhole size={15} />{' '}{tr("Đợt này đã khóa nên không còn nhận thay đổi.")}{' '}</p>
                  )}

                  {dayDone && (
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-accent/30 bg-accent-soft/40 p-4 shadow-sm transition-all duration-300">
                      <div className="flex items-center gap-3">
                        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent-strong text-xl text-white shadow-sm">
                          🏆
                        </span>
                        <div>
                          <p className="font-display font-bold text-accent-strong">{tr("Xuất sắc! Đã hoàn thành 100% mục tiêu ngày")}</p>
                          <p className="text-sm font-medium text-ink-2">{coveredBySnacks
                            ? (lang === 'en' ? 'Snacks covered the energy of the meal you skipped.' : lang === 'zh' ? '加餐已补足所跳过正餐的热量。' : 'Bữa phụ đã bù đủ năng lượng cho bữa bạn bỏ.')
                            : tr("Bạn đã hoàn thành đủ các bữa ăn và bài tập thể dục theo lộ trình hôm nay.")}</p>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={fireConfetti}
                        className="shrink-0 rounded-full bg-accent-strong px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition-transform duration-short hover:scale-105 active:scale-95"
                      >{tr("🎉 Ăn mừng!")}{' '}</button>
                    </div>
                  )}

                  <p className="mb-3 flex items-start gap-2 rounded-md bg-accent-soft px-3 py-2 text-sm text-ink-2">
                    <Lightbulb size={16} className="mt-0.5 shrink-0 text-accent-strong" aria-hidden="true" />
                    <span>
                      <span className="font-semibold text-ink">{tr("Mẹo:")}</span>{' '}{tr("Khi bạn ghi món ăn hoặc buổi tập trong")}{' '}
                      <Link to="/diary" className="font-semibold text-accent-strong hover:underline">{tr("Nhật ký")}</Link>{' '}{day.training ? "hàng ngày. Bạn đã chọn tập nâng cao: vận động thường được thay bằng buổi tập từng hiệp; đạt kcal không thay cho hoàn thành các bài." : tr("hàng ngày, Lộ trình sẽ tự đánh dấu bữa ăn, và tự đánh dấu vận động khi buổi tập đủ kcal của bài tập hôm đó.")}{' '}</span>
                  </p>
                  <p className="mb-3 text-xs text-muted">{tr('Bữa phụ không bắt buộc; bỏ qua không ảnh hưởng kết quả hoàn thành ngày.')}</p>
                  <ol className="relative space-y-1 border-l-2 border-rule-2 pl-5 marker:content-none">
                    {(day.meals || []).slice(0, 3).map((meal, index) => (
                      <ProgressItem
                        key={`meal:${index}`}
                        icon={mealIcon(meal.type)}
                        checked={checkedItems.includes(`meal:${index}`)}
                        fromDiary={checkedItems.includes(`meal:${index}`) && diaryItems.includes(`meal:${index}`)}
                        disabled={progressLocked}
                        onToggle={() => toggleItem(`meal:${index}`)}
                        title={localizeFoodName(meal.name, lang)}
                        tag={meal.optional || /phụ|snack/i.test(meal.type || '') ? tr('Bữa phụ · tùy chọn') : localizePlanText(meal.type, lang)}
                        trailing={`${meal.kcal} kcal`}
                        meal={meal}
                        extra={<LoggedPlanMeal meals={actualMeals.filter(row => row.meal_type === ['BREAKFAST', 'LUNCH', 'DINNER'][index])} />}
                        skipped={(skippedByDate[activeDate] || []).includes(`meal:${index}`)}
                        skipBlocked={skipSafety?.blocked}
                        onSkip={index < 3 && !progressLocked && !checkedItems.includes(`meal:${index}`) && activeDate <= todayKey() ? () => toggleSkip(index) : null}
                        onSwap={index < 3 && canSwapMeal && !progressBusy && !checkedItems.includes(`meal:${index}`)
                          ? () => setMealSwap({ planId: plan.id, date: activeDate, slot: index }) : null}
                      />
                    ))}
                    {!day.training && day.exercise && day.exercise.type === 'REST' && <PlanRestDay />}
                    {!day.training && day.exercise && day.exercise.type !== 'REST' && (() => {
                      const burnedToday = burnedByDate[activeDate] || 0;
                      const syncedFromDiary = checkedItems.includes('exercise')
                        && (diaryItems.includes('exercise') || (exercise.calories > 0 && burnedToday >= exercise.calories));
                      const progressHint = exercise.calories > 0
                        ? trf('Đã đốt {0} / {1} kcal mục tiêu hôm nay', Math.round(burnedToday), Math.round(exercise.calories))
                        : burnedToday > 0
                        ? trf('Đã đốt {0} kcal hôm nay', Math.round(burnedToday))
                        : null;
                      return (
                        <ProgressItem
                          icon={Footprints}
                          checked={checkedItems.includes('exercise')}
                          fromDiary={syncedFromDiary}
                          subtitle={progressHint}
                          disabled={progressLocked}
                          onToggle={() => toggleItem('exercise')}
                          title={localizeFoodName(exercise.name, lang)}
                          tag={day.exercise.optional ? tr('Tập nhẹ (không bắt buộc)') : tr("Vận động")}
                          extra={<PlanExerciseDetails exercise={day.exercise} sources={plan.content?.exercise_meta?.sources} />}
                          trailing={[
                            exercise.duration ? trf('{0} phút', exercise.duration) : null,
                            exercise.calories ? `${exercise.calories} kcal` : null,
                          ].filter(Boolean).join(' · ')}
                          exercise
                        />
                      );
                    })()}
                  </ol>
                  {day.training && <div className="mt-3 space-y-2 rounded-md border border-accent-strong bg-accent-soft p-3 text-sm text-ink-2">
                    <p className="font-semibold text-ink">Luyện tập nâng cao · {day.training.label}</p>
                    <p>{day.training.replacement_notice}</p>
                    <p>{day.training.sets_done}/{day.training.sets_total} hiệp {day.training.session ? `· ${day.training.session.focus}` : '· Hôm nay là ngày nghỉ, không cần hoàn thành bài tập.'}</p>
                    <Link to="/training" className="inline-flex min-h-11 items-center font-semibold text-accent-strong">Mở buổi tập từng hiệp →</Link>
                  </div>}
                  <TrainingProgressSummary summary={plan.training_summary} />
                  <TrainingEntry />

                  {activeDate && !outsidePeriod && !futureDate && (
                    <PlanSnacks key={`${plan.id}:${activeDate}:${refreshTick}`} planId={plan.id} date={activeDate}
                      editable={!periodLocked}
                      onChanged={() => api.activePlan().then((updated) => { hydratePlan(updated, { preserveLocal: true }); setRefreshTick((n) => n + 1); }).catch(() => {})} />
                  )}

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-md border border-rule-2 bg-paper-2 px-4 py-3 text-sm text-ink-2">
                    <span className="flex items-center gap-2">
                      <MessageSquare size={16} className="shrink-0 text-accent-strong" aria-hidden="true" />{tr("Bạn muốn đổi món hoặc cần tư vấn thêm về thực đơn hôm nay?")}{' '}</span>
                    <Link to="/chat" className="inline-flex min-h-11 items-center gap-1 font-semibold text-accent-strong hover:underline">{tr("Hỏi Trợ lý AI ngay")}{' '}<ArrowRight size={14} />
                    </Link>
                  </div>

                  <div className="mt-5 flex flex-wrap justify-end gap-2 border-t border-rule-2 pt-4">
                    <Btn variant="ghost" disabled={progressBusy || progressLocked || checkedItems.length === 0} onClick={() => runProgress('reset')}>
                      <RotateCcw size={15} />{' '}{tr("Đặt lại")}{' '}</Btn>
                    <Btn disabled={progressBusy || progressLocked} onClick={() => runProgress('save')}>
                      <Save size={15} /> {progressStatus === 'COMPLETED' ? tr("Lưu thay đổi") : tr("Lưu tiến độ")}
                    </Btn>
                    {progressStatus !== 'COMPLETED' && (
                      <Btn variant="primary" disabled={progressBusy || progressLocked} onClick={requestComplete}>
                        <CheckCircle2 size={15} />{' '}{tr("Ghi nhận ngày")}{' '}</Btn>
                    )}
                  </div>
                </section>
              ) : (
                <p role="status" className="rounded-md bg-paper-2 p-4 text-sm text-ink-2">
                  {tr("Chưa có thực đơn hoặc hoạt động cho ngày này.")}
                </p>
              )}
            />
          )}

          <ProgramSummary plan={plan} profileWeight={profileWeight} />
          {durationChange && (
            <p role="status" className={`rounded-md p-3 text-sm font-medium ${durationChange.status === 'APPLIED' ? 'bg-accent-soft text-ink' : 'bg-warning-soft text-warning-strong'}`}>
              {trf(DURATION_CHANGE_TEXT[durationChange.status] || DURATION_CHANGE_TEXT.FAILED,
                durationChange.from_date.split('-').reverse().join('/'), durationChange.kcal_before, durationChange.kcal_after)}
            </p>
          )}
          {plan.program?.status === 'ACTIVE' && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-paper-2 p-3 text-sm">
              <span className="text-ink-2">
                {plan.program.target_weight_kg != null
                  ? `${tr("Mục tiêu")}: ${plan.program.start_weight_kg ?? '?'} → ${plan.program.target_weight_kg} kg · ${plan.program.goal_weeks ?? '?'} ${tr("tuần")}`
                  : tr("Kết thúc sớm hoặc hoàn thành chương trình sẽ cần nhập cân nặng hiện tại.")}
              </span>
              <span className="flex flex-wrap items-center gap-2">
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${plan.program.approval_status === 'PENDING' ? 'bg-warning-soft text-warning-strong' : 'bg-accent-soft text-accent-strong'}`}>
                  {plan.program.approval_status === 'PENDING' ? tr('Chờ duyệt') : tr('Đã duyệt')}
                </span>
                {plan.program.target_weight_kg != null && plan.program.change_status !== 'PENDING' && (
                  <Btn variant="subtle" size="md" onClick={() => { setDurationForm({ current_weight_kg: profileWeight ?? '', remaining_weeks: 8, accept_risk: false }); setDurationOpen(true); }}>
                    {tr("Đổi thời gian")}
                  </Btn>
                )}
                <Btn variant="danger-subtle" size="md" onClick={() => { setFinishWeight(profileWeight ?? ''); setFinishWarning(''); setFinishOpen(true); }}>
                  {tr("Kết thúc chương trình")}
                </Btn>
              </span>
            </div>
          )}
          <div ref={checkinRef} tabIndex={-1} className="scroll-mt-4">
            {plan.requires_checkin_decision_before_recreate && (
              <p className="mb-3 rounded-md bg-warning-soft p-3 text-sm font-medium text-warning-strong">
                {tr('Xem kết quả check-in và chọn quyết định trước khi tạo lộ trình mới.')}
              </p>
            )}
            <CheckinPanel
              checkin={plan.current_checkin}
              onChanged={() => { fetchPlan(); fetchHistory(); }}
              onError={setError}
            />
          </div>

          {plan.program?.status === 'COMPLETED' && (
            <ProgramCompletion
              plan={plan}
              extendMonths={extendMonths}
              setExtendMonths={setExtendMonths}
              extending={extending}
              onExtend={extendProgram}
              onNew={openGenerator}
            />
          )}

          {history.length > 0 && <CheckinHistory items={history} />}
        </>
      )}

      <Modal
        open={Boolean(demoModal)}
        onClose={() => setDemoModal(null)}
        icon={demoModal === 'checkin' ? <CheckCircle2 size={20} /> : <Target size={20} />}
        title={demoModal === 'checkin'
          ? tr("Demo kết quả đợt check-in")
          : tr("Demo kết quả lộ trình")}
        footer={(
          <Btn variant="primary" onClick={() => setDemoModal(null)}>{tr("Đóng")}</Btn>
        )}
      >
        <div className="space-y-4">
          <p className="rounded-md bg-info-soft px-3 py-2 text-xs font-medium text-info">
            {tr("Tính trực tiếp từ dữ liệu hiện tại và bộ quy tắc của hệ thống.")}
          </p>
          {demoLoading && (
            <div className="flex items-center justify-center gap-2 py-8 text-sm text-ink-2">
              <RefreshCw size={16} className="animate-spin" />
              {tr("Đang tính từ dữ liệu thật…")}
            </div>
          )}
          {!demoLoading && demoError && (
            <p className="rounded-md bg-danger-soft px-3 py-2.5 text-sm font-medium text-danger">
              {demoError}
            </p>
          )}
          {!demoLoading && demoModal === 'plan' && demoPlanSummary && (
            <ProgramCompletion
              plan={{
                program: plan?.program || { duration_months: 1, custom_schedule: true, status: 'COMPLETED' },
                program_summary: demoPlanSummary,
              }}
              extendMonths={1}
              setExtendMonths={() => {}}
              extending={false}
              onExtend={() => {}}
              onNew={() => {}}
              previewMode
            />
          )}
          {!demoLoading && demoModal === 'checkin' && demoCheckin && CheckinResult && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-semibold text-ink">
                  {tr("Theo dõi Đợt")} {demoCheckin.period_number} · {demoCheckin.period_days || 14} {tr("ngày")}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={openDemoCheckin}
                    className="inline-flex items-center gap-1 rounded-full border border-rule-2 bg-paper-2 px-2.5 py-1 text-xs font-semibold text-ink-2 hover:bg-paper-3"
                  >
                    <RotateCcw size={12} />
                    {tr("Tải lại từ dữ liệu thật")}
                  </button>
                  <span className="rounded-full bg-paper-3 px-3 py-1 text-xs font-semibold text-ink-2">
                    {demoEditing ? tr("Đang sửa số liệu") : tr("Đã tính")}
                  </span>
                </div>
              </div>

              {demoEditing ? (
                <form onSubmit={handleDemoSaveEdit} className="space-y-3 rounded-md bg-paper-3/60 p-4">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="flex flex-col gap-1 text-sm font-medium text-ink-2">
                      {tr("Cân nặng thực tế (kg)")}
                      <input
                        type="number"
                        min="20"
                        max="300"
                        step="0.1"
                        required
                        value={demoForm.actual_weight_kg}
                        onChange={(e) => setDemoForm((f) => ({ ...f, actual_weight_kg: e.target.value }))}
                        className="min-h-11 rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink shadow-hairline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                      />
                    </label>
                    <label className="flex flex-col gap-1 text-sm font-medium text-ink-2">
                      {tr("Mức vận động thực tế")}
                      <select
                        value={demoForm.actual_activity_level}
                        onChange={(e) => setDemoForm((f) => ({ ...f, actual_activity_level: Number(e.target.value) }))}
                        className="min-h-11 rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink shadow-hairline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                      >
                        <option value={1}>{tr("1 · Ít vận động")}</option>
                        <option value={2}>{tr("2 · Vận động nhẹ")}</option>
                        <option value={3}>{tr("3 · Vận động vừa")}</option>
                        <option value={4}>{tr("4 · Vận động nhiều")}</option>
                        <option value={5}>{tr("5 · Rất năng động")}</option>
                      </select>
                    </label>
                  </div>
                  <label className="flex flex-col gap-1 text-sm font-medium text-ink-2">
                    {tr("Mức tuân thủ lộ trình (%)")}
                    <select
                      value={demoForm.adherence_pct}
                      onChange={(e) => setDemoForm((f) => ({ ...f, adherence_pct: Number(e.target.value) }))}
                      className="min-h-11 rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink shadow-hairline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                    >
                      <option value={30}>30% · {tr("Chưa theo được")}</option>
                      <option value={50}>50% · {tr("Theo một phần")}</option>
                      <option value={70}>70% · {tr("Khá đều")}</option>
                      <option value={85}>85% · {tr("Rất tốt")}</option>
                      <option value={95}>95% · {tr("Gần như tuyệt đối")}</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-1 text-sm font-medium text-ink-2">
                    {tr("Ghi chú · không bắt buộc")}
                    <textarea
                      rows={2}
                      maxLength={1000}
                      value={demoForm.notes}
                      onChange={(e) => setDemoForm((f) => ({ ...f, notes: e.target.value }))}
                      className="rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink shadow-hairline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                    />
                  </label>
                  {demoFormError && (
                    <p className="rounded-sm bg-danger-soft px-3 py-2 text-xs font-medium text-danger">{demoFormError}</p>
                  )}
                  <div className="flex flex-wrap justify-end gap-2">
                    <Btn type="button" variant="ghost" onClick={() => setDemoEditing(false)}>{tr("Hủy")}</Btn>
                    <Btn type="submit" variant="primary">{tr("Lưu & xem lại kết quả")}</Btn>
                  </div>
                </form>
              ) : (
                <>
                  <CheckinResult
                    checkin={demoCheckin}
                    busy={demoAdjusting}
                    adjusting={demoAdjusting}
                    onDecide={handleDemoDecide}
                    onReopen={handleDemoReopen}
                  />
                  {demoCheckin.decision && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-accent-soft px-3 py-2.5 text-sm font-medium text-accent-strong">
                      <span>
                        {demoCheckin.decision === 'APPLY_ADJUSTMENT'
                          ? `Đã mô phỏng áp dụng mức ${demoCheckin.proposed_kcal_target} kcal/ngày (không ghi DB).`
                          : tr('Đã chọn tiếp tục lộ trình hiện tại (không ghi DB).')}
                      </span>
                      <button
                        type="button"
                        onClick={handleDemoReopen}
                        className="rounded-md bg-paper-2 px-2.5 py-1 text-xs font-semibold text-accent-strong shadow-hairline hover:bg-paper-3"
                      >
                        {tr("Sửa lại số liệu")}
                      </button>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      </Modal>

      <Modal
        open={durationOpen}
        onClose={() => !durationBusy && setDurationOpen(false)}
        icon={<CalendarClock size={20} />}
        title={tr("Đổi thời gian lộ trình")}
        footer={(
          <>
            <Btn variant="ghost" disabled={durationBusy} onClick={() => setDurationOpen(false)}>{tr("Hủy")}</Btn>
            <Btn variant="primary" disabled={durationBusy || durationBlocked} onClick={submitDuration}>{tr("Gửi Expert duyệt")}</Btn>
          </>
        )}
      >
        <div className="space-y-3 text-sm">
          <dl className="grid grid-cols-2 gap-3 rounded-sm bg-paper-3 p-3">
            <div>
              <dt className="text-xs text-ink-2">{tr("Mục tiêu hiện tại")}</dt>
              <dd className="font-semibold text-ink">{tr(GOAL_INFO[plan?.goal]?.label || plan?.goal)}</dd>
            </div>
            <div>
              <dt className="text-xs text-ink-2">{tr("Cân nặng đầu → mục tiêu")}</dt>
              <dd className="font-semibold text-ink">{plan?.program?.start_weight_kg ?? '?'} → {programTarget ?? '?'} kg</dd>
            </div>
          </dl>
          <p className="text-ink-2">{tr("Mục tiêu giữ nguyên. Nhập lại cân nặng hiện tại để hệ thống cộng dồn tiến độ và tính lại cho thời gian còn lại. Trong lúc chờ duyệt bạn vẫn chạy lộ trình hiện tại.")}</p>
          <label className="block space-y-1">
            <span className="font-medium text-ink">{tr("Cân nặng hiện tại (kg)")}</span>
            <Field type="number" inputMode="decimal" min="20" max="300" step="0.1" value={durationForm.current_weight_kg}
              onChange={(e) => setDurationForm((f) => ({ ...f, current_weight_kg: e.target.value, accept_risk: false }))} />
          </label>
          <label className="block space-y-1">
            <span className="font-medium text-ink">{tr("Số tuần còn lại")}</span>
            <Field type="number" inputMode="numeric" min="1" max="52" step="1" value={durationForm.remaining_weeks}
              onChange={(e) => setDurationForm((f) => ({ ...f, remaining_weeks: e.target.value, accept_risk: false }))} />
          </label>
          {durationRisk && (
            <div className={`space-y-2 rounded-sm p-3 ${durationRisk.level === 'RED' ? 'bg-danger-soft text-danger' : durationRisk.level === 'YELLOW' ? 'bg-warning-soft text-warning-strong' : 'bg-accent-soft text-ink'}`}>
              <p>{tr("Gợi ý hệ thống:")} {tr("tối thiểu")} {durationRisk.recommended_weeks} {tr("tuần")} ({durationRisk.weekly_rate_kg} kg/{tr("tuần")})</p>
              {durationRisk.messages.map((message) => <p key={message}>{message}</p>)}
              {durationRisk.level !== 'GREEN' && <p className="flex flex-wrap gap-3">{[...durationRisk.sources, 'duration-change'].map((id) => <SourceButton key={id} sourceId={id} />)}</p>}
              {durationRisk.level === 'YELLOW' && (
                <label className="flex cursor-pointer items-start gap-2 font-medium">
                  <input type="checkbox" className="mt-1" checked={durationForm.accept_risk} onChange={(e) => setDurationForm((f) => ({ ...f, accept_risk: e.target.checked }))} />
                  <span>{tr("Tôi chấp nhận rủi ro")}</span>
                </label>
              )}
              {durationRisk.level === 'RED' && <p className="font-semibold">{tr("Mức đỏ: không thể đổi thời gian.")}</p>}
            </div>
          )}
        </div>
      </Modal>
      <Modal
        open={finishOpen}
        onClose={() => !finishBusy && setFinishOpen(false)}
        icon={<CheckCircle2 size={20} />}
        title={tr("Kết thúc chương trình")}
        footer={(
          <>
            <Btn variant="ghost" disabled={finishBusy} onClick={() => setFinishOpen(false)}>{tr("Hủy")}</Btn>
            {finishWarning
              ? <Btn variant="danger" disabled={finishBusy} onClick={() => finishProgram(true)}>{tr("Vẫn dừng")}</Btn>
              : <Btn variant="primary" disabled={finishBusy || !(Number(finishWeight) >= 20) || (
                  (() => {
                    const ref = Number(profileWeight ?? plan?.program_summary?.start_weight_kg ?? 0);
                    return ref > 0 && Math.abs(Number(finishWeight) - ref) / ref > 0.20;
                  })()
                )} onClick={() => finishProgram(false)}>{tr("Xác nhận")}</Btn>}
          </>
        )}
      >
        <div className="space-y-3 text-sm">
          <label className="block space-y-1">
            <span className="font-medium text-ink">{tr("Cân nặng hiện tại (kg)")}</span>
            <Field type="number" inputMode="decimal" min="20" max="300" step="0.1" value={finishWeight}
              onChange={(e) => { setFinishWeight(e.target.value); setFinishWarning(''); }} />
          </label>
          {(() => {
            const ref = Number(profileWeight ?? plan?.program_summary?.start_weight_kg ?? 0);
            const cur = Number(finishWeight);
            if (!finishWarning && ref > 0 && cur >= 20 && cur <= 300) {
              const delta = cur - ref;
              const pct = Math.abs(delta) / ref;
              if (pct > 0.20) {
                return (
                  <p className="rounded-sm bg-danger-soft px-3 py-2 font-medium text-danger">
                    {`Cân nặng chênh lệch ${delta > 0 ? '+' : ''}${delta.toFixed(1)} kg (${(pct * 100).toFixed(1)}%) so với mức gần nhất ${ref.toFixed(1)} kg (vượt ngưỡng 20%). Vui lòng kiểm tra lại số liệu.`}
                  </p>
                );
              }
              if (pct > 0.04) {
                return (
                  <p className="rounded-sm bg-warning-soft px-3 py-2 font-medium text-warning-strong">
                    {`Cảnh báo: Cân nặng thay đổi ${delta > 0 ? '+' : ''}${delta.toFixed(1)} kg (${(pct * 100).toFixed(1)}%) so với mức gần nhất ${ref.toFixed(1)} kg — vượt ngưỡng an toàn 4%. Vui lòng kiểm tra lại số liệu trước khi xác nhận.`}
                  </p>
                );
              }
            }
            return null;
          })()}
          {finishWarning && <div className="space-y-1 rounded-sm bg-warning-soft px-3 py-2 font-medium text-warning-strong"><p>{finishWarning}</p><SourceButton sourceId="goal-progress" /></div>}
        </div>
      </Modal>
      <Modal
        open={generatorOpen}
        onClose={() => !generatorBusy && setGeneratorOpen(false)}
        icon={<CalendarClock size={20} />}
        title={plan?.status === 'ACTIVE' ? tr("Bắt đầu chương trình mới") : tr("Tạo chương trình cá nhân hóa")}
        footer={(
          <>
            <Btn variant="ghost" disabled={generatorBusy} onClick={() => setGeneratorOpen(false)}>{tr("Hủy")}</Btn>
            <Btn variant="primary" disabled={generatorBusy || !generatorValid || riskBlocked || !healthConfirmed || (profileGoal === 'MEDICAL' && (!planMedicalConsent || !medicalDocuments.length))} onClick={submitGenerator}>
              {generatorBusy ? <RefreshCw size={15} className="animate-spin" /> : <CalendarClock size={15} />}{tr("Xác nhận tạo")}{' '}</Btn>
          </>
        )}
      >
        <div className="space-y-4">
          {healthForm && <PlanHealthSetup value={healthForm} onChange={value=>{setHealthForm(value);if(value.goal!==profileGoal)setRiskResult(null);setProfileGoal(value.goal);setGeneratorForm(f=>({...f,accept_risk:false}));}} conditions={healthCatalog.conditions} allergens={healthCatalog.allergens} disabled={generatorBusy} lockedGoal={plan?.status === 'ACTIVE'} confirmed={healthConfirmed} onConfirmed={setHealthConfirmed} />}
          <label className={`flex cursor-pointer items-start gap-3 rounded-lg border p-5 transition-colors ${enableAdvanced ? 'border-accent-strong bg-accent-soft' : 'border-rule-2 hover:border-accent-strong/60'}`}>
            <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-[var(--color-accent-strong)]" checked={enableAdvanced} disabled={generatorBusy} onChange={e=>setEnableAdvanced(e.target.checked)} />
            <span className="min-w-0">
              <span className="inline-flex items-center gap-2 text-base font-semibold text-ink">
                {tr('Kích hoạt luyện tập nâng cao')}
                <span tabIndex={0} role="img"
                  aria-label={tr('Luyện tập nâng cao thay vận động thường bằng buổi tập theo từng hiệp. Ở chế độ thường, chỉ cần đạt kcal vận động là tính hoàn thành ngày; ở chế độ nâng cao, phải hoàn thành các bài tập của buổi thì ngày mới được tính đạt (đạt kcal không thay cho hoàn thành bài). Có thể tắt bất cứ lúc nào; buổi đã ghi vẫn giữ trong Nhật ký.')}
                  title={tr('Luyện tập nâng cao thay vận động thường bằng buổi tập theo từng hiệp (có bài, số hiệp, nhóm cơ). Ở chế độ thường, chỉ cần đạt kcal vận động là tính hoàn thành ngày; ở chế độ nâng cao, phải hoàn thành các bài tập của buổi thì ngày mới được tính đạt — đạt kcal không thay cho hoàn thành bài. Có thể tắt bất cứ lúc nào; buổi đã ghi vẫn giữ trong Nhật ký.')}
                  className="grid h-5 w-5 cursor-help place-items-center rounded-full bg-accent-strong text-xs font-bold text-white">?</span>
              </span>
              <span className="mt-1.5 block text-sm text-ink-2">{tr('Thay vận động thường bằng buổi tập theo từng hiệp; cần hoàn thành bài tập để tính đạt ngày. Bật với cấu hình mặc định, bạn có thể tùy chỉnh sau tại trang Luyện tập.')}</span>
            </span>
          </label>
          {profileGoal === 'MEDICAL' && <div className="space-y-2 rounded-lg bg-accent-soft p-4 text-sm"><Link to="/medical-documents" className="font-semibold underline">{tr('Tải và kiểm tra hồ sơ y tế')}</Link><label className="flex gap-2"><input type="checkbox" checked={planMedicalConsent} onChange={e=>setPlanMedicalConsent(e.target.checked)} />{tr('Tôi đồng ý cho Expert xem hồ sơ y tế để lập lộ trình.')}</label><p>{tr('Cần tải hồ sơ y tế và đồng ý cho Expert xem trước khi chọn chỉ định y tế.')}</p></div>}
          {medicalDocuments.length > 0 && <fieldset disabled={generatorBusy} className="space-y-3 rounded-lg border border-rule-2 bg-accent-soft p-4 text-sm">
            <legend className="font-semibold">{tr('Tham khảo hồ sơ y tế')}</legend>
            <p>{tr('Bạn đang có hồ sơ y tế, bạn có muốn sử dụng để tham khảo khi tạo lộ trình không?')}</p>
            <p className="text-xs text-ink-2">{tr('Chọn hồ sơ đang áp dụng; bỏ chọn để tạm ngưng tham khảo. Chỉ định y tế còn hiệu lực vẫn được giữ.')}</p>
            {medicalDocuments.map((doc,index) => <label key={doc.id} className="flex items-start gap-2"><input type="checkbox" checked={selectedMedicalIds.includes(doc.id)} onChange={e => setSelectedMedicalIds(ids => e.target.checked ? [...ids,doc.id] : ids.filter(id => id!==doc.id))} /><span>{tr('Tệp')} {index+1} · {new Date(doc.created_at).toLocaleDateString('vi-VN')} · {tr(selectedMedicalIds.includes(doc.id) ? 'Đang áp dụng' : 'Ngừng áp dụng')}</span></label>)}
          </fieldset>}
          {plan?.status === 'ACTIVE' && (
            <p className="rounded-sm bg-warning-soft px-3 py-2 text-warning-strong">{tr("Chương trình hiện tại tiếp tục được áp dụng. Bản nháp AI chỉ thay thế chương trình này sau khi Expert phê duyệt.")}{' '}</p>
          )}
          <div className="rounded-md bg-paper-3 p-3.5 text-sm">
            <div className="flex items-center justify-between gap-2">
              <span className="min-w-0 font-semibold text-ink">{tr("Chỉ số từ Hồ sơ sức khỏe")}</span>
              <Link
                to="/profile"
                onClick={() => setGeneratorOpen(false)}
                className="shrink-0 whitespace-nowrap text-xs font-semibold text-accent-strong hover:underline"
              >{tr("Cập nhật trong Hồ sơ")}{' '}</Link>
            </div>
            {generatorValid ? (
              <div className="mt-2 grid grid-cols-2 gap-2 text-center">
                <div className="rounded-sm bg-paper-2 p-2">
                  <span className="block text-xs text-muted">{tr("Chiều cao")}</span>
                  <strong className="text-ink">{generatorForm.height_cm} cm</strong>
                </div>
                <div className="rounded-sm bg-paper-2 p-2">
                  <span className="block text-xs text-muted">{tr("Cân nặng")}</span>
                  <strong className="text-ink">{generatorForm.weight_kg} kg</strong>
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-danger">{tr("Hồ sơ của bạn chưa có đủ chiều cao hoặc cân nặng hợp lệ. Vui lòng cập nhật trong Hồ sơ trước khi tạo lộ trình.")}{' '}</p>
            )}
          </div>
          {usesTarget && (
            <div className="space-y-3 rounded-md border border-rule-2 p-3.5">
              <label className="block space-y-1">
                <span className="font-medium text-ink">{tr("Cân nặng mục tiêu (kg)")}</span>
                <Field type="number" inputMode="decimal" min="20" max="300" step="0.1" value={generatorForm.target_weight_kg}
                  onChange={(e) => setGeneratorForm((f) => ({ ...f, target_weight_kg: e.target.value, accept_risk: false }))}
                  placeholder={profileGoal === 'LOSE_WEIGHT' ? tr("Thấp hơn cân nặng hiện tại") : tr("Cao hơn cân nặng hiện tại")} />
              </label>
              <label className="block space-y-1">
                <span className="font-medium text-ink">{tr("Thời gian mong muốn (tuần, tối thiểu 1)")}</span>
                <Field type="number" inputMode="numeric" min="1" max="52" step="1" value={generatorForm.goal_weeks}
                  onChange={(e) => setGoalWeeks(e.target.value)} />
              </label>
              {riskError && <p className="text-sm text-danger">{riskError}</p>}
              {riskResult && (
                <div aria-live="polite" className={`space-y-2 rounded-sm p-3 text-sm ${riskResult.level === 'RED' ? 'bg-danger-soft text-danger' : riskResult.level === 'YELLOW' ? 'bg-warning-soft text-warning-strong' : 'bg-accent-soft text-ink'}`}>
                  <p>
                    <strong>{tr("Gợi ý hệ thống:")}</strong>{' '}{tr("tối thiểu")}{' '}{riskResult.recommended_weeks}{' '}{tr("tuần")}{' '}({riskResult.weekly_rate_kg} kg/{tr("tuần")}).{' '}
                    {riskResult.level === 'GREEN' && tr("Mức độ phù hợp.")}
                    {goalWeeks < riskResult.recommended_weeks && (
                      <button type="button" className="ml-1 font-semibold underline" onClick={() => setGoalWeeks(riskResult.recommended_weeks)}>{tr("Dùng gợi ý")}</button>
                    )}
                  </p>
                  {riskResult.messages.map((message) => <p key={message}>{message}</p>)}
                  {riskResult.level !== 'GREEN' && (
                    <p className="flex flex-wrap gap-3">{riskResult.sources.map((id) => <SourceButton key={id} sourceId={id} />)}</p>
                  )}
                  {riskResult.level === 'YELLOW' && (
                    <label className="flex cursor-pointer items-start gap-2 font-medium">
                      <input type="checkbox" className="mt-1" checked={generatorForm.accept_risk}
                        onChange={(e) => setGeneratorForm((f) => ({ ...f, accept_risk: e.target.checked }))} />
                      <span>{tr("Tôi chấp nhận rủi ro")}</span>
                    </label>
                  )}
                  {riskResult.level === 'RED' && <p className="font-semibold">{tr("Mức đỏ: hệ thống không cho tạo lộ trình. Hãy tăng số tuần hoặc điều chỉnh cân nặng mục tiêu.")}</p>}
                </div>
              )}
              <p className="text-xs text-muted">{tr("Lịch dự kiến:")}{' '}{generatorForm.goal_weeks}{' '}{tr("tuần")} ≈ {generatorForm.duration_months * 30} {tr("ngày")}</p>
            </div>
          )}
          {!usesTarget && <label className="block space-y-1">
            <span className="font-medium text-ink">{t('Thời lượng chương trình')}</span>
            <Select value={generatorForm.duration_months}
              onChange={(event) => setGeneratorForm((form) => ({ ...form, duration_months: Number(event.target.value), checkin_count: Number(event.target.value) * 2 }))}
              className="w-full">
              {Array.from({ length: 12 }, (_, index) => index + 1).map((month) => (
                <option key={month} value={month}>{month}{' '}{tr("tháng ·")}{' '}{month * 30}{' '}{tr("ngày")}</option>
              ))}
            </Select>
            <span className="text-sm font-medium text-ink-2">{tr("Mỗi tháng quy ước 30 ngày.")}</span>
          </label>}
          <label className="block space-y-1">
            <span className="font-medium text-ink">{t('Số đợt Check-in')}</span>
            <Select className="w-full" value={generatorForm.checkin_count} onChange={e => setGeneratorForm(f => ({ ...f, checkin_count: Number(e.target.value) }))}>
              {Array.from({length: Math.floor(generatorForm.duration_months * 30 / 7) - generatorForm.duration_months + 1}, (_, i) => i + generatorForm.duration_months).map(n => <option key={n} value={n}>{n}{' '}{tr("đợt")}</option>)}
            </Select>
            <span className="text-sm text-muted">{tr("Mỗi đợt từ 7–30 ngày, hệ thống chia đều và phân bổ ngày dư.")}</span>
          </label>
          <div className="rounded-lg bg-accent-soft p-3 text-sm text-ink" aria-live="polite">
            <strong>{tr("Lịch dự kiến:")}{' '}{generatorForm.duration_months * 30}{' '}{tr("ngày /")}{' '}{generatorForm.checkin_count}{' '}{tr("đợt")}</strong>
            <div className="mt-2 flex max-h-32 flex-wrap gap-2 overflow-y-auto">
              {Array.from({length: generatorForm.checkin_count}, (_,i) => <span key={i} className="rounded-md bg-paper-2 px-2 py-1">{tr("Đợt")}{' '}{i+1}: {Math.floor(generatorForm.duration_months*30/generatorForm.checkin_count) + (i < generatorForm.duration_months*30%generatorForm.checkin_count ? 1 : 0)}{' '}{tr("ngày")}</span>)}
            </div>
          </div>
          <GoalProjection projection={modalProjection} />
          <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-rule-2 bg-paper-3 p-4 text-sm">
            <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-accent-strong)]" checked={healthConfirmed} disabled={generatorBusy} onChange={e=>setHealthConfirmed(e.target.checked)} />
            <span className="font-medium text-ink">{tr('Tôi đã kiểm tra mục tiêu, bệnh nền, dị ứng và sở thích. Để trống danh sách nếu không có.')}</span>
          </label>
        </div>
      </Modal>
      <Modal
        open={!!missingItems}
        onClose={() => setMissingItems(null)}
        icon={<CheckCircle2 size={20} />}
        tone="warning"
        title={tr("Vẫn còn mục chưa hoàn thành")}
        footer={(
          <>
            <Btn variant="ghost" onClick={() => setMissingItems(null)}>{tr("Quay lại đánh dấu")}</Btn>
            <Btn variant="primary" onClick={() => { setMissingItems(null); runProgress('complete'); }}>{tr("Vẫn ghi nhận ngày")}{' '}</Btn>
          </>
        )}
      >
        <p className="mb-2">{tr("Các mục sau chưa được đánh dấu:")}</p>
        <ul className="list-disc space-y-1 pl-5">
          {(missingItems || []).map((item) => <li key={item}>{item}</li>)}
        </ul>
      </Modal>

      <Modal
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        icon={<HelpCircle size={20} />}
        title={tr("Cách hoạt động của lộ trình")}
        footer={(
          <Btn variant="primary" onClick={() => setHelpOpen(false)}>{tr("Đã hiểu")}{' '}</Btn>
        )}
      >
        <div className="space-y-4 pt-1 font-body">
          <p className="text-sm text-ink-2 leading-relaxed">{tr("Lộ trình HealthyRoute kết nối trực tiếp với Nhật ký ăn uống của bạn qua 3 bước vận hành:")}{' '}</p>

          <ol className="space-y-4">
            <li className="flex gap-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-bold text-accent-strong">
                1
              </span>
              <div>
                <h4 className="font-bold text-ink text-sm">{tr("Cập nhật hồ sơ sức khỏe")}</h4>
                <p className="text-sm text-ink-2 mt-0.5 leading-relaxed">{tr("Khai báo mục tiêu, dị ứng và bệnh lý nền để hệ thống tính calo và loại trừ món không an toàn.")}{' '}</p>
              </div>
            </li>

            <li className="flex gap-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-bold text-accent-strong">
                2
              </span>
              <div>
                <h4 className="font-bold text-ink text-sm">Bấm &apos;Tạo lộ trình AI&apos;</h4>
                <p className="text-sm text-ink-2 mt-0.5 leading-relaxed">{tr("Nhận thực đơn và vận động cá nhân hóa theo số đợt đã chọn.")}{' '}</p>
              </div>
            </li>

            <li className="flex gap-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-bold text-accent-strong">
                3
              </span>
              <div>
                <h4 className="font-bold text-ink text-sm">{tr("Ghi nhận bữa ăn bên tab Nhật ký")}</h4>
                <p className="text-sm text-ink-2 mt-0.5 leading-relaxed">{tr("Chụp hoặc tải ảnh món ăn ở tab Nhật ký. Hệ thống sẽ tự động tính calo và đánh dấu hoàn thành bữa ăn tương ứng ngay trên lộ trình.")}{' '}</p>
              </div>
            </li>
          </ol>

          <div className="rounded-md bg-accent-soft p-3.5 text-sm font-medium text-accent-strong leading-relaxed">{tr("Mỗi đợt 7–30 ngày, bạn sẽ có một lần")}{' '}<b>{tr("Theo dõi tiến độ")}</b>{' '}{tr("để AI đánh giá kết quả và đề xuất điều chỉnh.")}{' '}</div>
        </div>
      </Modal>

      <Toast toast={toast} />
    </div>
  );
}

const DURATION_CHANGE_TEXT = {
  UPDATING: 'Đã duyệt đổi thời lượng: calo từ {1} thành {2} kcal/ngày. Thực đơn và lịch tập từ ngày {0} đang được cập nhật.',
  APPLIED: 'Đã cập nhật phần còn lại từ ngày {0}: calo từ {1} thành {2} kcal/ngày. Các ngày trước giữ nguyên.',
  FAILED: 'Chưa sinh được thực đơn mới từ ngày {0}, bạn tiếp tục dùng thực đơn cũ (calo từ {1} thành {2} kcal/ngày).',
};

// Nhãn mục tiêu phải khớp GOAL_ADJUST trong backend/app/services/calorie.py.
const GOAL_INFO = {
  LOSE_WEIGHT: { label: 'Giảm cân' },
  GAIN_MUSCLE: { label: 'Tăng cơ' },
  GAIN_WEIGHT: { label: 'Tăng cân' },
  MAINTAIN: { label: 'Duy trì cân nặng' },
  MEDICAL: { label: 'Theo chỉ định y tế' },
};

// Dự kiến kết quả nếu tuân thủ: giảm ~0.45-0.5 kg/tuần (thâm hụt ~500 kcal), tăng ~0.25-0.3 kg/tuần (thặng dư ~300 kcal).
function buildGoalProjection({ goal, durationMonths, weightKg, bmi }) {
  if (goal === 'LOSE_WEIGHT' && Number(bmi) > 0 && Number(bmi) < 18.5) {
    return { label: 'Dự kiến nếu tuân thủ', headline: 'Cần đánh giá lại mục tiêu giảm cân.', detail: 'Không hiển thị dự báo giảm cân khi BMI thấp. Cần chuyên gia đánh giá.' };
  }
  const months = Math.max(1, Number(durationMonths) || 3);
  const weeks = months * 4;
  const hasWeight = Number.isFinite(weightKg) && weightKg > 0;
  const kg = (value) => value.toFixed(1);

  if (goal === 'LOSE_WEIGHT') {
    const minLoss = weeks * 0.45;
    const maxLoss = weeks * 0.5;
    return {
      label: 'Dự kiến nếu tuân thủ',
      headline: `Giảm ${kg(minLoss)} - ${kg(maxLoss)} kg sau ${months} tháng`,
      detail: hasWeight
        ? `${weightKg} kg → ${kg(weightKg - maxLoss)} - ${kg(weightKg - minLoss)} kg, khoảng 0.5 kg/tuần.`
        : 'Khoảng 0.5 kg/tuần, mức giảm an toàn.',
    };
  }

  if (goal === 'GAIN_WEIGHT') {
    const minGain = weeks * 0.3;
    const maxGain = weeks * 0.4;
    return {
      label: 'Dự kiến nếu tuân thủ',
      headline: `Tăng ${kg(minGain)} - ${kg(maxGain)} kg sau ${months} tháng`,
      detail: hasWeight
        ? `${weightKg} kg → ${kg(weightKg + minGain)} - ${kg(weightKg + maxGain)} kg, khoảng 0.35 kg/tuần (thặng dư ~400 kcal/ngày).`
        : 'Khoảng 0.3 - 0.4 kg/tuần với thặng dư ~400 kcal/ngày.',
    };
  }

  if (goal === 'GAIN_MUSCLE') {
    const minGain = weeks * 0.25;
    const maxGain = weeks * 0.3;
    return {
      label: 'Dự kiến nếu tuân thủ',
      headline: `Tăng ${kg(minGain)} - ${kg(maxGain)} kg sau ${months} tháng`,
      detail: hasWeight
        ? `${weightKg} kg → ${kg(weightKg + minGain)} - ${kg(weightKg + maxGain)} kg, khi ăn đủ đạm và tập đều.`
        : 'Khoảng 0.25 - 0.3 kg/tuần, khi ăn đủ đạm và tập đều.',
    };
  }

  if (goal === 'MEDICAL') {
    return {
      label: 'Mục tiêu nếu tuân thủ',
      headline: `Kiểm soát dinh dưỡng an toàn trong ${months} tháng`,
      detail: 'Năng lượng ổn định, tránh thực phẩm rủi ro cho bệnh nền.',
    };
  }

  return {
    label: 'Dự kiến nếu tuân thủ',
    headline: `Giữ ổn định ${hasWeight ? `${weightKg} kg` : 'cân nặng'} trong ${months} tháng`,
    detail: 'Cân bằng năng lượng nạp vào và tiêu hao.',
  };
}

function GoalProjection({ projection, className = '' }) {
  const { tr, trf } = usePageTranslation();
  return (
    <div className={`flex items-start gap-2.5 rounded-md bg-accent-soft px-3.5 py-2.5 ${className}`}>
      <Target size={18} className="mt-0.5 shrink-0 text-accent-strong" aria-hidden="true" />
      <div className="min-w-0">
        <p className="text-xs font-medium text-ink-2">{tr(projection.label)}</p>
        <p className="font-semibold text-accent-strong">{translateProjection(projection.headline, tr, trf)}</p>
        <p className="mt-0.5 text-xs text-ink-2">{translateProjection(projection.detail, tr, trf)}</p>
      </div>
    </div>
  );
}

function ProgramSummary({ plan, profileWeight }) {
  const { tr } = usePageTranslation();
  const program = plan.program;
  const goalLabel = tr(GOAL_INFO[plan.goal]?.label || plan.goal);
  // Mốc tính dự kiến là cân nặng lúc bắt đầu chương trình, không đổi khi người dùng cập nhật cân nặng giữa chừng.
  const startWeight = plan.program_summary?.start_weight_kg
    ?? plan.current_checkin?.baseline_weight_kg
    ?? profileWeight;
  const projection = buildGoalProjection({
    goal: plan.goal,
    durationMonths: program?.duration_months || 3,
    weightKg: startWeight != null ? Number(startWeight) : null,
    bmi: plan.bmi,
  });
  const stats = [
    { label: tr("Mục tiêu"), value: goalLabel },
    { label: tr("Calo mỗi ngày"), value: `${plan.daily_kcal_target} kcal` },
    plan.bmi ? { label: 'BMI', value: plan.bmi } : null,
  ].filter(Boolean);
  return (
    <section className="rounded-md bg-paper-2 p-5 shadow-hairline">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display font-semibold">{tr("Chương trình")}{' '}{program ? `${program.duration_months} ${tr("tháng")}` : `${tr("Phiên bản")} ${plan.version}`}</h2>
          <p className="mt-1 text-sm text-muted">
            {program?.started_at || plan.start_date} → {program?.planned_end_date || plan.end_date}
          </p>
        </div>
        {program && (
          <span className="rounded-full bg-accent-soft px-3 py-1 text-sm font-semibold text-accent-strong">{tr("Đợt")}{' '}{Math.min(plan.current_checkin?.period_number || program.completed_periods, program.total_periods)}/{program.total_periods}
          </span>
        )}
      </div>
      <div className={`mt-4 grid gap-2 text-center ${stats.length === 3 ? 'grid-cols-3' : 'grid-cols-2'}`}>
        {stats.map((item) => (
          <div key={item.label} className="rounded-sm bg-paper-3 px-2 py-2">
            <span className="block text-xs text-muted">{tr(item.label)}</span>
            <strong className="text-sm text-ink">{tr(item.value)}</strong>
          </div>
        ))}
      </div>
      <GoalProjection projection={projection} className="mt-3" />
      <PlanMetaSummary plan={plan} />
      {plan.expert_reviewed && (
        <div className="mt-3 flex flex-wrap items-start gap-2 rounded-md border border-accent/30 bg-accent-soft/40 px-3 py-2 text-xs text-ink">
          <span className="rounded-full bg-paper-2 px-2.5 py-0.5 font-semibold text-accent-strong">
            {plan.expert_edited ? tr("Đã được chuyên viên kiểm tra & hiệu chỉnh") : tr("Đã được chuyên viên phê duyệt")}
          </span>
          {plan.expert_review_note && (
            <span className="text-ink-2">{plan.expert_review_note}</span>
          )}
        </div>
      )}
      <PlanExerciseSummary meta={plan.training_meta || plan.content?.exercise_meta} />
      {!(plan.meta || plan.content?.meta) && plan.content?.allocation && <div className="mt-3 rounded-lg bg-paper-3 p-3 text-sm text-ink-2"><strong>{tr("Phân bổ thực tế")}</strong><p>{tr("Món theo sở thích:")}{' '}{Math.round(plan.content.allocation.meal_preference_actual*100)}{tr("% · Vận động theo sở thích:")}{' '}{Math.round(plan.content.allocation.exercise_preference_actual*100)}%</p>{plan.content.allocation.repeated_meals > 0 && <p className="text-warning-strong">{tr("Nguồn món phù hợp còn hạn chế:")}{' '}{plan.content.allocation.repeated_meals}{' '}{tr("lượt món được sử dụng lại. An toàn được ưu tiên.")}</p>}</div>}
      <p className="mt-2 text-xs text-muted">{tr("Thực đơn bên dưới bám sát mức calo này.")}</p>
    </section>
  );
}

function ProgramCompletion({ plan, extendMonths, setExtendMonths, extending, onExtend, onNew, previewMode = false }) {
  const { tr } = usePageTranslation();
  const summary = plan.program_summary || {};
  const remaining = plan.program.custom_schedule ? 0 : Math.max(0, 12 - Number(plan.program.duration_months));
  return (
    <section className="space-y-4 rounded-md bg-accent-soft p-5 text-accent-strong shadow-hairline">
      <div>
        <h2 className="font-display font-semibold">{tr("Chương trình đã hoàn thành")}</h2>
        <p className="mt-1 text-sm">{tr("Đây là tổng kết từ ngày bắt đầu đến hết Đợt cuối.")}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <SummaryMetric label={tr("Cân nặng")} value={summary.start_weight_kg != null
          ? `${summary.start_weight_kg} → ${summary.end_weight_kg ?? '-'} kg` : tr("Chưa có dữ liệu")} />
        <SummaryMetric label={tr("Ngày có nhật ký")} value={summary.logged_days ?? 0} />
        <SummaryMetric label={tr("Ngày đã ghi nhận")} value={summary.completed_days ?? 0} />
        <SummaryMetric label={tr("Tỷ lệ item")} value={`${summary.completion_rate_pct ?? 0}%`} />
        <SummaryMetric label={tr("Kcal nạp trung bình")} value={`${summary.avg_kcal_intake ?? 0} kcal`} />
        <SummaryMetric label={tr("Kcal tiêu hao trung bình")} value={`${summary.avg_kcal_burned ?? 0} kcal`} />
      </div>
      {summary.start_weight_kg != null && summary.end_weight_kg != null && (() => {
        const startW = Number(summary.start_weight_kg);
        const endW = Number(summary.end_weight_kg);
        const delta = endW - startW;
        const pct = startW > 0 ? Math.abs(delta) / startW : 0;
        if (pct <= 0.04) return null;
        return (
          <p className="rounded-md bg-warning-soft px-3 py-2 text-sm font-medium text-warning-strong">
            {`Cảnh báo: Cân nặng thay đổi ${delta > 0 ? '+' : ''}${delta.toFixed(1)} kg (${(pct * 100).toFixed(1)}%) so với đầu chương trình (${startW} kg). Vui lòng kiểm tra lại số liệu hoặc trao đổi với chuyên gia y tế nếu đây là thay đổi thực tế.`}
          </p>
        );
      })()}
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-accent/30 pt-4">
        {remaining > 0 && (
          <>
            <Select value={extendMonths} disabled={extending || previewMode} onChange={(event) => setExtendMonths(Number(event.target.value))}>
              {Array.from({ length: remaining }, (_, index) => index + 1).map((month) => (
                <option key={month} value={month}>{tr("Gia hạn")}{' '}{month}{' '}{tr("tháng")}</option>
              ))}
            </Select>
            <Btn disabled={extending || previewMode} onClick={onExtend}>
              {extending && <RefreshCw size={15} className="animate-spin" />}{' '}{tr("Gia hạn chương trình")}{' '}</Btn>
          </>
        )}
        <Btn variant="primary" disabled={extending || previewMode} onClick={onNew}>{tr("Bắt đầu mục tiêu mới")}</Btn>
      </div>
    </section>
  );
}

function SummaryMetric({ label, value }) {
  return (
    <div className="rounded-sm bg-paper-2/80 p-3">
      <span className="block text-sm font-semibold uppercase tracking-wide text-ink-2">{label}</span>
      <strong className="mt-1 block text-ink">{value}</strong>
    </div>
  );
}

function LoggedPlanMeal({ meals }) {
  const { tr, lang } = usePageTranslation();
  if (!meals.length) return null;
  return <div className="mx-3 mb-2 rounded-md bg-accent-soft px-3 py-2 text-sm text-ink">
    <p className="font-semibold">{tr('Đã ăn theo Nhật ký')} · {Math.round(meals.reduce((sum, row) => sum + Number(row.calories_kcal || 0), 0))} kcal</p>
    {meals.map(row => <div key={row.id} className="mt-1">
      <p>{localizeFoodName(row.food_name, lang)}</p>
      {!!row.components?.length && <p className="text-xs text-ink-2">{row.components.map(item => `${localizeFoodName(item.name, lang)} (${item.grams} g)`).join(', ')}</p>}
    </div>)}
  </div>;
}

function ProgressItem({ icon: Icon, checked, disabled, onToggle, title, tag, trailing, exercise, fromDiary, subtitle, meal, onSwap, onSkip, skipped, skipBlocked, extra }) {
  const { tr, lang } = usePageTranslation();
  return (
    <li className="relative py-1">
      <span className="absolute -left-[1.72rem] top-1/2 h-3 w-3 -translate-y-1/2 rounded-full border-2 border-paper-2 bg-rule" />
      <label className={[
        'group flex items-center gap-3 rounded-md p-3 transition-colors',
        disabled ? 'cursor-not-allowed opacity-70' : 'cursor-pointer hover:bg-paper-3',
      ].join(' ')}>
        <span className="relative flex h-6 w-6 shrink-0 items-center justify-center">
          <input type="checkbox" checked={checked} disabled={disabled} onChange={onToggle} className="peer absolute inset-0 h-full w-full opacity-0" />
          <span className={[
            'flex h-5 w-5 items-center justify-center rounded-sm border-2',
            checked ? 'border-accent-strong bg-accent-strong text-accent-ink' : 'border-rule bg-paper-2',
          ].join(' ')}>
            {checked && <Check size={13} strokeWidth={3.2} />}
          </span>
        </span>
        {meal ? <PlanMealImage name={meal.name} /> : null}
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${exercise ? 'bg-info-soft text-info' : 'bg-accent-soft text-accent-strong'}`}>
          <Icon size={17} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold uppercase tracking-wide text-ink-2">{tag}</span>
          <span className={`block text-sm ${checked ? 'font-medium text-muted line-through' : 'font-semibold text-ink'}`}>{title}</span>
          {meal && <PlanMealNutrition meal={meal} />}
          {!!meal?.removed?.length && <span className="block text-xs text-ink-2">{tr('Đã bỏ')}: {meal.removed.map((item) => localizeFoodName(item, lang)).join(', ')}</span>}
          {subtitle && (
            <span className="mt-0.5 block text-xs font-medium text-ink-2 [font-variant-numeric:tabular-nums]">
              {subtitle}
            </span>
          )}
          {fromDiary && (
            <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-accent-soft px-2 py-0.5 text-xs font-semibold text-accent-strong">
              <CheckCircle2 size={12} aria-hidden="true" />{' '}{tr("Đã đồng bộ từ Nhật ký")}{' '}</span>
          )}
        </span>
        {trailing && <span className="shrink-0 text-sm font-medium text-ink-2">{meal && fromDiary ? `${tr('Gợi ý')}: ` : ''}{trailing}</span>}
      </label>
      {meal && <div className="mx-3 mb-1"><SourceDisclosure><SourceButton sourceId="meal-balanced" /></SourceDisclosure></div>}
      {extra}
      {skipped && (
        <p role="status" className="mx-3 mb-1 rounded-sm bg-warning-soft px-3 py-1.5 text-xs font-medium text-warning-strong">
          {tr('Bạn đã bỏ bữa này. Hôm nay chỉ tính hoàn thành nếu bữa phụ bù đủ năng lượng.')}{' '}<SourceButton sourceId="skipped-meals" />
        </p>
      )}
      {(onSwap || onSkip) && (
        <div className="flex justify-end gap-2 px-3 pb-2">
          {onSkip && <Btn variant="ghost" disabled={skipBlocked && !skipped} title={skipBlocked && !skipped ? 'Tạm khóa bỏ thêm bữa do cảnh báo đỏ' : undefined} onClick={onSkip} aria-label={`${skipped ? tr('Hủy bỏ bữa') : tr('Bỏ bữa')} · ${tag}`}>{skipped ? tr('Hủy bỏ bữa') : tr('Bỏ bữa')}</Btn>}
          {onSwap && <Btn variant="subtle" onClick={onSwap} aria-label={`${tr('Đổi món')} · ${tag}`}>{tr('Đổi món')}</Btn>}
        </div>
      )}
    </li>
  );
}

function GenerateButton({ primary, loading, onClick, children }) {
  const { tr } = usePageTranslation();
  return (
    <button type="button" onClick={onClick} disabled={loading}
      className={[
        'flex min-h-11 items-center gap-2 rounded-md px-4 py-2 text-sm font-medium shadow-hairline transition-colors disabled:cursor-not-allowed disabled:opacity-60',
        primary ? 'bg-accent-strong text-accent-ink' : 'bg-paper-2 text-accent-strong hover:bg-accent-soft',
      ].join(' ')}>
      {loading ? <RefreshCw size={16} className="animate-spin" /> : <RefreshCw size={16} />}
      {loading ? tr(PLAN_GENERATION_MESSAGE) : children}
    </button>
  );
}

const MEDICAL_STATUS_LABELS = {
  PENDING: 'Đang chờ chuyên gia duyệt',
  NEED_MORE_INFO: 'Cần bổ sung hồ sơ',
  APPROVED: 'Đã được chuyên gia duyệt',
  ADJUSTED: 'Chuyên gia chỉ định điều chỉnh',
  SEE_DOCTOR: 'Khuyến nghị gặp bác sĩ trực tiếp',
  CLEARED: 'Đã thoát diện theo dõi y tế',
  SUPERSEDED: 'Đã thay bằng lượt duyệt mới',
};

export function MedicalReviewBanner({
  status,
  note,
  onChangeNote,
  busy,
  onGrantConsent,
  onSubmit,
  onResume,
  onOpenGenerator,
}) {
  const { tr } = usePageTranslation();
  const access = status.access || {};
  const latest = status.latest_review;
  const dir = status.active_directive;
  const pendingExpert = status.pending_expert_plan;
  const isBlocked = !access.can_generate || !access.can_use_current_plan;
  const isSeeDoctor = latest?.status === 'SEE_DOCTOR';
  const isNeedMoreInfo = latest?.status === 'NEED_MORE_INFO';
  const showSubmitForm = status.can_enter_queue && status.has_medical_review_consent && (
    isSeeDoctor || isNeedMoreInfo || !access.can_generate || latest?.status === 'PENDING'
  );

  return (
    <section
      aria-label="Trạng thái duyệt y tế"
      className={`space-y-3 rounded-md border p-5 shadow-hairline ${
        isSeeDoctor || !access.can_generate
          ? 'border-warning/40 bg-warning-soft/50'
          : access.can_use_current_plan === false || pendingExpert
          ? 'border-info/40 bg-info-soft/50'
          : 'border-accent/30 bg-accent-soft/40'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-base font-bold text-ink">
          Kiểm soát chuyên môn y tế (MEDICAL)
          <Link to="/medical-documents" className="ml-3 text-sm font-medium text-accent-strong underline">{tr('Hồ sơ & tài liệu đính kèm')}</Link>
        </h2>
        <span className="rounded-full bg-paper-2 px-3 py-1 text-xs font-bold text-ink shadow-hairline">
          {pendingExpert
            ? 'Đang chờ duyệt lộ trình cấp 2'
            : (latest ? (MEDICAL_STATUS_LABELS[latest.status] || latest.status) : 'Chưa gửi yêu cầu duyệt')}
        </span>
      </div>

      <p className="text-xs font-medium text-ink-2">
        {status.disclaimer || 'Chuyên gia duyệt mức năng lượng mục tiêu và hướng dẫn chung, đồng thời kiểm tra lộ trình AI tạo trước khi kích hoạt.'}
      </p>

      {pendingExpert && (
        <div className="space-y-1 rounded-sm border border-info/30 bg-paper-2 p-3 text-sm text-ink">
          <p className="font-semibold text-info">
            {tr(PLAN_PENDING_MESSAGE)} ({pendingExpert.days_count} {tr('ngày')} · {pendingExpert.daily_kcal_target} kcal/{tr('ngày')})
          </p>
          {pendingExpert.expert_review_note && (
            <p className="text-xs text-ink-2">
              <strong>Ghi chú chuyên viên:</strong> {pendingExpert.expert_review_note}
            </p>
          )}
        </div>
      )}

      {isBlocked && access.message && (
        <p className="rounded-sm bg-paper-2 px-3 py-2 text-sm font-medium text-ink">{access.message}</p>
      )}

      {latest?.reviewer_note && (
        <p className="text-sm text-ink-2">
          <strong>Nhận xét chuyên gia:</strong> {latest.reviewer_note}
        </p>
      )}

      {dir && dir.status === 'ACTIVE' && (
        <div className="space-y-1 rounded-sm bg-paper-2 p-3 text-sm text-ink-2">
          <p>
            <strong>Chỉ định v{dir.version}:</strong>{' '}
            {dir.approved_kcal_target ? `${dir.approved_kcal_target} kcal/ngày` : 'Dùng công thức chuẩn + sàn an toàn'} ·{' '}
            Hết hạn: {new Date(dir.expires_at).toLocaleDateString('vi-VN')}
          </p>
          {dir.guideline_notes && <p><strong>Hướng dẫn chung:</strong> {dir.guideline_notes}</p>}
          {dir.macro_reference_notes && (
            <p><strong>Tham khảo vi chất/đa lượng (chưa tự động kiểm soát):</strong> {dir.macro_reference_notes}</p>
          )}
        </div>
      )}

      {!status.has_medical_review_consent && (
        <div className="flex flex-wrap items-center gap-3 pt-1">
          <Btn variant="primary" disabled={busy} onClick={onGrantConsent}>
            Đồng ý cho chuyên gia xem hồ sơ ẩn danh (MEDICAL_REVIEW)
          </Btn>
        </div>
      )}

      {status.pending_resume && (
        <div className="flex flex-wrap items-center gap-3 pt-1">
          {access.reason_code !== 'PLAN_OUTDATED_BY_DIRECTIVE' && (
            <Btn variant="primary" disabled={busy} onClick={onResume}>
              Tiếp tục sau duyệt
            </Btn>
          )}
          {access.reason_code === 'PLAN_OUTDATED_BY_DIRECTIVE' && (
            <Btn variant="primary" disabled={busy} onClick={onOpenGenerator}>
              Tạo lộ trình mới ngay
            </Btn>
          )}
        </div>
      )}

      {status.has_medical_review_consent && !status.can_enter_queue && !access.can_generate && (
        <p className="text-xs font-medium text-danger">
          {status.mode === 'off'
            ? 'Hàng đợi duyệt y tế hiện đang tắt (MEDICAL_REVIEW_MODE=off); lộ trình tạm khóa để đảm bảo an toàn, Nhật ký vẫn hoạt động bình thường.'
            : 'Tài khoản này chưa nằm trong danh sách thử nghiệm duyệt y tế (chế độ demo).'}
        </p>
      )}

      {showSubmitForm && (
        <div className="space-y-2 border-t border-rule-2 pt-3">
          <label className="block text-sm font-medium text-ink">
            {isSeeDoctor
              ? 'Thông tin bổ sung sau khi thăm khám bác sĩ (tuyệt đối không nhập họ tên/SĐT/email):'
              : isNeedMoreInfo
              ? 'Thông tin bổ sung theo yêu cầu của chuyên viên (không ghi họ tên/SĐT/email):'
              : 'Thông tin bổ sung gửi chuyên gia dinh dưỡng (triệu chứng, y lệnh nếu có - không ghi họ tên/SĐT/email):'}
            <textarea
              rows={2}
              value={note}
              onChange={(e) => onChangeNote(e.target.value)}
              placeholder="Ví dụ: Đang uống thuốc hạ áp ổn định, bác sĩ dặn giảm mặn..."
              className="mt-1 w-full rounded-sm bg-paper-2 p-2.5 text-sm text-ink shadow-hairline"
            />
          </label>
          <div className="flex flex-wrap justify-end gap-2">
            <Btn
              variant="primary"
              disabled={busy}
              onClick={() => onSubmit(isSeeDoctor)}
            >
              {busy
                ? 'Đang gửi…'
                : isSeeDoctor
                ? 'Gửi duyệt lại sau khám'
                : isNeedMoreInfo
                ? 'Gửi bổ sung hồ sơ'
                : latest?.status === 'PENDING'
                ? 'Cập nhật thông tin gửi chuyên gia'
                : 'Gửi hồ sơ chờ chuyên gia duyệt'}
            </Btn>
          </div>
        </div>
      )}
    </section>
  );
}


function translateProjection(value, tr, trf) {
  if (typeof value !== 'string') return value;
  const rules = [
    [/^Giảm ([\d.]+) - ([\d.]+) kg sau (\d+) tháng$/, 'Giảm {0} - {1} kg sau {2} tháng'],
    [/^Tăng ([\d.]+) - ([\d.]+) kg sau (\d+) tháng$/, 'Tăng {0} - {1} kg sau {2} tháng'],
    [/^Kiểm soát dinh dưỡng an toàn trong (\d+) tháng$/, 'Kiểm soát dinh dưỡng an toàn trong {0} tháng'],
    [/^Giữ ổn định (.+) trong (\d+) tháng$/, 'Giữ ổn định {0} trong {1} tháng'],
    [/^([\d.]+) kg → ([\d.]+) - ([\d.]+) kg, khoảng 0\.5 kg\/tuần\.$/, '{0} kg → {1} - {2} kg, khoảng 0.5 kg/tuần.'],
    [/^([\d.]+) kg → ([\d.]+) - ([\d.]+) kg, khi ăn đủ đạm và tập đều\.$/, '{0} kg → {1} - {2} kg, khi ăn đủ đạm và tập đều.'],
  ];
  for (const [pattern, key] of rules) {
    const match = value.match(pattern);
    if (match) return trf(key, ...match.slice(1).map(tr));
  }
  return tr(value);
}
