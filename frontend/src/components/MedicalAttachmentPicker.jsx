import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Btn } from './ui.jsx';
import { medicalFileError } from '../lib/medicalFiles.js';
import { useMedicalCopy } from '../lib/medicalCopy.js';

export default function MedicalAttachmentPicker({ files, onChange, onClose }) {
  const t = useMedicalCopy(), label = useId();
  const dialog = useRef(null), choose = useRef(null), camera = useRef(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const previous = document.activeElement;
    dialog.current?.querySelector('button')?.focus();
    const key = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); onClose(); }
      if (e.key !== 'Tab') return;
      const nodes = [...dialog.current.querySelectorAll('button:not(:disabled),input:not([hidden])')];
      const first = nodes[0], last = nodes[nodes.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    };
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); previous?.focus?.(); };
  }, [onClose]);
  function add(incoming) {
    const next = [...files, ...incoming];
    const issue = medicalFileError(next);
    setError(issue);
    if (!issue) onChange(next);
  }
  return createPortal(
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-ink/60 p-4" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section ref={dialog} role="dialog" aria-modal="true" aria-labelledby={label} className="max-h-[90dvh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-xl bg-paper-2 p-6 shadow-card">
        <div className="flex items-center justify-between gap-4"><h2 id={label} className="text-xl font-bold">{t('attach')}</h2><Btn type="button" onClick={onClose}>{t('close')}</Btn></div>
        <p className="text-sm text-ink-2">{t('intro')}</p>
        <p className="text-sm text-warning-strong">{t('staged')}</p>
        <div onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); add([...e.dataTransfer.files]); }} className="space-y-3 rounded-lg border-2 border-dashed border-rule-2 bg-accent-soft p-5">
          <p className="font-semibold">{t('drop')}</p><p className="text-sm">{t('limits')}</p>
          <input hidden ref={choose} type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" multiple onChange={(e) => { add([...e.target.files]); e.target.value = ''; }} />
          <input hidden ref={camera} type="file" accept="image/jpeg,image/png,image/webp" capture="environment" onChange={(e) => { add([...e.target.files]); e.target.value = ''; }} />
          <div className="flex flex-wrap gap-3"><Btn type="button" variant="primary" onClick={() => camera.current.click()}>{t('camera')}</Btn><Btn type="button" onClick={() => choose.current.click()}>{t('pick')}</Btn></div>
        </div>
        {files.map((file, i) => <div key={`${file.name}-${i}`} className="flex items-center justify-between gap-3 rounded-lg bg-paper-3 p-3"><span className="min-w-0 break-all text-sm">{file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB</span><Btn type="button" onClick={() => onChange(files.filter((_, index) => index !== i))}>{t('remove')}</Btn></div>)}
        {error && <p role="alert" className="text-sm text-danger">{t(error)}</p>}
        <p className="text-xs text-ink-2">{t('local')}</p>
        <div className="flex justify-end"><Btn type="button" variant="primary" onClick={onClose}>{t('save')}</Btn></div>
      </section>
    </div>, document.body,
  );
}
