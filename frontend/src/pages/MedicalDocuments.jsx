import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api.js';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { stageMedicalFiles, stagedMedicalFiles, uploadStagedMedicalFiles } from '../lib/medicalFiles.js';
import MedicalAttachmentPicker from '../components/MedicalAttachmentPicker.jsx';
import MedicalDocumentList from '../components/MedicalDocumentList.jsx';
import MedicalAssessment from '../components/MedicalAssessment.jsx';
import ReviewedHealthProfile from '../components/ReviewedHealthProfile.jsx';
import MedicalUpdateRequest from '../components/MedicalUpdateRequest.jsx';
import { useReviewedHealthCopy } from '../lib/reviewedHealthCopy.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { Alert, Btn, Card } from '../components/ui.jsx';

export default function MedicalDocuments() {
  const ht = useReviewedHealthCopy();
  const [health,setHealth] = useState(null), [requestOpen,setRequestOpen] = useState(false);
  const t = useMedicalCopy();
  const { tr } = usePageTranslation();
  const [assessments, setAssessments] = useState([]);
  const [files, setFiles] = useState(stagedMedicalFiles), [documents, setDocuments] = useState([]);
  const [open, setOpen] = useState(false), [status, setStatus] = useState(null), [job, setJob] = useState(null);
  const [permission, setPermission] = useState(false);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [feedback, setFeedback] = useState('');
  async function load() {
    const [docs, medical, results, profile] = await Promise.all([api.medicalDocuments(), api.medicalStatus(), api.medicalAssessments(), api.reviewedHealthProfile()]);
    setHealth(profile);
    setAssessments(results);
    setDocuments(docs); setStatus(medical); setPermission(medical.has_medical_review_consent);
    const id = medical.latest_review?.user_submitted?.generation_job_id;
    if (id) { try { setJob(await api.generatePlanStatus(id)); } catch { setJob(null); } }
  }
  useEffect(() => {
    load().catch(() => setError(t('error')));
    const timer = window.setInterval(() => load().catch(() => {}), 10000);
    return () => window.clearInterval(timer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  async function act(action) {
    setBusy(true); setError(''); setFeedback('');
    try { await action(); await load(); }
    catch (e) { setError(e.code === 'MEDICAL_FILES_REJECTED' || typeof e.detail === 'string' ? e.message : t('error')); await load().catch(() => {}); }
    finally { setBusy(false); }
  }
  const expertFlow = !status || status.needs_medical_review || status.under_medical_control;
  return <div className="mx-auto max-w-5xl space-y-5">
    <h1 className="font-display text-3xl font-bold">{t('title')}</h1><p>{t('intro')}</p>
    <p className="rounded-lg border border-rule-2 p-4 text-sm">{tr('Tài liệu được gửi ngay cho Expert sau khi tải lên. Bật/tắt chỉ thay đổi hồ sơ tham khảo, không hủy chỉ định y tế còn hiệu lực.')}</p>
    <p className="rounded-lg bg-accent-soft p-4 text-sm">{t('local')}</p>
    {status?.latest_review?.status === 'NEED_MORE_INFO' && status.latest_review.reviewer_note && <Alert tone="warning">{status.latest_review.reviewer_note}</Alert>}
    {status && !expertFlow && status.latest_review?.status === 'PENDING' && <Alert tone="warning">{tr('Hồ sơ đang chờ Expert đánh giá tài liệu. Lộ trình mới vẫn cần được duyệt trước khi áp dụng.')}</Alert>}
    {status && expertFlow && <Card className="space-y-2 p-5"><h2 className="font-bold">{t('status')}</h2><p>{status.latest_review?.status || '—'}</p><p className="text-sm">{status.access?.message}</p>{['APPROVED', 'ADJUSTED'].includes(status.latest_review?.status) && <p>{t('ready')}</p>}{status.pending_expert_plan && <p className="font-semibold">{t('status')}: EXPERT / 2</p>}{job && <p>AI: {job.status} {job.error_message || ''}</p>}{status.latest_review?.user_submitted?.generation_error && <Alert tone="warning">{t('error')}</Alert>}<Link to="/plan" className="font-semibold text-accent-strong underline">{t('plan')}</Link></Card>}
    {error && <Alert>{error}</Alert>}{feedback && <Alert tone="success">{feedback}</Alert>}
    <section className="space-y-4"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-bold">{ht('title')}</h2><Btn type="button" variant="primary" disabled={health?.pending_request?.status === 'PENDING'} onClick={() => setRequestOpen(true)}>{ht('update')}</Btn></div>
      {health?.pending_request && <Alert tone="warning"><strong>{ht('pending')}</strong><p className="mt-1 text-xs">{ht('preserved')}</p>{health.pending_request.note && <p className="mt-2 text-sm">{health.pending_request.note}</p>}{health.pending_request.reviewer_note && <p className="mt-2 text-sm">{health.pending_request.reviewer_note}</p>}</Alert>}
      {health && !health.consent_active && health.current && <Alert tone="warning">{ht('noConsent')}</Alert>}
      {health ? <ReviewedHealthProfile profile={health.current} current={!!health.consent_active} /> : <p className="text-sm text-muted">{ht('busy')}</p>}
      <p className="rounded-xl bg-accent-soft p-4 text-xs">{ht('personalize')}</p>
      {!!health?.history?.length && <details className="rounded-xl border border-rule-2 p-4"><summary className="cursor-pointer text-sm font-semibold text-accent-strong">{ht('history')} ({health.history.length})</summary><div className="mt-4 space-y-4">{health.history.map(profile => <ReviewedHealthProfile key={profile.review_id} profile={profile} current={profile.review_id===health.current?.review_id && health.consent_active} />)}</div></details>}
    </section>

    <Card className="space-y-4 p-5">
      <label className="flex gap-3 text-sm"><input type="checkbox" checked={permission} onChange={(e) => setPermission(e.target.checked)} disabled={busy} />{t('consent')}</label>
      <Btn type="button" disabled={busy} onClick={() => setOpen(true)}>{t('attach')} ({files.length})</Btn>
      {!!files.length && <Btn type="button" variant="primary" disabled={busy || !permission} onClick={() => act(async () => {
        await api.updateConsent('MEDICAL_REVIEW', true, 'MEDICAL_UPLOAD');
        stageMedicalFiles(files);
        try {
          await uploadStagedMedicalFiles(api);
          setFeedback(t('uploaded'));
        } finally { setFiles(stagedMedicalFiles()); }
      })}>{busy ? t('busy') : t('upload')}</Btn>}
      <MedicalDocumentList documents={documents} editable onReload={load} />
      {health?.current && <p className="text-xs text-muted">{ht('confirmedRules')}</p>}
      {documents.some(d => !d.review_id) && <Btn type="button" disabled={busy || !permission} onClick={() => act(async () => {
        await api.submitMedicalDocuments({document_ids:documents.filter(d => !d.review_id).map(d => d.id),confirmed:true});
        setFeedback(t('saved'));
      })}>{tr('Gửi tệp đã lưu cho Expert')}</Btn>}
    </Card>
    {(!health?.current || assessments.some(result => !result.clinical_profile)) && <section className="space-y-3"><h2 className="font-bold">{tr('Đánh giá và gợi ý từ Expert')}</h2>
      {!assessments.length && <p className="text-sm text-muted">{tr('Expert đang chờ đọc và đối chiếu bản gốc. Gợi ý sẽ hiện sau khi Expert xác nhận.')}</p>}
      {assessments.filter(result => !result.clinical_profile).map(result => <MedicalAssessment key={result.review_id} result={result} />)}
    </section>}
    {open && <MedicalAttachmentPicker files={files} onChange={setFiles} onClose={() => setOpen(false)} />}
    {requestOpen && <MedicalUpdateRequest onClose={() => setRequestOpen(false)} onSent={() => {setRequestOpen(false);setFeedback(ht('sent'));load().catch(e => setError(e.message));}} />}
  </div>;
}
