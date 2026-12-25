import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import DurationRequests from '../components/DurationRequests.jsx';
import {
  AlertTriangle, CheckCircle2, ClipboardCheck, Save, ShieldCheck, Sparkles, UtensilsCrossed, XCircle,
} from 'lucide-react';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { api } from '../lib/api.js';
import { Alert, Btn, Card, Field } from '../components/ui.jsx';
import WarningList from '../components/WarningList.jsx';

const TABS = [
  { key: 'PENDING_EXPERT_REVIEW', label: 'Chờ duyệt cấp 2' },
  { key: 'ACTIVE', label: 'Đã kích hoạt' },
  { key: 'CANCELLED', label: 'Đã yêu cầu tạo lại' },
  { key: 'ALL', label: 'Tất cả' },
  { key: 'DURATION', label: 'Đổi thời lượng' },
];

const STATUS_LABELS = {
  PENDING_EXPERT_REVIEW: 'Chờ duyệt cấp 2',
  ACTIVE: 'Đã kích hoạt',
  REVISED: 'Đã thay thế',
  COMPLETED: 'Đã hoàn thành',
  CANCELLED: 'Đã yêu cầu tạo lại',
};

const STATUS_BADGE = {
  PENDING_EXPERT_REVIEW: 'bg-warning-soft text-warning-strong',
  ACTIVE: 'bg-accent-soft text-accent-strong',
  REVISED: 'bg-paper-3 text-muted',
  COMPLETED: 'bg-info-soft text-info',
  CANCELLED: 'bg-danger-soft text-danger',
};

const GOAL_LABELS = {
  LOSE_WEIGHT: 'Giảm cân',
  GAIN_MUSCLE: 'Tăng cơ',
  GAIN_WEIGHT: 'Tăng cân',
  MAINTAIN: 'Duy trì cân nặng',
  MEDICAL: 'Theo chỉ định y tế',
};

export default function ExpertPlanReviews() {
  const { trAdmin, adminLocale } = useAdminTranslation();
  const [searchParams] = useSearchParams();
  const [statusTab, setStatusTab] = useState(searchParams.get('tab') === 'duration' ? 'DURATION' : 'PENDING_EXPERT_REVIEW');
  const [items, setItems] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [exercisesCatalog, setExercisesCatalog] = useState([]);

  // Bản nháp chỉnh sửa lộ trình của chuyên viên
  const [editTargetKcal, setEditTargetKcal] = useState('');
  const [editDays, setEditDays] = useState([]);
  const [editNote, setEditNote] = useState('');
  const [activeDayIdx, setActiveDayIdx] = useState(0);
  const [dirty, setDirty] = useState(false);
  // Kết quả tra kho món theo từng bữa: { 'dayIdx-mealIdx': { source, kcal, found, warnings } }
  const [mealLookups, setMealLookups] = useState({});
  const [lookupBusyKey, setLookupBusyKey] = useState(null);

  useEffect(() => {
    api.exercises().then((rows) => setExercisesCatalog(rows || [])).catch(() => {});
  }, []);

  function hydrateEditor(data) {
    setDetail(data);
    setEditTargetKcal(String(data.daily_kcal_target ?? ''));
    const clonedDays = JSON.parse(JSON.stringify(data.content?.days || []));
    setEditDays(clonedDays);
    setEditNote(data.expert_review_note || '');
    setActiveDayIdx(0);
    setDirty(false);
  }

  function loadList(targetStatus = statusTab) {
    setLoading(true);
    setError(null);
    api.expertPlanReviews(targetStatus)
      .then((rows) => setItems(rows || []))
      .catch((e) => setError(e.message || trAdmin('Không tải được danh sách lộ trình chờ duyệt.')))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    setSelectedId(null);
    setDetail(null);
    if (statusTab !== 'DURATION') loadList(statusTab);
  }, [statusTab]); // eslint-disable-line react-hooks/exhaustive-deps

  async function openDetail(id) {
    setSelectedId(id);
    setDetailLoading(true);
    setError(null);
    setFeedback(null);
    try {
      const data = await api.expertPlanReviewDetail(id);
      hydrateEditor(data);
    } catch (e) {
      setDetail(null);
      setError(e.message || trAdmin('Không thể mở chi tiết lộ trình.'));
    } finally {
      setDetailLoading(false);
    }
  }

  function updateMeal(dayIdx, mealIdx, patch) {
    setDirty(true);
    setEditDays((prev) => prev.map((d, di) => {
      if (di !== dayIdx) return d;
      return {
        ...d,
        meals: (d.meals || []).map((m, mi) => (mi === mealIdx ? { ...m, ...patch } : m)),
      };
    }));
  }

  async function lookupMeal(dayIdx, mealIdx, name) {
    const key = `${dayIdx}-${mealIdx}`;
    const term = (name || '').trim();
    if (term.length < 2 || !detail?.id) return;
    setLookupBusyKey(key);
    try {
      const res = await api.expertPlanMealLookup(detail.id, term);
      setMealLookups((prev) => ({ ...prev, [key]: res }));
      // Tìm thấy trong kho → điền sẵn kcal để chuyên viên khỏi gõ tay
      if (res.found && res.kcal != null) updateMeal(dayIdx, mealIdx, { kcal: Math.round(res.kcal) });
    } catch (e) {
      setMealLookups((prev) => ({ ...prev, [key]: { error: e.message || 'Lỗi tra kho' } }));
    } finally {
      setLookupBusyKey(null);
    }
  }

  function updateExercise(dayIdx, patch) {
    setDirty(true);
    setEditDays((prev) => prev.map((d, di) => (di === dayIdx ? { ...d, exercise: { ...(d.exercise || {}), ...patch } } : d)));
  }

  async function handleSaveAndValidate() {
    if (!detail) return;
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const payload = {
        daily_kcal_target: Number(editTargetKcal) || detail.daily_kcal_target,
        days: editDays.map((d, idx) => ({
          day: idx + 1,
          meals: (d.meals || []).map((m) => ({
            type: m.type || 'Bữa ăn',
            name: String(m.name || '').trim(),
            kcal: Math.max(50, Math.round(Number(m.kcal) || 0)),
            notes: m.notes || null,
          })),
          exercise: {
            name: String(d.exercise?.name || '').trim(),
            duration_min: Math.max(0, Math.round(Number(d.exercise?.duration_min ?? 30) || 0)),
            calories_kcal: Math.max(0, Math.round(Number(d.exercise?.calories_kcal ?? 120) || 0)),
          },
          note: d.note || null,
        })),
        expert_review_note: editNote.trim() || null,
      };
      const updated = await api.expertUpdatePlanReview(detail.id, payload);
      hydrateEditor(updated);
      setFeedback({
        tone: updated.validation?.ok ? 'success' : 'warning',
        text: updated.validation?.ok
          ? trAdmin('Đã lưu chỉnh sửa và đạt kiểm tra an toàn.')
          : trAdmin('Đã lưu bản nháp nhưng vẫn còn cảnh báo an toàn cần sửa trước khi kích hoạt.'),
      });
      loadList(statusTab);
    } catch (e) {
      setError(e.message || trAdmin('Không thể lưu chỉnh sửa lộ trình.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleApprove() {
    if (!detail) return;
    if (dirty) {
      setError(trAdmin('Bạn vừa chỉnh sửa nội dung: hãy bấm "Lưu & Kiểm tra lại" trước khi phê duyệt kích hoạt.'));
      return;
    }
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      await api.expertApprovePlanReview(detail.id, {
        expert_review_note: editNote.trim() || null,
      });
      setFeedback({ tone: 'success', text: trAdmin('Đã phê duyệt và kích hoạt lộ trình cho người dùng.') });
      setDetail(null);
      setSelectedId(null);
      loadList(statusTab);
    } catch (e) {
      setError(e.message || trAdmin('Lộ trình chưa đạt kiểm tra an toàn để kích hoạt.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    if (!detail) return;
    if (!editNote.trim() || editNote.trim().length < 2) {
      setError(trAdmin('Vui lòng nhập nhận xét/lý do yêu cầu tạo lại lộ trình.'));
      return;
    }
    setBusy(true);
    setError(null);
    setFeedback(null);
    try {
      await api.expertRejectPlanReview(detail.id, { expert_review_note: editNote.trim() });
      setFeedback({ tone: 'success', text: trAdmin('Đã từ chối bản nháp và yêu cầu tạo lại lộ trình mới.') });
      setDetail(null);
      setSelectedId(null);
      loadList(statusTab);
    } catch (e) {
      setError(e.message || trAdmin('Không thể từ chối lộ trình.'));
    } finally {
      setBusy(false);
    }
  }

  const currentDay = editDays[activeDayIdx] || null;
  const currentDayKcal = (currentDay?.meals || []).reduce((acc, m) => acc + (Number(m.kcal) || 0), 0);
  const canApprove = Boolean(detail && detail.status === 'PENDING_EXPERT_REVIEW' && !dirty && detail.validation?.ok);
  const isEditable = detail?.status === 'PENDING_EXPERT_REVIEW';

  return (
    <div className="space-y-6">
      <header>
        <h1 className="flex items-center gap-2 font-display text-2xl font-bold text-ink sm:text-3xl">
          <UtensilsCrossed size={26} className="text-accent-strong" aria-hidden="true" />
          {trAdmin('Duyệt lộ trình AI')}
        </h1>
        <p className="mt-1 text-base text-ink-2">
          {trAdmin('Kiểm tra mọi lộ trình AI mới, chỉnh sửa món ăn hoặc bài tập chưa hợp lý và phê duyệt trước khi áp dụng cho người dùng.')}
        </p>
      </header>

      <div className="flex flex-wrap gap-2 border-b border-paper-3 pb-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => { setStatusTab(t.key); setFeedback(null); setError(null); }}
            className={`rounded-md px-3.5 py-2 text-sm font-semibold transition-colors ${
              statusTab === t.key
                ? 'bg-accent-strong text-white shadow-whisper'
                : 'bg-paper-2 text-ink-2 hover:bg-paper-3 hover:text-ink'
            }`}
          >
            {trAdmin(t.label)}
          </button>
        ))}
      </div>

      {feedback && <Alert tone={feedback.tone}>{feedback.text}</Alert>}
      {error && <Alert tone="danger">{trAdmin(error)}</Alert>}

      {statusTab === 'DURATION' ? <DurationRequests /> : (
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Cột trái: Danh sách lộ trình */}
        <div className="space-y-3 lg:col-span-4">
          {loading ? (
            <Card className="p-6 text-center text-sm text-muted">{trAdmin('Đang tải danh sách lộ trình…')}</Card>
          ) : items.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted">
              {trAdmin('Không có lộ trình nào ở trạng thái {0}.', trAdmin(TABS.find((t) => t.key === statusTab)?.label || statusTab))}
            </Card>
          ) : (
            items.map((item) => {
              const health = item.health_summary || {};
              const active = selectedId === item.id;
              return (
                <Card
                  key={item.id}
                  role="button"
                  tabIndex={0}
                  aria-pressed={active}
                  onClick={() => openDetail(item.id)}
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDetail(item.id); } }}
                  className={`cursor-pointer space-y-2 p-4 transition-colors ${
                    active ? 'ring-2 ring-accent-strong bg-paper-2' : 'hover:bg-paper-3/60'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${STATUS_BADGE[item.status] || 'bg-paper-3 text-ink-2'}`}>
                      {trAdmin(STATUS_LABELS[item.status] || item.status)}
                    </span>
                    <span className="text-xs font-medium text-muted">
                      v{item.version} · {item.days_count} {trAdmin('ngày')}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-ink">
                    {trAdmin(GOAL_LABELS[item.goal] || item.goal)} · {item.daily_kcal_target} kcal/ngày
                  </p>
                  {item.has_medical_review_consent ? (
                    <div className="space-y-0.5 text-xs text-ink-2">
                      <p>{trAdmin('Bệnh nền:')} {(health.conditions || []).join(', ') || trAdmin('Không có')}</p>
                      <p>{trAdmin('Dị ứng:')} {(health.allergies || []).join(', ') || trAdmin('Không có')}</p>
                    </div>
                  ) : (
                    <p className="text-xs text-danger">{trAdmin('Người dùng đã rút đồng ý MEDICAL_REVIEW')}</p>
                  )}
                  <div className="flex items-center justify-between pt-1">
                    <span className="text-xs text-muted">{new Date(item.created_at).toLocaleString(adminLocale)}</span>
                    {item.expert_edited && (
                      <span className="rounded bg-info-soft px-2 py-0.5 text-[11px] font-semibold text-info">
                        {trAdmin('Đã hiệu chỉnh')}
                      </span>
                    )}
                  </div>
                </Card>
              );
            })
          )}
        </div>

        {/* Cột phải: Chi tiết & Hiệu chỉnh từng ngày */}
        <div className="lg:col-span-8">
          {detailLoading ? (
            <Card className="p-8 text-center text-sm text-muted">{trAdmin('Đang tải chi tiết lộ trình…')}</Card>
          ) : !detail ? (
            <Card className="p-8 text-center text-sm text-muted">
              {trAdmin('Chọn một lộ trình ở danh sách bên trái để kiểm tra, chỉnh sửa và phê duyệt.')}
            </Card>
          ) : (
            <Card className="space-y-5 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule-2 pb-3">
                <div>
                  <h2 className="font-display text-lg font-bold text-ink">
                    {trAdmin('Chi tiết lộ trình AI (v{0})', detail.version)}
                  </h2>
                  <p className="text-xs text-muted">
                    {detail.gender || '—'} · {detail.age_range || '—'} · {detail.height_cm ?? '—'} cm · {detail.weight_kg ?? '—'} kg
                  </p>
                </div>
                <span className={`rounded-full px-3 py-1 text-xs font-bold ${STATUS_BADGE[detail.status] || 'bg-paper-3'}`}>
                  {trAdmin(STATUS_LABELS[detail.status] || detail.status)}
                </span>
              </div>

              {/* Tóm tắt bệnh lý & Chỉ định cấp 1 */}
              <div className="grid gap-3 rounded-md bg-paper-3 p-4 text-sm sm:grid-cols-2">
                <div>
                  <span className="text-muted">{trAdmin('Bệnh nền:')}</span>{' '}
                  <strong>{(detail.health_summary?.conditions || []).join(', ') || trAdmin('Không có')}</strong>
                </div>
                <div>
                  <span className="text-muted">{trAdmin('Dị ứng:')}</span>{' '}
                  <strong>{(detail.health_summary?.allergies || []).join(', ') || trAdmin('Không có')}</strong>
                </div>
                {detail.active_directive && (
                  <div className="sm:col-span-2 border-t border-rule-2 pt-2 text-xs text-ink-2">
                    <strong>{trAdmin('Chỉ định cấp 1 v{0}:', detail.active_directive.version)}</strong>{' '}
                    {detail.active_directive.approved_kcal_target
                      ? `${detail.active_directive.approved_kcal_target} kcal/ngày`
                      : trAdmin('Dùng công thức chuẩn')}
                    {detail.active_directive.guideline_notes ? ` · ${detail.active_directive.guideline_notes}` : ''}
                  </div>
                )}
              </div>

              {/* Kết quả Backend kiểm tra lại */}
              <div
                className={`rounded-md border p-4 text-sm ${
                  detail.validation?.ok
                    ? 'border-accent/40 bg-accent-soft/40 text-ink'
                    : 'border-danger/40 bg-danger-soft text-danger'
                }`}
              >
                <p className="flex items-center gap-2 font-semibold">
                  {detail.validation?.ok ? (
                    <>
                      <CheckCircle2 size={16} className="text-accent-strong" />
                      {trAdmin('Kiểm tra an toàn đạt yêu cầu (Kcal, dị ứng, ràng buộc y tế)')}
                    </>
                  ) : (
                    <>
                      <AlertTriangle size={16} />
                      {trAdmin('Chưa đạt kiểm tra an toàn - cần chỉnh sửa trước khi phê duyệt')}
                    </>
                  )}
                </p>
                {detail.validation?.reasons?.length > 0 && (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
                    {detail.validation.reasons.map((r, idx) => (
                      <li key={idx}>{r.message}</li>
                    ))}
                  </ul>
                )}
                {detail.validation?.warnings?.length > 0 && (
                  <div className="mt-2 border-t border-rule-2 pt-2 text-xs text-ink-2">
                    <p className="font-semibold">{trAdmin('Lưu ý từ khóa thực đơn:')}</p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-5">
                      {detail.validation.warnings.slice(0, 6).map((w, idx) => (
                        <li key={idx}>{w.message}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Thanh chọn ngày & mục tiêu kcal */}
              <div className="space-y-3 border-t border-rule-2 pt-3">
                <div className="flex flex-wrap items-end justify-between gap-3">
                  <label className="block space-y-1 text-sm">
                    <span className="font-semibold text-ink">{trAdmin('Mục tiêu kcal/ngày')}</span>
                    <Field
                      type="number"
                      min={1200}
                      max={4000}
                      disabled={!isEditable}
                      value={editTargetKcal}
                      onChange={(e) => { setEditTargetKcal(e.target.value); setDirty(true); }}
                      className="w-40"
                    />
                  </label>
                  {detail.meta?.preference_short_note && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-paper-3 px-3 py-1 text-xs font-medium text-ink-2">
                      <Sparkles size={13} className="text-accent-strong" />
                      {detail.meta.preference_meal_hits}/{detail.days_count * 3} bữa thích · {detail.meta.preference_short_note}
                    </span>
                  )}
                </div>

                <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto pt-1">
                  {editDays.map((d, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setActiveDayIdx(idx)}
                      className={`rounded-sm px-2.5 py-1 text-xs font-semibold transition-colors ${
                        activeDayIdx === idx
                          ? 'bg-accent-strong text-white'
                          : 'bg-paper-3 text-ink-2 hover:bg-paper-2 hover:text-ink'
                      }`}
                    >
                      {trAdmin('Ngày')} {d.day || idx + 1}
                    </button>
                  ))}
                </div>
              </div>

              {/* Toàn bộ lộ trình: đọc nhanh tất cả các ngày */}
              <details className="rounded-md border border-rule-2 bg-paper-2" open>
                <summary className="cursor-pointer select-none px-4 py-3 text-sm font-bold text-ink">
                  {trAdmin('Toàn bộ lộ trình')} ({editDays.length} {trAdmin('ngày')})
                </summary>
                <ul className="max-h-[28rem] space-y-2 overflow-y-auto border-t border-rule-2 p-3">
                  {editDays.map((d, idx) => {
                    const total = (d.meals || []).reduce((acc, m) => acc + (Number(m.kcal) || 0), 0);
                    return (
                      <li key={idx} className={`rounded-sm p-3 text-sm ${activeDayIdx === idx ? 'bg-accent-soft' : 'bg-paper-3'}`}>
                        <button type="button" onClick={() => setActiveDayIdx(idx)} className="flex w-full items-center justify-between gap-2 text-left font-bold text-ink">
                          <span>{trAdmin('Ngày')} {d.day || idx + 1}</span>
                          <span className="text-xs text-accent-strong">{total} kcal</span>
                        </button>
                        <ul className="mt-1.5 space-y-0.5 text-xs text-ink-2">
                          {(d.meals || []).map((m, mi) => (
                            <li key={mi}><strong>{m.type}:</strong> {m.name} · {m.kcal} kcal</li>
                          ))}
                          {d.exercise?.name && (
                            <li><strong>{trAdmin('Vận động')}:</strong> {d.exercise.name} · {d.exercise.duration_min} {trAdmin('phút')} · {d.exercise.calories_kcal} kcal</li>
                          )}
                        </ul>
                      </li>
                    );
                  })}
                </ul>
              </details>

              {/* Trình chỉnh sửa từng ngày */}
              {currentDay && (
                <div className="space-y-3 rounded-md border border-rule-2 bg-paper-2 p-4">
                  <div className="flex items-center justify-between">
                    <h3 className="font-display text-base font-bold text-ink">
                      {trAdmin('Ngày')} {currentDay.day || activeDayIdx + 1}
                    </h3>
                    <span className="text-xs font-semibold text-accent-strong">
                      {trAdmin('Tổng bữa trong ngày:')} {currentDayKcal} kcal
                    </span>
                  </div>

                  <div className="space-y-2.5">
                    {(currentDay.meals || []).map((meal, mIdx) => {
                      const lookupKey = `${activeDayIdx}-${mIdx}`;
                      const lookup = mealLookups[lookupKey];
                      return (
                      <div key={mIdx} className="space-y-1.5 rounded-sm bg-paper-3 p-3">
                        <div className="grid gap-2 sm:grid-cols-12">
                          <div className="sm:col-span-2 flex items-center text-xs font-bold text-ink">
                            {meal.type}
                          </div>
                          <div className="sm:col-span-6">
                            <Field
                              type="text"
                              disabled={!isEditable}
                              value={meal.name || ''}
                              onChange={(e) => updateMeal(activeDayIdx, mIdx, { name: e.target.value })}
                              onBlur={(e) => lookupMeal(activeDayIdx, mIdx, e.target.value)}
                              placeholder={trAdmin('Tên món ăn & định lượng')}
                              className="w-full text-sm"
                            />
                          </div>
                          <div className="sm:col-span-1 flex items-center">
                            <Btn
                              type="button"
                              variant="ghost"
                              disabled={!isEditable || lookupBusyKey === lookupKey || (meal.name || '').trim().length < 2}
                              onClick={() => lookupMeal(activeDayIdx, mIdx, meal.name)}
                              title={trAdmin('Tra kho dữ liệu món ăn: lấy kcal và kiểm tra dị ứng/bệnh nền')}
                              className="min-h-9 w-full px-1"
                            >
                              <UtensilsCrossed size={16} aria-hidden="true" />
                            </Btn>
                          </div>
                          <div className="sm:col-span-3 flex items-center gap-1">
                            <Field
                              type="number"
                              min={50}
                              max={2500}
                              disabled={!isEditable}
                              value={meal.kcal ?? ''}
                              onChange={(e) => updateMeal(activeDayIdx, mIdx, { kcal: Number(e.target.value) })}
                              className="w-full text-sm"
                            />
                            <span className="text-xs text-muted">kcal</span>
                          </div>
                        </div>
                        {lookup?.error && (
                          <p className="text-xs text-danger">{lookup.error}</p>
                        )}
                        {lookup && !lookup.error && (
                          <p className={`text-xs font-semibold ${lookup.found ? 'text-ink-2' : 'text-muted'}`}>
                            {lookup.found
                              ? `${lookup.source === 'AI ước tính' ? trAdmin('AI ước tính:') : trAdmin('Tra kho:')} ${Math.round(lookup.kcal)} kcal · ${lookup.matched_name && lookup.matched_name !== lookup.source ? `${lookup.matched_name} · ` : ''}${lookup.source}`
                              : lookup.ai_error
                                ? trAdmin('Kho & AI đều chưa xác định được — hãy nhập kcal thủ công.')
                                : trAdmin('Không có trong kho dữ liệu — hãy nhập kcal thủ công.')}
                          </p>
                        )}
                        {lookup?.warnings?.length > 0 && <WarningList warnings={lookup.warnings} compact />}
                      </div>
                      );
                    })}
                  </div>

                  {/* Vận động trong ngày */}
                  <div className="grid gap-2 rounded-sm bg-paper-3 p-3 sm:grid-cols-12">
                    <div className="sm:col-span-2 flex items-center text-xs font-bold text-ink">
                      {trAdmin('Vận động')}
                    </div>
                    <div className="sm:col-span-5">
                      <Field
                        type="text"
                        list="expert-safe-exercises"
                        disabled={!isEditable}
                        value={currentDay.exercise?.name || ''}
                        onChange={(e) => updateExercise(activeDayIdx, { name: e.target.value })}
                        placeholder={trAdmin('Tên bài tập trong danh mục')}
                        className="w-full text-sm"
                      />
                      <datalist id="expert-safe-exercises">
                        {exercisesCatalog.map((ex) => (
                          <option key={ex.id} value={ex.name} />
                        ))}
                      </datalist>
                    </div>
                    <div className="sm:col-span-2 flex items-center gap-1">
                      <Field
                        type="number"
                        min={1}
                        max={600}
                        disabled={!isEditable}
                        value={currentDay.exercise?.duration_min ?? ''}
                        onChange={(e) => updateExercise(activeDayIdx, { duration_min: Number(e.target.value) })}
                        className="w-full text-sm"
                      />
                      <span className="text-xs text-muted">{trAdmin('phút')}</span>
                    </div>
                    <div className="sm:col-span-3 flex items-center gap-1">
                      <Field
                        type="number"
                        min={1}
                        max={3000}
                        disabled={!isEditable}
                        value={currentDay.exercise?.calories_kcal ?? ''}
                        onChange={(e) => updateExercise(activeDayIdx, { calories_kcal: Number(e.target.value) })}
                        className="w-full text-sm"
                      />
                      <span className="text-xs text-muted">kcal</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Nhận xét của chuyên viên */}
              <label className="block space-y-1 text-sm">
                <span className="font-semibold text-ink">{trAdmin('Ghi chú chuyên viên (hiển thị cho người dùng)')}</span>
                <textarea
                  rows={2}
                  disabled={!isEditable}
                  value={editNote}
                  onChange={(e) => { setEditNote(e.target.value); setDirty(true); }}
                  placeholder={trAdmin('Ví dụ: Đã điều chỉnh bữa tối nhẹ đạm hơn phù hợp chỉ định...')}
                  className="w-full rounded-sm bg-paper-2 p-2.5 text-sm text-ink shadow-hairline"
                />
              </label>

              {isEditable ? (
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-rule-2 pt-3">
                  <Btn type="button" variant="danger-subtle" disabled={busy} onClick={handleReject}>
                    <XCircle size={15} />
                    {trAdmin('Yêu cầu tạo lại')}
                  </Btn>

                  <div className="flex flex-wrap gap-2">
                    <Btn type="button" variant="subtle" disabled={busy} onClick={handleSaveAndValidate}>
                      <Save size={15} />
                      {trAdmin('Lưu & Kiểm tra lại')}
                    </Btn>
                    <Btn
                      type="button"
                      variant="primary"
                      disabled={busy || !canApprove}
                      onClick={handleApprove}
                    >
                      <ClipboardCheck size={15} />
                      {trAdmin('Phê duyệt & Kích hoạt lộ trình')}
                    </Btn>
                  </div>
                </div>
              ) : (
                <div className="rounded-md bg-paper-3 p-3 text-sm text-ink-2">
                  <p className="flex items-center gap-1.5 font-semibold text-ink">
                    <ShieldCheck size={16} className="text-accent-strong" />
                    {trAdmin('Trạng thái:')} {trAdmin(STATUS_LABELS[detail.status] || detail.status)}
                  </p>
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
      )}
    </div>
  );
}
