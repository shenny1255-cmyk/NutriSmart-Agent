import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { Alert, Btn, Select } from './ui.jsx';
import { SUITABILITY } from '../lib/medicalAssessment.js';

export default function ExpertRecordAssessment({ reviewId, documentIds, draft, onPublished }) {
  const { tr } = usePageTranslation();
  const [context,setContext]=useState(null), [error,setError]=useState(''), [busy,setBusy]=useState(false);
  const [verified,setVerified]=useState(false);
  const [form,setForm]=useState({nutrition_notes:'',exercise_notes:'',suitability:'NO_PLAN',conflicts:[]});
  useEffect(() => {
    let alive=true;
    api.expertAssessmentContext(reviewId).then(value => {
      if (!alive) return;
      setContext(value); setForm({...value.assessment, nutrition_notes:value.assessment?.nutrition_notes || '', exercise_notes:value.assessment?.exercise_notes || '', suitability:value.current_plan ? 'ADJUST' : 'NO_PLAN', conflicts:[]});
    }).catch(e => alive && setError(e.message));
    return () => {alive=false;};
  },[reviewId]);
  async function publish() {
    setBusy(true);setError('');
    try {
      await api.publishMedicalAssessment(reviewId,{...form,document_ids:documentIds,documents_verified:verified,plan_version:context.current_plan?.version || null,records_version:context.records_version});
      onPublished?.();
    } catch(e) {setError(e.message);} finally {setBusy(false);}
  }
  return <section className="space-y-3 border-t border-rule-2 pt-4 text-sm">
    <h3 className="font-bold">{tr('Đánh giá gửi người dùng')}</h3>
    <p className="text-ink-2">{tr('Expert đối chiếu, sửa nội dung rồi xác nhận để người dùng xem. Không tự thay lộ trình hoặc chỉ định.')}</p>
    {error && <Alert>{error}</Alert>}
    {!context ? <p>{tr('Đang tải…')}</p> : <>
      {draft && <Btn type="button" disabled={busy} onClick={() => {
        if (draft.plan_version !== (context.current_plan?.version || undefined)) {setError(tr('Lộ trình đã thay đổi. Cần Expert đánh giá lại độ phù hợp.'));return;}
        setForm({...draft,conflicts:(draft.conflicts || []).map(({item_id,reason}) => ({item_id,reason}))}); setVerified(false);
      }}>{tr('Dùng bản nháp AI để chỉnh sửa')}</Btn>}
      <label className="block space-y-1"><span>{tr('Độ phù hợp của lộ trình hiện tại')}</span><Select value={form.suitability} onChange={e => setForm(f => ({...f,suitability:e.target.value,conflicts:[]}))} disabled={busy}>
        {Object.entries(SUITABILITY).filter(([key]) => context.current_plan ? key!=='NO_PLAN' : key==='NO_PLAN').map(([key,label]) => <option key={key} value={key}>{tr(label)}</option>)}
      </Select></label>
      {[['nutrition_notes','Ăn uống và nhóm cần hạn chế'],['exercise_notes','Vận động cần lưu ý']].map(([key,label]) => <label key={key} className="block space-y-1"><span className="font-semibold">{tr(label)}</span><textarea rows={3} maxLength={2000} disabled={busy} value={form[key]} onChange={e => setForm(f => ({...f,[key]:e.target.value}))} className="w-full rounded border border-rule-2 bg-paper-2 p-3 text-ink" /></label>)}
      {['ADJUST','CONFLICT'].includes(form.suitability) && <fieldset disabled={busy} className="max-h-72 space-y-2 overflow-auto rounded border border-rule-2 p-3"><legend>{tr('Chọn món ăn hoặc bài tập cần điều chỉnh')}</legend>
        {(context.current_plan?.items || []).map(item => {
          const chosen=form.conflicts.find(c => c.item_id===item.item_id);
          return <div key={item.item_id}><label className="flex gap-2"><input type="checkbox" checked={!!chosen} onChange={e => setForm(f => ({...f,conflicts:e.target.checked ? [...f.conflicts,{item_id:item.item_id,reason:''}] : f.conflicts.filter(c => c.item_id!==item.item_id)}))} />{item.name} · {item.date || `${tr('Ngày')} ${item.day}`}</label>
            {chosen && <input aria-label={`${tr('Lý do')}: ${item.name}`} maxLength={1000} value={chosen.reason} onChange={e => setForm(f => ({...f,conflicts:f.conflicts.map(c => c.item_id===item.item_id ? {...c,reason:e.target.value} : c)}))} placeholder={tr('Lý do')} className="mt-2 w-full rounded border border-rule-2 bg-paper p-2" />}</div>;
        })}
      </fieldset>}
      <label className="flex gap-2"><input type="checkbox" checked={verified} disabled={busy} onChange={e => setVerified(e.target.checked)} />{tr('Tôi đã đối chiếu bản gốc và xác nhận nội dung đánh giá.')}</label>
      <Btn type="button" variant="primary" disabled={busy || !verified || !documentIds.length || !form.nutrition_notes.trim() || !form.exercise_notes.trim()} onClick={publish}>{tr(busy ? 'Đang lưu…' : 'Xác nhận và gửi đánh giá')}</Btn>
    </>}
  </section>;
}
