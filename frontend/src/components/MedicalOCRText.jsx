import { useState } from 'react';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { Btn } from './ui.jsx';

export default function MedicalOCRText({ doc, editable, busy, onApply }) {
  const t = useMedicalCopy();
  const [selected,setSelected] = useState([]), [confirmed,setConfirmed] = useState(false);
  const available = (doc.pages || []).flatMap(p => p.corrections || []).filter(e => !e.applied);
  const ids = selected.filter(id => available.some(e => e.id === id));
  if (!doc.pages?.length) return null;
  return <div className="space-y-3">
    <p className="text-sm font-bold">{t('extracted')}</p>
    <p className="text-xs text-muted">{t('ocrReview')}</p>
    {doc.pages.map(page => <section key={page.page} className="space-y-2 rounded-md bg-paper-3 p-3 text-sm">
      <strong>{t('page')} {page.page}</strong>{page.language && <span className="ml-2 text-xs text-muted">{t('ocrLanguage')}: {page.language}</span>}
      <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-words font-sans">{page.text}</pre>
      {page.raw_text && <details className="rounded border border-rule-2 p-2"><summary className="cursor-pointer font-semibold text-accent-strong">{t('ocrOriginal')}</summary><pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words font-sans">{page.raw_text}</pre></details>}
      {page.correction_status === 'UNAVAILABLE' && <p className="text-xs text-warning-strong">{t('ocrCorrectionUnavailable')}</p>}
      {(page.corrections || []).map(edit => <label key={edit.id} className="flex gap-2 rounded border border-rule-2 bg-paper-2 p-2">
        {editable && !edit.applied && <input type="checkbox" disabled={busy} checked={ids.includes(edit.id)} onChange={e => {setSelected(old => e.target.checked ? [...old,edit.id] : old.filter(id => id !== edit.id)); setConfirmed(false);}} />}
        <span><span className="text-muted">{edit.before}</span> → <strong>{edit.after}</strong><span className="ml-2 text-xs">{edit.applied ? t('ocrApplied') : t('ocrSuggestion')}</span></span>
      </label>)}
    </section>)}
    {editable && available.length > 0 && <div className="space-y-2">
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={confirmed} disabled={busy || !ids.length} onChange={e => setConfirmed(e.target.checked)} />{t('ocrConfirm')}</label>
      <Btn disabled={busy || !confirmed || !ids.length} onClick={async () => {await onApply(ids); setSelected([]); setConfirmed(false);}}>{t('ocrApply')} ({ids.length})</Btn>
    </div>}
  </div>;
}
