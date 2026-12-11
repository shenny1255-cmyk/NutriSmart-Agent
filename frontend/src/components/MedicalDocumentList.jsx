import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { Btn } from './ui.jsx';
import MedicalOCRText from './MedicalOCRText.jsx';

const TYPE_LABELS = { 'application/pdf': 'PDF', 'image/jpeg': 'JPG', 'image/png': 'PNG', 'image/webp': 'WEBP' };

function Preview({ doc }) {
  const t = useMedicalCopy();
  const [url, setUrl] = useState(''), [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true, created = '';
    api.medicalDocumentContent(doc.id)
      .then((blob) => { if (alive) { created = URL.createObjectURL(blob); setUrl(created); } })
      .catch(() => alive && setFailed(true));
    return () => { alive = false; if (created) URL.revokeObjectURL(created); };
  }, [doc.id]);
  if (failed) return <p role="alert" className="text-sm text-danger">{t('error')}</p>;
  if (!url) return <p className="text-sm text-ink-2">{t('busy')}</p>;
  return doc.mime_type === 'application/pdf'
    ? <iframe title={`PDF ${doc.id}`} src={url} className="h-[28rem] w-full rounded border border-rule-2" />
    : <img src={url} alt="" className="max-h-[28rem] w-full rounded border border-rule-2 object-contain" />;
}

export default function MedicalDocumentList({ documents, editable = false, expert = false, onReload = () => {}, readingIds = [] }) {
  const [viewing, setViewing] = useState([]);
  const t = useMedicalCopy();
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [languages,setLanguages] = useState({});
  async function act(action) {
    setBusy(true); setError('');
    try { await action(); await onReload(); } catch (e) { setError(e.message || t('error')); }
    finally { setBusy(false); }
  }
  return <div className="space-y-4">
    {!documents.length && <p className="text-sm text-ink-2">{t('pending')}</p>}
    {documents.map((doc, index) => <article key={doc.id} className="space-y-3 rounded-lg border border-rule-2 p-4">
      <p className="font-semibold">{index + 1}. {TYPE_LABELS[doc.mime_type] || doc.mime_type} · {(doc.size_bytes / 1024 / 1024).toFixed(1)} MB</p>
      <p className="text-xs text-ink-2">{t(doc.review_id ? 'sent' : expert ? 'uploadedNotSent' : 'draft')} · {t('uploadedAt')}: {new Date(doc.created_at).toLocaleString('vi-VN')}</p>
      <div className="flex flex-wrap gap-2">
        <Btn type="button" onClick={() => setViewing((ids) => ids.includes(doc.id) ? ids.filter((id) => id !== doc.id) : [...ids, doc.id])}>{t(viewing.includes(doc.id) ? 'hide' : 'view')}</Btn>
        <Btn type="button" disabled={busy} onClick={() => act(() => api.downloadMedicalDocument(doc.id))}>{t('original')}</Btn>
        {editable && !doc.review_id && <>
          <label className="flex items-center gap-2 text-sm">{t('ocrLanguage')}<select aria-label={`${t('ocrLanguage')} ${index + 1}`} value={languages[doc.id] || 'auto'} disabled={busy || readingIds.includes(doc.id)} onChange={e => setLanguages(old => ({...old,[doc.id]:e.target.value}))} className="rounded border border-rule-2 bg-paper p-2">
            {[['auto',t('ocrAuto')],['vi','Tiếng Việt'],['en','English'],['zh','中文'],['ja','日本語'],['ko','한국어'],['fr','Français'],['de','Deutsch'],['es','Español']].map(([value,label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
          <Btn type="button" disabled={busy || readingIds.includes(doc.id)} onClick={() => act(() => api.extractMedicalDocument(doc.id,languages[doc.id] || 'auto'))}>{busy || readingIds.includes(doc.id) ? t('busy') : t('read')}</Btn><Btn type="button" disabled={busy || readingIds.includes(doc.id)} onClick={() => act(() => api.deleteMedicalDocument(doc.id))}>{t('remove')}</Btn></>}
      </div>
      {viewing.includes(doc.id) && <Preview doc={doc} />}
      {doc.extraction_status === 'MANUAL_REQUIRED' && <p className="text-sm text-warning-strong">{t('manual')}</p>}
      {doc.extraction_error && <p role="alert" className="text-xs text-warning-strong">{t('ocrUnavailable')}</p>}
      <MedicalOCRText key={`${doc.id}:${doc.extraction_version}`} doc={doc} editable={editable && !doc.review_id} busy={busy || readingIds.includes(doc.id)} onApply={ids => act(() => api.correctMedicalDocument(doc.id,{correction_ids:ids,extraction_version:doc.extraction_version,confirmed:true}))} />
    </article>)}
    {error && <p role="alert" className="text-danger">{error}</p>}
  </div>;
}
