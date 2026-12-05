import { useState } from 'react';
import { api } from '../lib/api.js';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { Btn } from './ui.jsx';

export default function MedicalDocumentList({ documents, editable = false, onReload = () => {} }) {
  const t = useMedicalCopy();
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function act(action) {
    setBusy(true); setError('');
    try { await action(); await onReload(); } catch { setError(t('error')); }
    finally { setBusy(false); }
  }
  return <div className="space-y-4">
    {!documents.length && <p className="text-sm text-ink-2">{t('pending')}</p>}
    {documents.map((doc, index) => <article key={doc.id} className="space-y-3 rounded-lg border border-rule-2 p-4">
      <p className="font-semibold">{index + 1}. {doc.mime_type === 'application/pdf' ? 'PDF' : 'JPG / PNG'} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</p>
      <p className="text-xs text-ink-2">{t(doc.review_id ? 'sent' : 'draft')}</p>
      <div className="flex flex-wrap gap-2">
        <Btn type="button" disabled={busy} onClick={() => act(() => api.downloadMedicalDocument(doc.id))}>{t('original')}</Btn>
        {editable && !doc.review_id && <><Btn type="button" disabled={busy} onClick={() => act(() => api.extractMedicalDocument(doc.id))}>{busy ? t('busy') : t('read')}</Btn><Btn type="button" disabled={busy} onClick={() => act(() => api.deleteMedicalDocument(doc.id))}>{t('remove')}</Btn></>}
      </div>
      {doc.extraction_status === 'MANUAL_REQUIRED' && <p className="text-sm text-warning-strong">{t('manual')}</p>}
      {!!doc.pages?.length && <div className="space-y-2"><p className="text-sm font-bold">{t('extracted')}</p>{doc.pages.map((page) => <div key={page.page} className="rounded bg-paper-3 p-3 text-sm"><strong>{t('page')} {page.page}</strong><pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words font-sans">{page.text}</pre></div>)}</div>}
    </article>)}
    {error && <p role="alert" className="text-danger">{error}</p>}
  </div>;
}
