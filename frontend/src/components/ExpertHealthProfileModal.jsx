import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { api } from '../lib/api.js';
import { useReviewedHealthCopy } from '../lib/reviewedHealthCopy.js';
import { Alert, Btn, Field, Modal, Select } from './ui.jsx';
import MedicalDocumentList from './MedicalDocumentList.jsx';
import ReviewedHealthProfile from './ReviewedHealthProfile.jsx';

const terms = value => [...new Set(value.split(/[,;\n]/).map(s => s.trim()).filter(Boolean))];
const empty = {source_label:'',record_date:'',conditions:[],allergy_status:'UNKNOWN',allergens:[],medication_notes:'',clinical_metrics:'',nutrition_notes:'',exercise_notes:'',followup_notes:'',review_after:''};

export default function ExpertHealthProfileModal({ review, documents, onClose, onSaved }) {
  const t = useReviewedHealthCopy();
  const [context,setContext] = useState(null), [form,setForm] = useState(empty), [step,setStep] = useState(0);
  const [conditionText,setConditionText] = useState(''), [allergenText,setAllergenText] = useState('');
  const [verified,setVerified] = useState(false), [guidanceVerified,setGuidanceVerified] = useState(false);
  const [busy,setBusy] = useState(false), [error,setError] = useState('');
  const [decision,setDecision] = useState('APPROVED'), [kcal,setKcal] = useState(''), [days,setDays] = useState(90), [suitability,setSuitability] = useState('ADJUST');
  const medical = !!(review.needs_medical_review || review.active_directive || review.trigger_type !== 'DOCUMENT_UPLOAD');
  const activeDocs = documents.filter(d => d.is_active !== false);
  useEffect(() => {
    let live = true;
    api.expertAssessmentContext(review.id).then(value => {
      if (!live) return;
      const previous = value.confirmed_profile || {};
      setContext(value); setForm({...empty,...previous});
      setConditionText((previous.conditions || []).join('\n')); setAllergenText((previous.allergens || []).join('\n'));
      setKcal(review.active_directive?.approved_kcal_target || '');
    }).catch(e => live && setError(e.message));
    return () => {live=false;};
  },[review.id,review.active_directive?.approved_kcal_target]);
  // Chỉ gửi các trường chuyên viên được phép nhập, bỏ metadata của bản trước.
  const clinical = Object.fromEntries(Object.keys(empty).map(key => [key, key === 'conditions' ? terms(conditionText) : key === 'allergens' ? (form.allergy_status === 'CONFIRMED' ? terms(allergenText) : []) : ['record_date','review_after'].includes(key) ? form[key] || null : form[key]]));
  function change(key,value) {setForm(f => ({...f,[key]:value})); setVerified(false);setGuidanceVerified(false);}
  const input = (key,type='text') => <label className="block space-y-2 text-xs text-muted"><span>{t(key === 'source_label' ? 'source' : key === 'record_date' ? 'recordDate' : key === 'review_after' ? 'reviewAfter' : key)}</span><Field type={type} value={form[key] || ''} maxLength={key === 'source_label' ? 500 : undefined} onChange={e => change(key,e.target.value)} className="w-full" /></label>;
  const text = (key,label) => <label className="block space-y-2 text-xs text-muted"><span>{t(label)}</span><textarea aria-label={t(label)} rows={3} maxLength={2000} value={form[key] || ''} onChange={e => change(key,e.target.value)} className="w-full rounded-lg border border-rule-2 bg-paper p-3 text-sm text-ink" /></label>;
  async function publish() {
    if (!verified || !guidanceVerified || !clinical.source_label.trim() || !clinical.nutrition_notes.trim() || !clinical.exercise_notes.trim() || !activeDocs.length || (clinical.allergy_status === 'CONFIRMED' && !clinical.allergens.length)) {setError(t('validation'));return;}
    setBusy(true);setError('');
    try {
      const common = {clinical_profile:clinical,documents_verified:true,records_version:context.records_version};
      if (medical) await api.expertDecideMedicalReview(review.id,{...common,decision,document_ids:documents.map(d => d.id),approved_kcal_target:kcal === '' ? null : Number(kcal),expires_days:Number(days),guideline_notes:clinical.nutrition_notes,source_reference:clinical.source_label,macro_reference_notes:review.active_directive?.macro_reference_notes || null,is_doctor_ordered:!!review.active_directive?.is_doctor_ordered});
      else await api.publishMedicalAssessment(review.id,{...common,document_ids:activeDocs.map(d => d.id),plan_version:context.current_plan?.version || null,suitability:context.current_plan ? suitability : 'NO_PLAN',nutrition_notes:clinical.nutrition_notes,exercise_notes:clinical.exercise_notes,conflicts:[]});
      onSaved();
    } catch(e) {setError(e.message);} finally {setBusy(false);}
  }
  return createPortal(<Modal open motion onClose={() => !busy && onClose()} closeLabel={t('close')} title={t('popup')} panelClassName="!max-w-6xl" footer={<>
    <Btn type="button" disabled={busy} onClick={() => step ? setStep(step-1) : onClose()}>{t(step ? 'back' : 'close')}</Btn>
    {step < 2 ? <Btn type="button" variant="primary" disabled={!context} onClick={() => setStep(step+1)}>{t('next')}</Btn> : <Btn type="button" variant="primary" disabled={busy || !context || !verified || !guidanceVerified} onClick={publish}>{t(busy ? 'busy' : 'publish')}</Btn>}
  </>}>
    {error && <Alert>{error}</Alert>}
    {!context ? <p>{t('busy')}</p> : <div className="grid items-start gap-6 lg:grid-cols-[19rem_minmax(0,1fr)]">
      <section className="space-y-3 rounded-xl border border-rule-2 bg-paper p-4 lg:max-h-[64vh] lg:overflow-y-auto"><h4 className="font-semibold text-ink">{t('original')}</h4><p className="text-xs text-muted">{t('originalHelp')}</p><MedicalDocumentList documents={documents} expert initialPreview /></section>
      <section className="space-y-4"><nav className="flex gap-4 overflow-x-auto border-b border-rule-2 pb-3">{['summary','guidance','confirm'].map((key,index) => <button type="button" key={key} disabled={busy} onClick={() => setStep(index)} className={`whitespace-nowrap text-xs ${step===index?'font-bold text-accent-strong':'text-muted'}`}>{index+1}. {t(key)}</button>)}</nav>
        <fieldset disabled={busy} className="space-y-4">
          {step===0 && <><div className="grid gap-4 sm:grid-cols-2">{input('source_label')}{input('record_date','date')}</div>
            <label className="block space-y-2 text-xs text-muted"><span>{t('conditions')}</span><textarea aria-label={t('conditions')} rows={2} maxLength={6000} value={conditionText} onChange={e => {setConditionText(e.target.value);setVerified(false);}} className="w-full rounded-lg border border-rule-2 bg-paper p-3 text-sm text-ink" /><small>{t('terms')}</small></label>
            <label className="block space-y-2 text-xs text-muted"><span>{t('allergyStatus')}</span><Select aria-label={t('allergyStatus')} value={form.allergy_status} onChange={e => change('allergy_status',e.target.value)} className="w-full">{['UNKNOWN','NONE','CONFIRMED'].map(key => <option key={key} value={key}>{t(key)}</option>)}</Select></label>
            {form.allergy_status==='CONFIRMED' && <label className="block space-y-2 text-xs text-muted"><span>{t('allergens')}</span><Field aria-label={t('allergens')} value={allergenText} maxLength={6000} onChange={e => {setAllergenText(e.target.value);setVerified(false);}} className="w-full" /><small>{t('terms')}</small></label>}
            {text('medication_notes','medications')}<p className="text-xs text-muted">{t('medicationHelp')}</p>{text('clinical_metrics','metrics')}
          </>}
          {step===1 && <><p className="rounded-lg bg-accent-soft p-3 text-xs">{t('personalize')}</p>{text('nutrition_notes','nutrition')}{text('exercise_notes','exercise')}{input('review_after','date')}{text('followup_notes','followup')}
            {medical ? <div className="grid gap-4 sm:grid-cols-2"><label className="space-y-2 text-xs"><span>{t('decision')}</span><Select className="w-full" value={decision} onChange={e => setDecision(e.target.value)}>{['APPROVED','ADJUSTED'].map(key => <option key={key} value={key}>{t(key)}</option>)}</Select></label><label className="space-y-2 text-xs"><span>{t('kcal')}</span><Field className="w-full" type="number" min={review.gender==='MALE'?1500:1200} max={4000} value={kcal} onChange={e => setKcal(e.target.value)} /></label><label className="space-y-2 text-xs"><span>{t('days')}</span><Field className="w-full" type="number" min={1} max={365} value={days} onChange={e => setDays(e.target.value)} /></label></div> : context.current_plan && <label className="block space-y-2 text-xs"><span>{t('suitability')}</span><Select value={suitability} onChange={e => setSuitability(e.target.value)} className="w-full">{['ADJUST','FIT'].map(key => <option key={key} value={key}>{t(key)}</option>)}</Select></label>}
          </>}
          {step===2 && <><ReviewedHealthProfile profile={{...clinical,version:(context.confirmed_profile?.version || 0)+1}} /><label className="flex items-start gap-3 text-xs"><input type="checkbox" checked={verified} onChange={e => setVerified(e.target.checked)} />{t('verify')}</label><label className="flex items-start gap-3 text-xs"><input type="checkbox" checked={guidanceVerified} onChange={e => setGuidanceVerified(e.target.checked)} />{t('verifyGuidance')}</label><p className="text-xs text-muted">{t('personalize')}</p></>}
        </fieldset>
      </section>
    </div>}
  </Modal>, document.body);
}
