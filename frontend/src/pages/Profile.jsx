import { usePageTranslation } from '../lib/pageTranslations.js';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Check, Save, ShieldCheck, User } from 'lucide-react';
import { api } from '../lib/api.js';
import { isValidBirthDate, MAX_BIRTH_DATE, MIN_BIRTH_DATE, calculateAge, getBirthDateValidationError } from '../lib/date.js';
import { areBodyMetricsPlausible, bodyMetricsBmi, isValidFullName, calculateTdee } from '../lib/validation.js';
import { Btn, Field as TextInput, Select, Alert, Modal, useToast, Toast } from '../components/ui.jsx';
import CatalogMultiSelect from '../components/CatalogMultiSelect.jsx';
import CustomHealthTerms from '../components/CustomHealthTerms.jsx';
import PreferenceTerms from '../components/PreferenceTerms.jsx';
import ExercisePreferencePicker from '../components/ExercisePreferencePicker.jsx';
import FoodPreferencePicker from '../components/FoodPreferencePicker.jsx';
import TdeeReferenceModal from '../components/TdeeReferenceModal.jsx';
import SourceButton from '../components/SourceButton.jsx';
import AvatarSetting from '../components/AvatarSetting.jsx';
import { ACTIVITY_LEVELS, findActivityLevel } from '../lib/activityLevels.js';
import { FOOD_PREFERENCE_LABELS } from '../lib/foodPreferences.js';
import MedicalAttachmentPicker from '../components/MedicalAttachmentPicker.jsx';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { prepareMedicalProfile, stagedMedicalFiles } from '../lib/medicalFiles.js';

// Danh sách fallback khi backend chưa chạy
const FALLBACK_CONDITIONS = [{ id: 1, name: 'Đái tháo đường típ 2' }, { id: 2, name: 'Tăng huyết áp' }, { id: 3, name: 'Rối loạn lipid máu' }];
const FALLBACK_ALLERGENS = [{ id: 1, name: 'Đậu phộng' }, { id: 2, name: 'Hải sản có vỏ' }, { id: 3, name: 'Sữa bò' }, { id: 4, name: 'Gluten' }];

const GOALS = [
  { value: 'LOSE_WEIGHT', label: 'Giảm cân' },
  { value: 'MAINTAIN', label: 'Duy trì cân nặng' },
  { value: 'GAIN_WEIGHT', label: 'Tăng cân' },
  { value: 'GAIN_MUSCLE', label: 'Tăng cơ' },
  { value: 'MEDICAL', label: 'Theo chỉ định y tế' },
];

const TABS = [['account', 'Tài khoản'], ['health', 'Hồ sơ sức khỏe'], ['privacy', 'Quyền riêng tư']];

export default function Profile() {
  const { tr, lang, locale, trf } = usePageTranslation();
  const mt = useMedicalCopy();
  const [medicalFiles, setMedicalFiles] = useState(stagedMedicalFiles);
  const [attachmentOpen, setAttachmentOpen] = useState(false);
  const navigate = useNavigate();
  const { toast, show } = useToast();

  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState('account'); // các mục chỉ ẩn đi, không gỡ, để giữ dữ liệu đang sửa
  const [saving, setSaving] = useState(false);
  const [savedRecently, setSavedRecently] = useState(false);
  const [pendingTarget, setPendingTarget] = useState(null);
  const [err, setErr] = useState(null);
  const initialFormRef = useRef('');
  const countLabel = (label, n) => (n ? `${tr(label)} (${n})` : tr(label));

  // Dữ liệu dropdown
  const [conditions, setConditions] = useState(FALLBACK_CONDITIONS);
  const [allergens, setAllergens] = useState(FALLBACK_ALLERGENS);

  // Form state
  const [form, setForm] = useState({
    email: '', role: '', full_name: '',
    gender: 'MALE', birth_date: '', height_cm: '', weight_kg: '',
    activity_level: 3, goal: 'MAINTAIN', target_weight_kg: '', goal_weeks: 12,
    condition_ids: [], allergen_ids: [],
    custom_conditions: [], custom_allergens: [],
    food_preferences: [], food_dislikes: [], custom_exercise_preferences: [],
    food_favorite_items: [], food_dislike_items: [],
    exercise_preferences: [],
    daily_calorie_target: null,
    ai_local_only: false,
  });

  const set = (k, v) => {
    setSavedRecently(false);
    setForm((f) => ({ ...f, [k]: v }));
  };
  const [goalLocked, setGoalLocked] = useState(false);
  useEffect(() => {
    api.activePlan().then((plan) => setGoalLocked(plan?.program?.status === 'ACTIVE')).catch(() => setGoalLocked(false));
  }, []);
  function changeGoal(value) {
    set('goal', value);
    if (value === 'MEDICAL' && form.goal !== 'MEDICAL' && form.role === 'USER') setAttachmentOpen(true);
    if (value !== 'MEDICAL') setMedicalFiles([]);
  }

  const [termsConsent, setTermsConsent] = useState(null);
  const [medReviewConsent, setMedReviewConsent] = useState(false);
  const [cloudMedConsent, setCloudMedConsent] = useState(false);

  // Lấy thông tin người dùng hiện tại + dropdown khi mount
  useEffect(() => {
    Promise.all([
      api.me(),
      api.conditions().catch(() => FALLBACK_CONDITIONS),
      api.allergens().catch(() => FALLBACK_ALLERGENS),
    ]).then(([me, conds, alls]) => {
      setConditions(conds);
      setAllergens(alls);

      const p = me.profile;
      const loadedForm = {
        email: me.email || '',
        role: me.role || 'USER',
        full_name: me.full_name || '',
        // country_code đã bỏ (mặc định Việt Nam)
        gender: p?.gender || 'MALE',
        birth_date: p?.birth_date || '',
        height_cm: p?.height_cm ?? '',
        weight_kg: p?.weight_kg ?? '',
        activity_level: p?.activity_level ?? 3,
        goal: p?.goal || 'MAINTAIN',
        target_weight_kg: p?.target_weight_kg ?? '',
        goal_weeks: p?.goal_weeks ?? 12,
        condition_ids: (p?.conditions || []).map((c) => c.id),
        allergen_ids: (p?.allergens || []).map((a) => a.id),
        custom_conditions: p?.custom_conditions || [],
        custom_allergens: p?.custom_allergens || [],
        food_preferences: (p?.food_preferences || []).filter((c) => Boolean(FOOD_PREFERENCE_LABELS[c])),
        food_dislikes: (p?.food_dislikes || []).filter((c) => Boolean(FOOD_PREFERENCE_LABELS[c])),
        custom_exercise_preferences: p?.custom_exercise_preferences || [],
        food_favorite_items: p?.food_favorite_items || [],
        food_dislike_items: p?.food_dislike_items || [],
        exercise_preferences: p?.exercise_preferences || [],
        daily_calorie_target: p?.daily_calorie_target ?? null,
        ai_local_only: Boolean(p?.ai_local_only),
      };
      setForm(loadedForm);
      initialFormRef.current = JSON.stringify(loadedForm);
      setLoading(false);
    }).catch(() => setLoading(false));
    // Lần đồng ý gần nhất theo từng loại (mới nhất trước)
    api.consents()
      .then((rows) => {
        const list = rows || [];
        setTermsConsent(list.find((r) => r.consent_type === 'TERMS' && r.granted) || null);
        setMedReviewConsent(Boolean(list.find((r) => r.consent_type === 'MEDICAL_REVIEW')?.granted));
        setCloudMedConsent(Boolean(list.find((r) => r.consent_type === 'CLOUD_AI_MEDICAL')?.granted));
      })
      .catch(() => {});
  }, []);

  const fullNameValid = isValidFullName(form.full_name);
  const age = calculateAge(form.birth_date);
  const birthDateValid = isValidBirthDate(form.birth_date);
  const birthDateError = form.birth_date !== '' ? getBirthDateValidationError(form.birth_date) : '';
  const heightNumber = Number(form.height_cm);
  const weightNumber = Number(form.weight_kg);
  const heightValid = form.height_cm !== '' && Number.isFinite(heightNumber) && heightNumber > 50 && heightNumber < 250;
  const weightValid = form.weight_kg !== '' && Number.isFinite(weightNumber) && weightNumber >= 20 && weightNumber <= 300;
  const metricsValid = heightValid && weightValid && areBodyMetricsPlausible(heightNumber, weightNumber);
  // Cân nặng mong muốn (giảm/tăng cân): đánh giá mức hợp lý theo thời gian dự kiến, cảnh báo cam/đỏ
  const goalUsesTarget = form.role === 'USER' && ['LOSE_WEIGHT', 'GAIN_WEIGHT', 'GAIN_MUSCLE'].includes(form.goal);
  const targetNumber = Number(form.target_weight_kg);
  const weeksNumber = Number(form.goal_weeks);
  const hasTarget = goalUsesTarget && form.target_weight_kg !== '' && targetNumber >= 20 && targetNumber <= 300;
  const [targetRisk, setTargetRisk] = useState(null);
  const [targetRiskError, setTargetRiskError] = useState('');
  useEffect(() => {
    if (!hasTarget || !weightValid || !(weeksNumber >= 1 && weeksNumber <= 52)) {
      setTargetRisk(null);
      setTargetRiskError('');
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      api.goalRisk({
        current_weight_kg: weightNumber, target_weight_kg: targetNumber, goal_weeks: weeksNumber, goal: form.goal,
        ...(heightValid ? { height_cm: heightNumber } : {}),
      })
        .then((res) => { if (!cancelled) { setTargetRisk(res); setTargetRiskError(''); } })
        .catch((e) => { if (!cancelled) { setTargetRisk(null); setTargetRiskError(e.message || 'Không kiểm tra được mục tiêu cân nặng.'); } });
    }, 300);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [hasTarget, weightValid, weightNumber, targetNumber, weeksNumber, form.goal, heightValid, heightNumber]);
  const targetBlocked = hasTarget && (Boolean(targetRiskError) || Boolean(targetRisk?.blocked));
  // Chỉ hiển thị BMI khi cả hai số đo đều hợp lệ.
  const bmi = metricsValid
    ? bodyMetricsBmi(heightNumber, weightNumber).toFixed(1)
    : null;
  // Tính TDEE live khi số đo và ngày sinh đều hợp lệ (15 <= tuổi <= 100).
  const liveTdee = birthDateValid && metricsValid
    ? calculateTdee({
        gender: form.gender,
        age,
        height_cm: heightNumber,
        weight_kg: weightNumber,
        activity_level: Number(form.activity_level) || 3,
      })
    : null;
  const dirty = !loading && initialFormRef.current !== '' && (JSON.stringify(form) !== initialFormRef.current || medicalFiles.length > 0);

  useEffect(() => {
    const warnBeforeUnload = (event) => {
      if (!dirty) return;
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warnBeforeUnload);
    return () => window.removeEventListener('beforeunload', warnBeforeUnload);
  }, [dirty]);

  useEffect(() => {
    if (!dirty) return undefined;
    const interceptInternalLink = (event) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const anchor = event.target.closest?.('a[href]');
      if (!anchor || anchor.target === '_blank' || anchor.hasAttribute('download')) return;
      const url = new URL(anchor.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      const target = `${url.pathname}${url.search}${url.hash}`;
      const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
      if (target === current) return;
      event.preventDefault();
      event.stopPropagation();
      setPendingTarget(target);
    };
    document.addEventListener('click', interceptInternalLink, true);
    return () => document.removeEventListener('click', interceptInternalLink, true);
  }, [dirty]);

  function navigateAway(target) {
    if (target === -1) navigate(-1);
    else navigate(target);
  }

  function requestLeave(target = -1) {
    if (dirty) setPendingTarget(target);
    else navigateAway(target);
  }

  function discardAndLeave() {
    const target = pendingTarget;
    initialFormRef.current = JSON.stringify(form);
    setPendingTarget(null);
    window.setTimeout(() => navigateAway(target), 0);
  }

  async function saveProfile() {
    setErr(null);
    if (!fullNameValid) {
      setErr('Họ và tên chưa hợp lệ. Vui lòng kiểm tra lại.');
      return false;
    }
    if (!birthDateValid) {
      setErr(birthDateError || trf('Ngày sinh không hợp lệ. Độ tuổi hợp lệ từ 15 đến 100 tuổi (từ {0} đến {1}).', MIN_BIRTH_DATE, MAX_BIRTH_DATE));
      return false;
    }
    if (!metricsValid) {
      setErr('Chiều cao hoặc cân nặng chưa hợp lệ. Vui lòng kiểm tra lại.');
      return false;
    }
    if (goalUsesTarget && form.target_weight_kg !== '' && !hasTarget) {
      setErr('Cân nặng mong muốn phải từ 20 đến 300 kg.');
      return false;
    }
    if (targetBlocked) {
      setErr(targetRiskError || 'Cân nặng mong muốn ở mức đỏ (không an toàn hoặc không khả thi). Hãy tăng số tuần hoặc điều chỉnh cân nặng mong muốn.');
      return false;
    }
    setSaving(true);
    try {
      const payload = {
        full_name: form.full_name,
        // country_code đã bỏ khỏi user_info
        gender: form.gender,
        birth_date: form.birth_date || null,
        height_cm: heightNumber,
        weight_kg: weightNumber,
        activity_level: Number(form.activity_level),
        goal: form.goal,
        target_weight_kg: hasTarget ? targetNumber : null,
        goal_weeks: hasTarget ? weeksNumber : null,
        condition_ids: form.condition_ids,
        allergen_ids: form.allergen_ids,
        exercise_preferences: form.exercise_preferences,
      };
      // Mục tự khai báo chỉ gửi khi người dùng thật sự thay đổi. Gửi mặc định có rủi ro: nếu lúc
      // tải trang lỗi, form còn [] và bấm Lưu sẽ xóa sạch dị ứng mà Warning Engine đang dùng.
      const initial = initialFormRef.current ? JSON.parse(initialFormRef.current) : {};
      if (form.goal === 'MEDICAL' && form.role === 'USER') {
        await prepareMedicalProfile(api, {files:medicalFiles, consent:medReviewConsent,
          required:initial.goal !== 'MEDICAL', onPendingFiles:setMedicalFiles});
      }
      for (const key of ['custom_conditions', 'custom_allergens', 'food_preferences', 'food_dislikes', 'custom_exercise_preferences']) {
        if (JSON.stringify(form[key]) !== JSON.stringify(initial[key])) payload[key] = form[key];
      }
      for (const [items, codes] of [['food_favorite_items', 'food_favorite_codes'], ['food_dislike_items', 'food_dislike_codes']]) {
        if (JSON.stringify(form[items]) !== JSON.stringify(initial[items])) payload[codes] = form[items].map((i) => i.code);
      }
      const updated = await api.updateProfile(payload);

      // Cập nhật lại form với dữ liệu mới từ server (bao gồm calo mục tiêu đã tính lại)
      const savedForm = {
        ...form,
        daily_calorie_target: updated.profile?.daily_calorie_target ?? form.daily_calorie_target,
      };
      setForm(savedForm);
      initialFormRef.current = JSON.stringify(savedForm);
      setSavedRecently(true);
      window.setTimeout(() => setSavedRecently(false), 1800);
      show(tr("Đã lưu thông tin thành công!"), 'success');
      return true;
    } catch (e) {
      if (e.code === 'MEDICAL_DOCUMENTS_REQUIRED' || e.code === 'MEDICAL_CONSENT_REQUIRED') {
        setErr(mt(e.code === 'MEDICAL_DOCUMENTS_REQUIRED' ? 'documentsRequired' : 'consentRequired'));
        if (e.code === 'MEDICAL_DOCUMENTS_REQUIRED') setAttachmentOpen(true);
      } else if (e.code === 'MEDICAL_FILES_REJECTED') {
        // Tệp không đạt vẫn nằm trong hộp đính kèm để người dùng bỏ và chọn tệp khác.
        setErr(e.message);
        setAttachmentOpen(true);
      } else if (e.status === 422) {
        const msg = Array.isArray(e.detail)
          ? e.detail[0]?.msg?.replace(/^Value error,\s*/, '')
          : (typeof e.detail === 'string' ? e.detail : null);
        setErr(msg || 'Thông tin chưa hợp lệ - vui lòng kiểm tra lại.');
      } else {
        setErr(typeof e.detail === 'string' ? e.detail : 'Lưu thất bại, thử lại sau.');
      }
      return false;
    } finally {
      setSaving(false);
    }
  }

  // Công tắc quyền riêng tư lưu NGAY, độc lập với form hồ sơ: người chưa điền đủ số đo
  // (nút Lưu bị khóa) vẫn phải bật/tắt được việc gửi dữ liệu ra AI bên ngoài.
  const [privacySaving, setPrivacySaving] = useState(false);
  async function togglePrivacy(next) {
    setPrivacySaving(true);
    setForm((f) => ({ ...f, ai_local_only: next }));
    try {
      await api.updateProfile({ ai_local_only: next });
      const base = JSON.parse(initialFormRef.current || '{}');
      initialFormRef.current = JSON.stringify({ ...base, ai_local_only: next });
      show(next ? 'Đã bật: chỉ xử lý bằng AI nội bộ.' : 'Đã tắt: cho phép dùng AI bên ngoài (đã ẩn danh).', 'success');
    } catch (e) {
      setForm((f) => ({ ...f, ai_local_only: !next }));
      show(typeof e.detail === 'string' ? e.detail : 'Không lưu được cài đặt, thử lại sau.', 'danger');
    } finally {
      setPrivacySaving(false);
    }
  }

  async function toggleMedicalConsent(consentType, next) {
    setPrivacySaving(true);
    const prevMed = medReviewConsent;
    const prevCloudMed = cloudMedConsent;
    if (consentType === 'MEDICAL_REVIEW') setMedReviewConsent(next);
    if (consentType === 'CLOUD_AI_MEDICAL') setCloudMedConsent(next);
    try {
      await api.updateConsent(consentType, next, 'PROFILE');
      show(
        consentType === 'MEDICAL_REVIEW'
          ? (next ? 'Đã đồng ý cho chuyên gia xem hồ sơ ẩn danh để duyệt y tế.' : 'Đã rút đồng ý duyệt hồ sơ y tế (lộ trình tạm khóa, Nhật ký vẫn dùng bình thường).')
          : (next ? 'Đã đồng ý gửi mức calo chỉ định y tế tới AI đám mây.' : 'Đã rút đồng ý gửi calo chỉ định tới AI đám mây.'),
        'success',
      );
    } catch (e) {
      setMedReviewConsent(prevMed);
      setCloudMedConsent(prevCloudMed);
      show(typeof e.detail === 'string' ? e.detail : 'Không lưu được đồng ý, thử lại sau.', 'danger');
    } finally {
      setPrivacySaving(false);
    }
  }

  async function handleSave(e) {
    e.preventDefault();
    const initial = initialFormRef.current ? JSON.parse(initialFormRef.current) : {};
    const openDocuments = form.role === 'USER' && form.goal === 'MEDICAL' && (initial.goal !== 'MEDICAL' || medicalFiles.length > 0);
    if (await saveProfile() && openDocuments) navigate('/medical-documents');
  }

  async function saveAndLeave() {
    const target = pendingTarget;
    if (await saveProfile()) {
      setPendingTarget(null);
      navigateAway(target);
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center">
        <p className="text-base font-medium text-ink-2">{tr("Đang tải thông tin…")}</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <button
          onClick={() => requestLeave(-1)}
          className="flex h-9 w-9 items-center justify-center rounded-md text-ink-2 transition-colors duration-short ease-out hover:bg-paper-3"
          aria-label={tr("Quay lại")}
        >
          <ArrowLeft size={18} />
        </button>
        <h1 className="font-display text-2xl font-bold tracking-tight">{tr("Cài đặt")}</h1>
      </header>

      <div role="tablist" className="grid grid-cols-3 gap-1 rounded-md bg-paper-2 p-1">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
            className={`min-h-11 rounded-sm px-2 text-sm font-semibold ${tab === key ? 'bg-accent-strong text-white' : 'text-ink-2 hover:bg-paper-3'}`}>
            {tr(label)}
          </button>
        ))}
      </div>

      <div hidden={tab !== 'account'}><AvatarSetting /></div>

      <form onSubmit={handleSave} noValidate className="space-y-6">
        {/* ── Thông tin tài khoản ─────────────────────────────────── */}
        <section hidden={tab !== 'account'} className="rounded-md bg-paper-2 p-5 shadow-hairline sm:p-6">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
              <User size={20} />
            </span>
            <h2 className="font-display text-lg font-bold">{tr("Tài khoản")}</h2>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FieldGroup label={tr("Họ và tên")}>
              <TextInput
                required
                maxLength={100}
                value={form.full_name}
                onChange={(e) => set('full_name', e.target.value)}
                aria-invalid={form.full_name !== '' && !fullNameValid}
                className={`w-full ${form.full_name !== '' && !fullNameValid ? 'outline outline-2 outline-danger' : ''}`}
              />
              {form.full_name !== '' && !fullNameValid && (
                <p className="mt-1 text-xs font-medium text-danger">
                  {tr("Nhập 2-100 ký tự; không dùng emoji hoặc ký tự đặc biệt.")}
                </p>
              )}
            </FieldGroup>

            <FieldGroup label="Email" hint={tr("Không thể thay đổi")}>
              <TextInput value={form.email} disabled className="w-full" />
            </FieldGroup>
          </div>
        </section>

        {/* ── Hồ sơ sức khỏe & Thể chất ─────────────────────────── */}
        <section hidden={tab !== 'health'} className="rounded-md bg-paper-2 p-5 shadow-hairline sm:p-6">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-warning-soft text-warning-strong">
              <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3.332.835-4.5 2.165C10.832 3.835 9.24 3 7.5 3A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>
            </span>
            <h2 className="font-display text-lg font-bold">{tr("Hồ sơ sức khỏe")}</h2>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FieldGroup label={tr("Giới tính")}>
              <Select value={form.gender} onChange={(e) => set('gender', e.target.value)} className="w-full">
                <option value="MALE">{tr("Nam")}</option>
                <option value="FEMALE">{tr("Nữ")}</option>
                <option value="OTHER">{tr("Khác")}</option>
              </Select>
            </FieldGroup>

            <FieldGroup label={tr("Ngày sinh")}>
              <TextInput
                type="date"
                required
                min={MIN_BIRTH_DATE}
                max={MAX_BIRTH_DATE}
                value={form.birth_date}
                onChange={(e) => set('birth_date', e.target.value)}
                aria-invalid={form.birth_date !== '' && !birthDateValid}
                className={`w-full ${form.birth_date !== '' && !birthDateValid ? 'outline outline-2 outline-danger' : ''}`}
              />
              {form.birth_date !== '' && !birthDateValid && (
                <p className="mt-1 text-xs font-medium text-danger">
                  {birthDateError || trf('Ngày sinh phải từ {0} đến {1} (từ 15 đến 100 tuổi).', MIN_BIRTH_DATE, MAX_BIRTH_DATE)}
                </p>
              )}
            </FieldGroup>

            <FieldGroup label={tr("Chiều cao (cm)")}>
              <TextInput
                type="number" min="50.1" max="249.9" step="0.1" required
                value={form.height_cm}
                onChange={(e) => set('height_cm', e.target.value)}
                aria-invalid={form.height_cm !== '' && !heightValid}
                className={`w-full ${form.height_cm !== '' && !heightValid ? 'outline outline-2 outline-danger' : ''}`}
              />
              {form.height_cm !== '' && !heightValid && (
                <p className="mt-1 text-xs font-medium text-danger">{tr("Chiều cao phải lớn hơn 50 cm và nhỏ hơn 250 cm.")}</p>
              )}
            </FieldGroup>

            <FieldGroup label={tr("Cân nặng (kg)")}>
              <TextInput
                type="number" min="20" max="300" step="0.1" required
                value={form.weight_kg}
                onChange={(e) => set('weight_kg', e.target.value)}
                aria-invalid={form.weight_kg !== '' && !weightValid}
                className={`w-full ${form.weight_kg !== '' && !weightValid ? 'outline outline-2 outline-danger' : ''}`}
              />
              {form.weight_kg !== '' && !weightValid && (
                <p className="mt-1 text-xs font-medium text-danger">{tr("Cân nặng phải từ 20 đến 300 kg.")}</p>
              )}
            </FieldGroup>
          </div>

          {heightValid && weightValid && !metricsValid && (
            <div className="mt-3"><Alert tone="danger">{tr("Tổ hợp chiều cao và cân nặng không hợp lý. BMI cần nằm trong khoảng 10-80.")}</Alert></div>
          )}

          {metricsValid && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {bmi && (
                <span className="inline-flex items-center gap-2 rounded-sm bg-accent-soft px-3 py-2 text-sm text-accent-strong">
                  <span>{tr("BMI dự kiến:")} <b className="[font-variant-numeric:tabular-nums]">{bmi}</b></span>
                  <SourceButton sourceId="CALC_BMI_ASIA" />
                </span>
              )}
              <span className={`rounded-sm px-3 py-2 text-sm font-medium ${liveTdee ? 'bg-accent-soft text-accent-strong' : 'bg-paper-3 text-ink-2'}`}>
                ⚡ {tr('TDEE ước tính live:')}{' '}
                <b className="[font-variant-numeric:tabular-nums]">{liveTdee ? `${liveTdee} kcal` : '-- kcal'}</b>
              </span>
              <TdeeReferenceModal
                gender={form.gender}
                age={birthDateValid ? age : null}
                heightCm={heightNumber}
                weightKg={weightNumber}
                activityLevel={form.activity_level}
                goal={form.goal}
                tdee={liveTdee}
                storedTarget={form.daily_calorie_target}
              />
            </div>
          )}

          {metricsValid && birthDateValid && form.daily_calorie_target && (
            <p className="mt-2 rounded-sm bg-accent-soft px-3 py-2 text-sm text-accent-strong">
              🎯 {tr("Mục tiêu calo hàng ngày:")} <b className="[font-variant-numeric:tabular-nums]">{form.daily_calorie_target}</b> kcal
            </p>
          )}

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FieldGroup label={tr("Mức độ vận động")}>
              <Select value={form.activity_level} onChange={(e) => set('activity_level', e.target.value)} className="w-full">
                {ACTIVITY_LEVELS.map((a) => (
                  <option key={a.value} value={a.value}>{tr(a.label)}</option>
                ))}
              </Select>
              <p className="mt-1 text-xs text-ink-2">
                {tr(findActivityLevel(form.activity_level).shortDesc)}
              </p>
            </FieldGroup>

            <FieldGroup label={tr("Mục tiêu")}>
              <Select value={form.goal} onChange={(e) => changeGoal(e.target.value)} className="w-full"
                disabled={goalLocked && form.goal !== 'MEDICAL'}>
                {GOALS.map((g) => (
                  <option key={g.value} value={g.value}>{tr(g.label)}</option>
                ))}
              </Select>
              {goalLocked && <p className="mt-1 text-xs text-warning-strong">{tr("Đang có lộ trình chạy nên không thể đổi mục tiêu. Hãy hoàn thành hoặc dừng lộ trình hiện tại để đổi mục tiêu.")}</p>}
            </FieldGroup>
          </div>

          {goalUsesTarget && (
            <div className="mt-4 space-y-3 rounded-lg border border-rule-2 p-4 text-sm">
              <div className="grid gap-3 sm:grid-cols-2">
                <FieldGroup label={tr("Cân nặng mong muốn (kg)")}>
                  <TextInput type="number" inputMode="decimal" min="20" max="300" step="0.1" value={form.target_weight_kg}
                    onChange={(e) => set('target_weight_kg', e.target.value)}
                    placeholder={form.goal === 'LOSE_WEIGHT' ? tr("Thấp hơn cân nặng hiện tại") : tr("Cao hơn cân nặng hiện tại")}
                    className="w-full" />
                </FieldGroup>
                <FieldGroup label={tr("Thời gian mong muốn (tuần)")}>
                  <TextInput type="number" inputMode="numeric" min="1" max="52" step="1" value={form.goal_weeks}
                    onChange={(e) => set('goal_weeks', e.target.value)} className="w-full" />
                </FieldGroup>
              </div>
              {targetRiskError && <p className="rounded-sm bg-danger-soft p-3 text-danger" role="alert">{targetRiskError}</p>}
              {targetRisk && (
                <div aria-live="polite" className={`space-y-2 rounded-sm p-3 ${targetRisk.level === 'RED' ? 'bg-danger-soft text-danger' : targetRisk.level === 'YELLOW' ? 'bg-warning-soft text-warning-strong' : 'bg-accent-soft text-ink'}`}>
                  <p>
                    <strong>{tr("Gợi ý hệ thống:")}</strong>{' '}{tr("tối thiểu")}{' '}{targetRisk.recommended_weeks}{' '}{tr("tuần")}{' '}({targetRisk.weekly_rate_kg} kg/{tr("tuần")}).{' '}
                    {targetRisk.level === 'GREEN' && tr("Mức độ phù hợp.")}
                    {weeksNumber < targetRisk.recommended_weeks && (
                      <button type="button" className="ml-1 font-semibold underline" onClick={() => set('goal_weeks', targetRisk.recommended_weeks)}>{tr("Dùng gợi ý")}</button>
                    )}
                  </p>
                  {targetRisk.messages.map((message) => <p key={message}>{message}</p>)}
                  {targetRisk.level !== 'GREEN' && (
                    <p className="flex flex-wrap gap-3">{targetRisk.sources.map((id) => <SourceButton key={id} sourceId={id} />)}</p>
                  )}
                  {targetRisk.level === 'YELLOW' && <p className="font-semibold">{tr("Mức cam: mục tiêu khó hoặc có thể ảnh hưởng sức khỏe. Bạn vẫn lưu được, nhưng cần xác nhận rủi ro khi tạo lộ trình.")}</p>}
                  {targetRisk.level === 'RED' && <p className="font-semibold">{tr("Mức đỏ: ảnh hưởng sức khỏe quá nhiều hoặc không khả thi nên không thể lưu. Hãy tăng số tuần hoặc điều chỉnh cân nặng mong muốn.")}</p>}
                </div>
              )}
              <p className="text-xs text-muted">{tr("Không bắt buộc. Cân nặng này sẽ được dùng sẵn khi bạn tạo lộ trình mới.")}</p>
            </div>
          )}

          {form.role === 'USER' && form.goal === 'MEDICAL' && <div className="mt-4 space-y-3 rounded-lg bg-accent-soft p-4 text-sm">
            <p>{mt('profileDocuments')}</p>
            <Btn type="button" disabled={saving} onClick={()=>setAttachmentOpen(true)}>{mt('attach')} ({medicalFiles.length})</Btn>
            <label className="flex gap-3"><input type="checkbox" checked={medReviewConsent} disabled={privacySaving || saving}
              onChange={e=>toggleMedicalConsent('MEDICAL_REVIEW',e.target.checked)} />{mt('consent')}</label>
            <p className="text-xs">{mt('local')}</p>
          </div>}

          <div className="mt-4 space-y-4">
            <FieldGroup label={countLabel('Bệnh nền', form.condition_ids.length + form.custom_conditions.length)}>
              <CatalogMultiSelect kind="condition" items={conditions} selected={form.condition_ids}
                hideEmpty={form.custom_conditions.length > 0} onChange={(values) => set('condition_ids', values)} />
              <CustomHealthTerms kind="condition" values={form.custom_conditions}
                onChange={(values) => set('custom_conditions', values)} />
            </FieldGroup>

            <FieldGroup label={countLabel('Dị ứng thực phẩm', form.allergen_ids.length + form.custom_allergens.length)}>
              <CatalogMultiSelect kind="allergen" items={allergens} selected={form.allergen_ids}
                hideEmpty={form.custom_allergens.length > 0} onChange={(values) => set('allergen_ids', values)} />
              <CustomHealthTerms kind="allergen" allowAdd={false} values={form.custom_allergens}
                onChange={(values) => set('custom_allergens', values)} />
            </FieldGroup>

            <FieldGroup
              label={countLabel('Sở thích luyện tập', form.exercise_preferences.length)}
              hint={tr("Lộ trình tạo sau khi lưu sẽ ưu tiên bài tập thuộc các môn này.")}
            >
              <ExercisePreferencePicker
                selected={form.exercise_preferences}
                onChange={(values) => set('exercise_preferences', values)}
              />
              <PreferenceTerms label={tr("Hoạt động yêu thích khác")} values={form.custom_exercise_preferences} onChange={(v) => set('custom_exercise_preferences', v)} />
            </FieldGroup>

            <FieldGroup
              label={countLabel('Sở thích ăn uống & nhóm không ăn', form.food_preferences.length + form.food_dislikes.length + form.food_favorite_items.length + form.food_dislike_items.length)}
              hint={tr("Không bắt buộc. Hệ thống ưu tiên món ăn yêu thích phù hợp và an toàn; nhóm không ăn sẽ được tránh khi tạo lộ trình.")}
            >
              <FoodPreferencePicker
                healthConditions={[...conditions.filter(c => form.condition_ids.map(String).includes(String(c.id))).map(c => c.name), ...(form.custom_conditions || [])]}
                healthAllergens={[...allergens.filter(a => form.allergen_ids.map(String).includes(String(a.id))).map(a => a.name), ...(form.custom_allergens || []).map(a => typeof a === 'string' ? a : a.name).filter(Boolean)]}
                foodPreferences={form.food_preferences}
                foodDislikes={form.food_dislikes}
                onChangePreferences={(v) => set('food_preferences', v)}
                onChangeDislikes={(v) => set('food_dislikes', v)}
                favoriteItems={form.food_favorite_items}
                dislikeItems={form.food_dislike_items}
                onChangeFavoriteItems={(v) => set('food_favorite_items', v)}
                onChangeDislikeItems={(v) => set('food_dislike_items', v)}
              />
            </FieldGroup>
          </div>
        </section>

        <section hidden={tab !== 'privacy'} className="rounded-md bg-paper-2 p-5 shadow-hairline sm:p-6" aria-labelledby="privacy-heading">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
              <ShieldCheck size={18} aria-hidden="true" />
            </span>
            <h2 id="privacy-heading" className="font-display text-lg font-bold">{tr("Quyền riêng tư và AI")}</h2>
          </div>
          <label className="flex cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 shrink-0 accent-[var(--color-accent-strong)]"
              checked={form.ai_local_only}
              disabled={privacySaving}
              onChange={(e) => togglePrivacy(e.target.checked)}
            />
            <span className="min-w-0">
              <span className="block text-sm font-semibold text-ink">{tr("Chỉ xử lý bằng AI nội bộ")}</span>
              <span className="mt-1 block text-sm text-ink-2">
                {tr("Khi bật, hồ sơ sức khỏe và tin nhắn của bạn chỉ được xử lý trên máy chủ của HealthyRoute, không gửi tới nhà cung cấp AI bên ngoài. Câu trả lời có thể chậm hơn.")}
              </span>
              <span className="mt-1 block text-sm font-medium text-ink-2">
                {tr("Khi dùng AI bên ngoài, hệ thống luôn ẩn họ tên, email, số điện thoại và chỉ gửi khoảng tuổi. Phân tích ảnh món ăn cần gửi ảnh tới AI bên ngoài nên sẽ tạm khóa khi bật mục này.")}
              </span>
            </span>
          </label>
          <div className="mt-4 space-y-3 border-t border-rule-2 pt-4">
            {!(form.role === 'USER' && form.goal === 'MEDICAL') && <label className="flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 shrink-0 accent-[var(--color-accent-strong)]"
                checked={medReviewConsent}
                disabled={privacySaving}
                onChange={(e) => toggleMedicalConsent('MEDICAL_REVIEW', e.target.checked)}
              />
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-ink">
                  {tr("Cho phép chuyên gia xem hồ sơ ẩn danh để duyệt y tế (MEDICAL_REVIEW)")}
                </span>
                <span className="mt-0.5 block text-sm text-ink-2">
                  {tr("Áp dụng khi bạn chọn mục tiêu Theo chỉ định y tế hoặc có bệnh nền thuộc diện duyệt. Rút lại sẽ tạm khóa lộ trình, Nhật ký vẫn dùng bình thường.")}
                </span>
              </span>
            </label>}
            <label className="flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 shrink-0 accent-[var(--color-accent-strong)]"
                checked={cloudMedConsent}
                disabled={privacySaving}
                onChange={(e) => toggleMedicalConsent('CLOUD_AI_MEDICAL', e.target.checked)}
              />
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-ink">
                  {tr("Cho phép gửi mức calo chỉ định y tế tới AI đám mây (CLOUD_AI_MEDICAL)")}
                </span>
                <span className="mt-0.5 block text-sm text-ink-2">
                  {tr("Nếu tắt, mọi tác vụ AI khi bạn có chỉ định sẽ chỉ chạy AI nội bộ (hoặc dự phòng an toàn). Ghi chú chuyên môn và thông tin tự gửi không bao giờ được gửi tới Gemini.")}
                </span>
              </span>
            </label>
          </div>
          <p className="mt-4 border-t border-rule-2 pt-3 text-sm font-medium text-ink-2">
            {termsConsent
              ? trf('Bạn đã đồng ý Chính sách quyền riêng tư phiên bản {0} ngày {1}.', termsConsent.version, new Date(termsConsent.created_at).toLocaleDateString(locale)) + ' '
              : tr('Chưa có bản ghi đồng ý (tài khoản tạo trước khi có bước đồng ý).') + ' '}
            <Link to="/privacy" className="font-semibold text-accent-strong underline underline-offset-2">{tr("Xem chính sách")}</Link>
          </p>
        </section>

        {err && <Alert tone="danger">{tr(err)}</Alert>}

        {tab === 'account' && dirty && (!birthDateValid || !metricsValid) && (
          <Alert tone="warning">{tr("Điền đủ mục Hồ sơ sức khỏe thì mới lưu được thay đổi.")}</Alert>
        )}

        {(tab !== 'privacy' || dirty) && (
          <div className="sticky bottom-3 z-10 flex justify-end gap-3 rounded-md border border-rule-2 bg-paper-2 p-3 shadow-card">
            <Btn type="button" variant="subtle" className="min-w-24 text-base" onClick={() => requestLeave(-1)}>
              {tr("Huỷ")}
            </Btn>
            <Btn type="submit" variant="primary" className="text-base" disabled={saving || !fullNameValid || !birthDateValid || !metricsValid || targetBlocked}>
              {savedRecently ? <Check size={16} /> : <Save size={16} />}
              {saving ? tr('Đang lưu…') : savedRecently ? tr('Đã lưu') : tr('Lưu thay đổi')}
            </Btn>
          </div>
        )}
      </form>

      {attachmentOpen && <MedicalAttachmentPicker files={medicalFiles} onChange={setMedicalFiles} onClose={()=>setAttachmentOpen(false)} />}
      <Toast toast={toast} position="top" />

      <Modal open={pendingTarget !== null} onClose={() => setPendingTarget(null)}
        icon={<AlertTriangle size={18} />} tone="warning" title={tr("Bạn chưa lưu thay đổi")}
        footer={<>
          <Btn variant="ghost" onClick={() => setPendingTarget(null)} disabled={saving}>{tr("Ở lại")}</Btn>
          <Btn variant="danger-subtle" onClick={discardAndLeave} disabled={saving}>{tr("Bỏ thay đổi")}</Btn>
          <Btn variant="primary" onClick={saveAndLeave} disabled={saving || !fullNameValid || !birthDateValid || !metricsValid || targetBlocked}>
            {saving ? tr('Đang lưu…') : tr('Lưu và rời đi')}
          </Btn>
        </>}>
        <p className="text-sm text-ink-2">{tr("Bạn đang chỉnh sửa hồ sơ. Nếu rời trang bây giờ, các thay đổi chưa lưu sẽ bị mất.")}</p>
      </Modal>
    </div>
  );
}

// ── Helper components ──────────────────────────────────────────

function FieldGroup({ label, hint, children }) {
  return (
    <div>
      <label className="mb-1 block text-base font-semibold text-ink">{label}</label>
      {children}
      {hint && <p className="mt-1 text-sm font-medium text-ink-2">{hint}</p>}
    </div>
  );
}
