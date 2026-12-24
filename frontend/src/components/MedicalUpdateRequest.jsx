import { useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { api } from '../lib/api.js';
import { medicalFileError } from '../lib/medicalFiles.js';
import { useMedicalCopy } from '../lib/medicalCopy.js';
import { useReviewedHealthCopy } from '../lib/reviewedHealthCopy.js';
import { Alert, Btn, Modal, Select } from './ui.jsx';

export default function MedicalUpdateRequest({ onClose, onSent }) {
  const t = useReviewedHealthCopy(), mt = useMedicalCopy();
  const [type,setType] = useState('ADD'), [note,setNote] = useState(''), [files,setFiles] = useState([]);
  const [confirmed,setConfirmed] = useState(false), [busy,setBusy] = useState(false), [error,setError] = useState('');
  const choose = useRef(null), camera = useRef(null);
  function add(incoming) {const next=[...files,...incoming];const issue=medicalFileError(next);if(issue)setError(mt(issue));else {setFiles(next);setError('');}}
  async function send() {
    if (!confirmed || !note.trim() || (type==='ADD' && !files.length)) {setError(t('requestValidation'));return;}
    setBusy(true);setError('');
    try {
      await api.updateConsent('MEDICAL_REVIEW',true,'MEDICAL_SUBMIT');
      await api.requestMedicalUpdate({request_type:type,note:note.trim(),confirmed:true,files});
      onSent();
    } catch(e) {setError(e.message);} finally {setBusy(false);}
  }
  return createPortal(<Modal open motion title={t('update')} closeLabel={t('close')} onClose={() => !busy && onClose()} panelClassName="!max-w-2xl" footer={<><Btn type="button" disabled={busy} onClick={onClose}>{t('close')}</Btn><Btn type="button" variant="primary" disabled={busy} onClick={send}>{t(busy?'busy':'send')}</Btn></>}>
    <div className="space-y-5"><p className="rounded-xl bg-accent-soft p-4 text-xs">{t('preserved')}</p>{error && <Alert>{error}</Alert>}
      <fieldset disabled={busy} className="space-y-4"><label className="block space-y-2 text-xs"><span>{t('reason')}</span><Select aria-label={t('reason')} value={type} onChange={e => setType(e.target.value)} className="w-full">{['ADD','CORRECT','GUIDANCE'].map(key => <option key={key} value={key}>{t(key)}</option>)}</Select></label>
        <label className="block space-y-2 text-xs"><span>{t('note')}</span><textarea aria-label={t('note')} rows={3} maxLength={1000} value={note} onChange={e => setNote(e.target.value)} className="w-full rounded-lg border border-rule-2 bg-paper p-3 text-sm text-ink" /></label>
        <div className="space-y-3 rounded-xl border border-dashed border-rule-2 p-5"><p className="text-xs text-muted">{t('uploadHelp')}</p>
          <input hidden ref={choose} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" multiple onChange={e => {add([...e.target.files]);e.target.value='';}} />
          <input hidden ref={camera} type="file" accept="image/*" capture="environment" onChange={e => {add([...e.target.files]);e.target.value='';}} />
          <div className="flex flex-wrap gap-3"><Btn type="button" onClick={() => choose.current.click()}>{t('upload')}</Btn><Btn type="button" onClick={() => camera.current.click()}>{mt('camera')}</Btn></div>
          {files.map((file,index) => <div key={`${file.name}-${index}`} className="flex items-center justify-between gap-3 text-xs"><span className="min-w-0 break-all">{file.name}</span><Btn type="button" onClick={() => setFiles(old => old.filter((_,i) => i!==index))}>{mt('remove')}</Btn></div>)}
        </div>
        <label className="flex items-start gap-3 text-xs"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />{t('consent')}</label>
      </fieldset>
    </div>
  </Modal>,document.body);
}
