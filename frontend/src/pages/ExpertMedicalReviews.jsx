import { useEffect, useState } from 'react';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import {
  ClipboardCheck, ShieldCheck, Stethoscope, XCircle,
} from 'lucide-react';
import MedicalDocumentList from '../components/MedicalDocumentList.jsx';
import ExpertMedicalAssistance from '../components/ExpertMedicalAssistance.jsx';
import MedicalAssessment from '../components/MedicalAssessment.jsx';
import ExpertHealthProfileModal from '../components/ExpertHealthProfileModal.jsx';
import ReviewedHealthProfile from '../components/ReviewedHealthProfile.jsx';
import { useReviewedHealthCopy } from '../lib/reviewedHealthCopy.js';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { api } from '../lib/api.js';
import { Alert, Btn, Card, Field, Select } from '../components/ui.jsx';

const TABS = [
  { key: 'PENDING', label: 'Chờ duyệt' },
  { key: 'NEED_MORE_INFO', label: 'Cần bổ sung hồ sơ' },
  { key: 'APPROVED', label: 'Đã duyệt' },
  { key: 'ADJUSTED', label: 'Điều chỉnh' },
  { key: 'SEE_DOCTOR', label: 'Gặp bác sĩ' },
  { key: 'CLEARED', label: 'Đã đánh giá / Thoát diện kiểm soát' },
  { key: 'ALL', label: 'Tất cả' },
];

const TRIGGER_LABELS = {
  DOCUMENT_UPLOAD: 'Tài liệu mới tải lên',
  INITIAL: 'Hồ sơ ban đầu',
  CHECKIN: 'Sau báo cáo tiến độ',
  MISSED_CHECKIN: 'Quá hạn check-in',
  PROFILE_CHANGED: 'Hồ sơ vừa thay đổi',
  EXPIRED: 'Chỉ định hết hạn',
  RESUBMIT: 'Gửi lại sau khám',
};

const GOAL_LABELS = {
  LOSE_WEIGHT: 'Giảm cân',
  GAIN_MUSCLE: 'Tăng cơ',
  GAIN_WEIGHT: 'Tăng cân',
  MAINTAIN: 'Duy trì cân nặng',
  MEDICAL: 'Theo chỉ định y tế',
};

const STATUS_BADGE = {
  PENDING: 'bg-warning-soft text-warning-strong',
  NEED_MORE_INFO: 'bg-warning-soft text-warning-strong',
  APPROVED: 'bg-accent-soft text-accent-strong',
  ADJUSTED: 'bg-info-soft text-info',
  SEE_DOCTOR: 'bg-danger-soft text-danger',
  CLEARED: 'bg-paper-3 text-ink-2',
  SUPERSEDED: 'bg-paper-3 text-muted',
};

const STATUS_LABELS = {
  PENDING: 'Chờ duyệt',
  NEED_MORE_INFO: 'Cần bổ sung hồ sơ',
  APPROVED: 'Đã duyệt',
  ADJUSTED: 'Điều chỉnh',
  SEE_DOCTOR: 'Gặp bác sĩ',
  CLEARED: 'Thoát diện kiểm soát',
  SUPERSEDED: 'Đã thay thế',
};

const reviewLabel = item => item.trigger_type === 'DOCUMENT_UPLOAD' && item.status === 'CLEARED' ? 'Đã đánh giá tài liệu' : STATUS_LABELS[item.status] || item.status;

export default function ExpertMedicalReviews() {
  const ht = useReviewedHealthCopy();
  const [profileOpen,setProfileOpen] = useState(false);
  const mt = useMedicalCopy();
  const [documents, setDocuments] = useState([]);
  const [documentsVerified, setDocumentsVerified] = useState(false);
  const [invalidDocument,setInvalidDocument] = useState(false);
  const { trAdmin, adminLocale } = useAdminTranslation();
  const [statusTab, setStatusTab] = useState('PENDING');
  const [items, setItems] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [feedback, setFeedback] = useState(null);

  const [form, setForm] = useState({
    decision: 'APPROVED',
    approved_kcal_target: '',
    guideline_notes: '',
    macro_reference_notes: '',
    source_reference: '',
    expires_days: 90,
    is_doctor_ordered: false,
    reviewer_note: '',
  });

  function loadList(targetStatus = statusTab) {
    setLoading(true);
    setError(null);
    api.expertMedicalReviews(targetStatus)
      .then((rows) => {
        setItems(rows || []);
      })
      .catch((e) => setError(e.message || trAdmin("Không tải được danh sách hồ sơ y tế.")))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadList(statusTab);
    setSelectedId(null);
    setDetail(null);
  }, [statusTab]); // eslint-disable-line react-hooks/exhaustive-deps

  async function openDetail(id) {
    setProfileOpen(false);
    setSelectedId(id);
    setDetailLoading(true); setDocuments([]); setDocumentsVerified(false);setInvalidDocument(false);
    setError(null);
    setFeedback(null);
    try {
      const [data, docs] = await Promise.all([api.expertMedicalReviewDetail(id), api.expertMedicalDocuments(id)]);
      setDocuments(docs);
      setDetail(data);
      const prevDir = data.active_directive;
      setForm({
        decision: 'APPROVED',
        approved_kcal_target: prevDir?.approved_kcal_target ? String(prevDir.approved_kcal_target) : '',
        guideline_notes: prevDir?.guideline_notes || '',
        macro_reference_notes: prevDir?.macro_reference_notes || '',
        source_reference: prevDir?.source_reference || '',
        expires_days: 90,
        is_doctor_ordered: Boolean(prevDir?.is_doctor_ordered),
        reviewer_note: data.reviewer_note || '',
      });
    } catch (e) {
      setDetail(null);
      setError(e.message || trAdmin("Không thể mở chi tiết hồ sơ y tế."));
    } finally {
      setDetailLoading(false);
    }
  }

  async function submitDecision(event) {
    event.preventDefault();
    if (!detail) return;
    if (form.decision === 'NEED_MORE_INFO' && !form.reviewer_note?.trim()) {
      setError(trAdmin("Vui lòng nhập nhận xét nêu rõ thông tin cần người dùng bổ sung."));
      return;
    }
    if (['APPROVED', 'ADJUSTED'].includes(form.decision) && documents.length && !documentsVerified) { setError(mt('verify')); return; }
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const kcalRaw = String(form.approved_kcal_target || '').trim();
      const payload = {
        rejection_reason:invalidDocument ? 'INVALID_MEDICAL_DOCUMENT' : null,
        decision: form.decision,
        documents_verified: documentsVerified,
        document_ids: documents.map((doc) => doc.id),
        approved_kcal_target: kcalRaw ? Number(kcalRaw) : null,
        guideline_notes: form.guideline_notes?.trim() || null,
        macro_reference_notes: form.macro_reference_notes?.trim() || null,
        source_reference: form.source_reference?.trim() || null,
        expires_days: Number(form.expires_days) || 90,
        is_doctor_ordered: Boolean(form.is_doctor_ordered),
        reviewer_note: form.reviewer_note?.trim() || null,
      };
      const res = await api.expertDecideMedicalReview(detail.id, payload);
      setFeedback({
        tone: 'success',
        text: trAdmin("Đã xử lý hồ sơ với quyết định: {0}.", trAdmin(STATUS_LABELS[res.status] || res.status)),
      });
      setDetail(null);
      setSelectedId(null);
      loadList(statusTab);
    } catch (e) {
      setError(e.message || trAdmin("Không thể lưu quyết định duyệt y tế."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="flex items-center gap-2 font-display text-2xl font-bold text-ink sm:text-3xl">
          <Stethoscope size={26} className="text-accent-strong" aria-hidden="true" />
          {trAdmin("Duyệt hồ sơ y tế")}
        </h1>
        <p className="mt-1 text-base text-ink-2">
          {mt('expertIntro')}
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

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-5">
          {loading ? (
            <Card className="p-6 text-center text-sm text-muted">{trAdmin("Đang tải hàng đợi…")}</Card>
          ) : items.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted">
              {trAdmin("Không có yêu cầu duyệt nào ở trạng thái {0}.", trAdmin(TABS.find((t) => t.key === statusTab)?.label || statusTab))}
            </Card>
          ) : (
            items.map((item) => {
              const health = item.health_summary || {};
              const active = selectedId === item.id;
              return (
                <Card
                  key={item.id}
                  className={`space-y-2 p-4 transition-colors ${
                    active ? 'ring-2 ring-accent-strong' : 'hover:bg-paper-3/60'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${STATUS_BADGE[item.status] || 'bg-paper-3 text-ink-2'}`}>
                      {trAdmin(reviewLabel(item))}
                    </span>
                    <span className="text-xs font-medium text-muted">
                      {new Date(item.created_at).toLocaleString(adminLocale)}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-ink">
                    {trAdmin(TRIGGER_LABELS[item.trigger_type] || item.trigger_type)}
                    {item.pending_triggers?.length > 0 && ` (+${item.pending_triggers.join(', ')})`}
                  </p>
                  {item.has_medical_review_consent ? (
                    <div className="space-y-1 text-xs text-ink-2">
                      <p>{trAdmin("Mục tiêu:")} <strong>{trAdmin(GOAL_LABELS[health.goal] || health.goal || '—')}</strong></p>
                      <p>{trAdmin("Bệnh nền:")} {(health.conditions || []).join(', ') || trAdmin("Không có")}</p>
                      <p>{trAdmin("Dị ứng:")} {(health.allergies || []).join(', ') || trAdmin("Không có")}</p>
                      <p className={item.document_count ? '' : 'font-semibold text-warning-strong'}>{mt('fileCount')}: <strong>{item.document_count}</strong></p>
                    </div>
                  ) : (
                    <p className="flex items-center gap-1 text-xs font-medium text-danger">
                      <XCircle size={14} /> {trAdmin("Người dùng đã rút đồng ý MEDICAL_REVIEW")}
                    </p>
                  )}
                  <div className="pt-1">
                    <Btn
                      size="sm"
                      variant={active ? 'primary' : 'subtle'}
                      disabled={!item.has_medical_review_consent}
                      onClick={() => openDetail(item.id)}
                    >
                      {item.status === 'PENDING' ? trAdmin("Xem hồ sơ & Duyệt") : trAdmin("Xem chi tiết")}
                    </Btn>
                  </div>
                </Card>
              );
            })
          )}
        </div>

        <div className="lg:col-span-7">
          {detailLoading ? (
            <Card className="p-8 text-center text-sm text-muted">{trAdmin("Đang tải chi tiết ẩn danh…")}</Card>
          ) : !detail ? (
            <Card className="p-8 text-center text-sm text-muted">
              {trAdmin("Chọn một hồ sơ ở danh sách bên trái để xem chi tiết ẩn danh và đưa ra quyết định.")}
            </Card>
          ) : (
            <Card className="space-y-5 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule-2 pb-3">
                <div>
                  <h2 className="font-display text-lg font-bold text-ink">{trAdmin("Chi tiết hồ sơ ẩn danh")}</h2>
                  <p className="text-xs text-muted">
                    {trAdmin("Mã yêu cầu:")} {detail.id} {trAdmin("· Nguồn:")} {trAdmin(TRIGGER_LABELS[detail.trigger_type] || detail.trigger_type)}
                  </p>
                </div>
                <span className={`rounded-full px-3 py-1 text-xs font-bold ${STATUS_BADGE[detail.status] || 'bg-paper-3'}`}>
                  {trAdmin(reviewLabel(detail))}
                </span>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 rounded-md bg-paper-3 p-4 text-sm">
                <div><span className="text-muted">{trAdmin("Giới tính / Khoảng tuổi:")}</span> <strong>{detail.gender || '—'} · {detail.age_range || '—'}</strong></div>
                <div><span className="text-muted">{trAdmin("Chiều cao / Cân nặng:")}</span> <strong>{detail.height_cm ?? '—'} cm · {detail.weight_kg ?? '—'} kg</strong></div>
                <div className="sm:col-span-2">
                  <span className="text-muted">{trAdmin("Mục tiêu:")}</span>{' '}
                  <strong>{trAdmin(GOAL_LABELS[detail.health_summary?.goal] || detail.health_summary?.goal || '—')}</strong>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-muted">{trAdmin("Bệnh nền:")}</span>{' '}
                  <span>{(detail.health_summary?.conditions || []).join(', ') || trAdmin("Không có")}</span>
                </div>
                <div className="sm:col-span-2">
                  <span className="text-muted">{trAdmin("Dị ứng:")}</span>{' '}
                  <span>{(detail.health_summary?.allergies || []).join(', ') || trAdmin("Không có")}</span>
                </div>
              </div>

              {detail.user_submitted && Object.keys(detail.user_submitted).length > 0 && (
                <div className="space-y-1 rounded-md border border-rule-2 bg-paper p-4 text-sm">
                  <p className="font-semibold text-ink">{trAdmin("Thông tin người dùng gửi kèm (đã che định danh):")}</p>
                  {Object.entries(detail.user_submitted).map(([k, v]) => (
                    <p key={k} className="text-ink-2">
                      <strong>{k}:</strong> {Array.isArray(v) ? v.join(', ') : String(v)}
                    </p>
                  ))}
                </div>
              )}

              {detail.checkin_summary && (
                <div className="space-y-1 rounded-md bg-info-soft p-4 text-sm text-ink">
                  <p className="font-semibold">{trAdmin("Tóm tắt Đợt theo dõi #")}{detail.checkin_summary.period_number}:</p>
                  <p>
                    {trAdmin("Trạng thái:")} {detail.checkin_summary.status} {trAdmin("· Tuân thủ:")} {detail.checkin_summary.adherence_pct ?? '—'}{trAdmin("% · Biến thiên cân:")} {detail.checkin_summary.weight_change_kg ?? '—'} kg
                  </p>
                  {detail.checkin_summary.notes && <p>{trAdmin("Ghi chú:")} {detail.checkin_summary.notes}</p>}
                </div>
              )}

              <h3 className="font-display text-base font-bold text-ink">{mt('fileCount')} ({documents.length})</h3>
              <MedicalDocumentList key={detail.id} documents={documents} expert />
              {detail.status === 'PENDING' && !!documents.length && <div className="flex flex-wrap gap-3 rounded-xl bg-accent-soft p-4"><Btn type="button" variant="primary" onClick={() => setProfileOpen(true)}>{ht('open')}</Btn><Btn type="button" onClick={() => setForm(f => ({...f,decision:'NEED_MORE_INFO'}))}>{trAdmin('Yêu cầu bổ sung hồ sơ - người dùng nhập thêm thông tin')}</Btn>{(detail.needs_medical_review || detail.active_directive) && <Btn type="button" onClick={() => setForm(f => ({...f,decision:'SEE_DOCTOR'}))}>{trAdmin('Gặp bác sĩ')}</Btn>}</div>}
              {detail.document_assessment?.clinical_profile && <ReviewedHealthProfile profile={detail.document_assessment.clinical_profile} />}
              {detail.status === 'PENDING' && documents.length > 0 && <Btn type="button" variant="danger-subtle" onClick={()=>{setInvalidDocument(true);setForm(f=>({...f,decision:'NEED_MORE_INFO',reviewer_note:'Tài liệu tải lên không phải hồ sơ y tế hợp lệ. Vui lòng tải lại giấy khám, kết quả xét nghiệm hoặc chỉ định có nội dung rõ ràng.'}));}}>{trAdmin('Tài liệu tải lên không phải hồ sơ y tế hợp lệ')}</Btn>}
              {detail.document_assessment?.published_at && <MedicalAssessment result={detail.document_assessment} />}
              {['PENDING','NEED_MORE_INFO'].includes(detail.status) && documents.length > 0 && <ExpertMedicalAssistance hideAssessmentForm key={`${detail.id}:${documents.map(d => `${d.id}:${d.is_active}`).join(',')}`} reviewId={detail.id} documents={documents} onPublished={() => {loadList();openDetail(detail.id);}} />}
              {['APPROVED', 'ADJUSTED'].includes(detail.status) && <Btn type="button" onClick={async () => {
                try { await api.expertGenerateMedicalPlan(detail.id); setFeedback({tone: 'success', text: mt('ready')}); }
                catch { setError(mt('error')); }
              }}>{mt('retry')}</Btn>}
              {detail.status === 'PENDING' && !!documents.length && (detail.trigger_type !== 'DOCUMENT_UPLOAD' || detail.needs_medical_review || detail.active_directive) && <label className="flex gap-3 rounded-lg bg-accent-soft p-4 text-sm"><input type="checkbox" checked={documentsVerified} onChange={(e) => setDocumentsVerified(e.target.checked)} />{mt('verify')}</label>}
              {detail.status === 'PENDING' && documents.length > 0 && !['NEED_MORE_INFO','SEE_DOCTOR','CLEARED'].includes(form.decision) ? <p className="text-sm text-ink-2">{ht('personalize')}</p> : detail.status === 'PENDING' ? (
                <form onSubmit={submitDecision} className="space-y-4 border-t border-rule-2 pt-4">
                  <h3 className="font-display text-base font-bold text-ink">{trAdmin("Quyết định chuyên môn")}</h3>

                  <label className="block space-y-1 text-sm">
                    <span className="font-semibold text-ink">{trAdmin("Kết quả duyệt")}</span>
                    <Select
                      value={detail.needs_medical_review && form.decision === 'CLEARED' ? 'APPROVED' : form.decision}
                      onChange={(e) => {setInvalidDocument(false);setForm((f) => ({ ...f, decision: e.target.value }));}}
                      className="w-full"
                    >
                      {!documents.length && (detail.needs_medical_review || detail.active_directive || detail.trigger_type !== 'DOCUMENT_UPLOAD') && <><option value="APPROVED">{trAdmin("Chấp thuận - giữ cấu hình / tiếp tục lộ trình")}</option>
                      <option value="ADJUSTED">{trAdmin("Điều chỉnh chỉ định mới - yêu cầu tạo lại lộ trình")}</option></>}
                      <option value="NEED_MORE_INFO">{trAdmin("Yêu cầu bổ sung hồ sơ - người dùng nhập thêm thông tin")}</option>
                      {(detail.needs_medical_review || detail.active_directive || detail.trigger_type !== 'DOCUMENT_UPLOAD') && <option value="SEE_DOCTOR">{trAdmin("Khuyến nghị khám bác sĩ trực tiếp - khóa lộ trình")}</option>}
                      {!detail.needs_medical_review && detail.trigger_type !== 'DOCUMENT_UPLOAD' && (
                        <option value="CLEARED">{trAdmin("Thoát diện kiểm soát y tế (trở về luồng thường)")}</option>
                      )}
                    </Select>
                  </label>

                  {(form.decision === 'APPROVED' || form.decision === 'ADJUSTED') && (
                    <>
                      <div className="grid gap-3 sm:grid-cols-2">
                        <label className="block space-y-1 text-sm">
                          <span className="font-semibold text-ink">{trAdmin("Mức kcal chỉ định (tùy chọn khi chấp thuận)")}</span>
                          <Field
                            type="number"
                            min={detail.gender === 'MALE' ? 1500 : 1200}
                            max={4000}
                            placeholder={form.decision === 'APPROVED' ? trAdmin("Để trống = giữ công thức chuẩn") : trAdmin("VD: 1750")}
                            value={form.approved_kcal_target}
                            onChange={(e) => setForm((f) => ({ ...f, approved_kcal_target: e.target.value }))}
                            className="w-full"
                          />
                          <span className="text-xs text-muted">
                            {trAdmin("Sàn an toàn: Nam ≥ 1500 kcal, Nữ ≥ 1200 kcal, trần 4000 kcal.")}
                          </span>
                        </label>
                        <label className="block space-y-1 text-sm">
                          <span className="font-semibold text-ink">{trAdmin("Hiệu lực chỉ định (ngày)")}</span>
                          <Field
                            type="number"
                            min={1}
                            max={365}
                            value={form.expires_days}
                            onChange={(e) => setForm((f) => ({ ...f, expires_days: e.target.value }))}
                            className="w-full"
                          />
                        </label>
                      </div>

                      <label className="block space-y-1 text-sm">
                        <span className="font-semibold text-ink">{trAdmin("Hướng dẫn chung (không gửi tới Gemini)")}</span>
                        <textarea
                          rows={2}
                          value={form.guideline_notes}
                          onChange={(e) => setForm((f) => ({ ...f, guideline_notes: e.target.value }))}
                          placeholder={trAdmin("Ví dụ: Ưu tiên tinh bột hấp thu chậm, chia nhỏ bữa...")}
                          className="w-full rounded-sm bg-paper-2 p-2.5 text-sm text-ink shadow-hairline"
                        />
                      </label>

                      <label className="block space-y-1 text-sm">
                        <span className="font-semibold text-ink">{trAdmin("Tham khảo vi chất / đa lượng (chưa tự động kiểm soát)")}</span>
                        <textarea
                          rows={2}
                          value={form.macro_reference_notes}
                          onChange={(e) => setForm((f) => ({ ...f, macro_reference_notes: e.target.value }))}
                          placeholder={trAdmin("Ví dụ: Hạn chế natri < 2000 mg/ngày (chỉ mang tính tham khảo cho người dùng)")}
                          className="w-full rounded-sm bg-paper-2 p-2.5 text-sm text-ink shadow-hairline"
                        />
                      </label>

                      <div className="grid gap-3 sm:grid-cols-2">
                        <label className="block space-y-1 text-sm">
                          <span className="font-semibold text-ink">{trAdmin("Nguồn tham khảo y khoa")}</span>
                          <Field
                            type="text"
                            value={form.source_reference}
                            onChange={(e) => setForm((f) => ({ ...f, source_reference: e.target.value }))}
                            placeholder={trAdmin("VD: Khuyến nghị VDD 2024")}
                            className="w-full"
                          />
                        </label>
                        <label className="mt-6 flex items-center gap-2 text-sm text-ink">
                          <input
                            type="checkbox"
                            checked={form.is_doctor_ordered}
                            onChange={(e) => setForm((f) => ({ ...f, is_doctor_ordered: e.target.checked }))}
                            className="h-4 w-4 accent-[var(--color-accent-strong)]"
                          />
                          <span>{trAdmin("Theo y lệnh trực tiếp của bác sĩ")}</span>
                        </label>
                      </div>
                    </>
                  )}

                  <label className="block space-y-1 text-sm">
                    <span className="font-semibold text-ink">{trAdmin("Nhận xét gửi người dùng")}</span>
                    <textarea
                      rows={2}
                      value={form.reviewer_note}
                      onChange={(e) => setForm((f) => ({ ...f, reviewer_note: e.target.value }))}
                      placeholder={trAdmin("Giải thích ngắn gọn lý do quyết định…")}
                      className="w-full rounded-sm bg-paper-2 p-2.5 text-sm text-ink shadow-hairline"
                    />
                  </label>

                  <div className="flex justify-end gap-2">
                    <Btn type="submit" variant="primary" disabled={submitting}>
                      <ClipboardCheck size={16} />
                      {submitting ? trAdmin("Đang lưu…") : trAdmin("Xác nhận quyết định")}
                    </Btn>
                  </div>
                </form>
              ) : (
                <div className="rounded-md bg-paper-3 p-4 text-sm text-ink-2">
                  <p className="flex items-center gap-1.5 font-semibold text-ink">
                    <ShieldCheck size={16} className="text-accent-strong" /> {trAdmin("Hồ sơ này đã được xử lý (")}{trAdmin(reviewLabel(detail))})
                  </p>
                  {detail.reviewer_note && <p className="mt-1">{trAdmin("Nhận xét:")} {detail.reviewer_note}</p>}
                  {detail.active_directive && (
                    <p className="mt-1">
                      {trAdmin("Chỉ định #")}{detail.active_directive.version}: {detail.active_directive.approved_kcal_target ? `${detail.active_directive.approved_kcal_target} kcal` : trAdmin("Dùng công thức chuẩn")} {trAdmin("· Hết hạn:")} {new Date(detail.active_directive.expires_at).toLocaleDateString(adminLocale)}
                    </p>
                  )}
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
      {profileOpen && detail && <ExpertHealthProfileModal key={detail.id} review={detail} documents={documents} onClose={() => setProfileOpen(false)} onSaved={() => {setProfileOpen(false);loadList();openDetail(detail.id);}} />}
    </div>
  );
}
