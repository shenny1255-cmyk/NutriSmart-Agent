import { useState } from 'react';
import { Sparkles, LoaderCircle } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePreferences } from '../lib/preferences.jsx';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { Alert, Btn } from './ui.jsx';
import ExpertRecordAssessment from './ExpertRecordAssessment.jsx';
import MedicalAssessment from './MedicalAssessment.jsx';

export default function ExpertMedicalAssistance({ reviewId, documents, onPublished, hideAssessmentForm = false }) {
  const t=useMedicalCopy();
  const { lang }=usePreferences();
  const [selected,setSelected]=useState(() => documents.filter(d => d.is_active !== false).slice(0,3).map(d => d.id));
  const [result,setResult]=useState(null), [busy,setBusy]=useState(false), [error,setError]=useState('');
  async function analyze() {
    setBusy(true); setError(''); setResult(null);
    try { setResult(await api.expertMedicalAssistance(reviewId,{document_ids:selected,language:lang})); }
    catch(e) { setError(e.message || t('error')); }
    finally { setBusy(false); }
  }
  return <section className="space-y-3 rounded-lg border border-rule-2 bg-paper-3 p-4" aria-label={t('assistTitle')} aria-busy={busy}>
    <h3 className="flex items-center gap-2 font-bold text-ink"><Sparkles size={17} />{t('assistTitle')}</h3>
    <p className="text-sm text-ink-2">{t('assistIntro')}</p>
    <fieldset disabled={busy} className="flex flex-wrap gap-3">
      <legend className="mb-2 text-xs text-muted">{t('assistChoose')}</legend>
      {documents.filter(d => d.is_active !== false).map(doc => <label key={doc.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={selected.includes(doc.id)} disabled={!selected.includes(doc.id) && selected.length >= 3} onChange={e => {setResult(null); setSelected(ids => e.target.checked ? [...ids,doc.id] : ids.filter(id => id !== doc.id));}} />{t('file')} {documents.findIndex(d => d.id === doc.id)+1}</label>)}
    </fieldset>
    <Btn disabled={busy || !selected.length} onClick={analyze}>{busy ? <LoaderCircle size={15} className="animate-spin" /> : <Sparkles size={15} />}{busy ? t('assistBusy') : t('assistRun')}</Btn>
    {error && <Alert>{error}</Alert>}
    {result && <div className="space-y-3" aria-live="polite">
      {(result.warnings || []).map((warning,index) => <Alert key={index} tone="warning">{warning}</Alert>)}
      {(result.considerations || []).map((item,index) => <article key={index} className="space-y-2 rounded-md border border-rule-2 bg-paper-2 p-3 text-sm">
        <p className="font-semibold text-ink">{item.note}</p>
        <p className="text-xs text-muted">{t('file')} {documents.findIndex(d => d.id===item.document_id)+1} · {t('page')} {item.page} · {t('assistQuote')}</p>
        <blockquote className="border-l-2 border-accent pl-3 text-ink-2">{item.quote}</blockquote>
      </article>)}
      {!!result.questions?.length && <div className="text-sm text-ink-2"><h4 className="font-semibold text-ink">{t('assistQuestions')}</h4><ul className="list-disc space-y-1 pl-5">{result.questions.map((q,index) => <li key={index}>{q}</li>)}</ul></div>}
      {!result.considerations?.length && <p className="text-sm text-muted">{t('assistNoPoints')}</p>}
      <p className="text-xs text-warning-strong">{t('assistVerify')}</p>
      {result.assessment && <MedicalAssessment result={result.assessment} />}
    </div>}
    {!hideAssessmentForm && <ExpertRecordAssessment reviewId={reviewId} documentIds={documents.filter(d => d.is_active !== false).map(d => d.id)} draft={result?.assessment} onPublished={onPublished} />}
  </section>;
}
