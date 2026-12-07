import { useEffect, useRef, useState } from 'react';
import { BookOpenCheck, ExternalLink } from 'lucide-react';
import { api } from '../lib/api.js';
import { Btn, Modal } from './ui.jsx';

// Tô sáng đoạn highlight trong nội dung nguồn tài liệu nội bộ.
function Highlighted({ text, highlight, markRef }) {
  const index = highlight ? text.indexOf(highlight) : -1;
  if (index < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, index)}
      <mark ref={markRef} className="rounded-sm bg-warning-soft px-1 py-0.5 font-medium text-ink">
        {highlight}
      </mark>
      {text.slice(index + highlight.length)}
    </>
  );
}

// Nút "Xem nguồn": mở pop-up đọc tài liệu trong kho nội bộ, tô sáng + tự cuộn tới trích dẫn.
export default function SourceButton({ sourceId, label = 'Xem nguồn', className = '' }) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState(null);
  const [error, setError] = useState('');
  const markRef = useRef(null);

  useEffect(() => {
    if (!open || !source) return undefined;
    let raf2;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(() => {
        markRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });
    return () => {
      cancelAnimationFrame(raf1);
      if (raf2) cancelAnimationFrame(raf2);
    };
  }, [open, source]);

  async function show() {
    setOpen(true);
    setError('');
    if (source?.id === sourceId || source?.rule_code === sourceId || source?.doc_id === sourceId) return;
    try {
      setSource(await api.source(sourceId));
    } catch (e) {
      setError(e.message || 'Không tải được nguồn');
    }
  }

  function download() {
    const yearSuffix = source.year ? ` (${source.year})` : '';
    const body = `${source.title}\n${source.publisher}${yearSuffix}\n${source.reference || ''}\n\n${source.content}\n`;
    const url = URL.createObjectURL(new Blob([body], { type: 'text/plain;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${source.doc_id || source.id}.txt`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function downloadOriginal() {
    try {
      const blob = await api.sourceOriginal(sourceId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = source.original_filename;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e.message);
    }
  }

  if (!sourceId) return null;
  return (
    <>
      <button type="button" onClick={show}
        className={`inline-flex items-center gap-1 text-xs font-semibold text-accent-strong underline underline-offset-2 hover:text-accent ${className}`}>
        <BookOpenCheck size={13} aria-hidden="true" />{label}
      </button>
      <Modal open={open} onClose={() => setOpen(false)} icon={<BookOpenCheck size={20} />} title={source?.title || 'Nguồn tài liệu'}
        footer={<>
          {source && <Btn variant="ghost" size="md" onClick={download}>Tải tóm tắt</Btn>}
          {source?.original_filename && <Btn variant="ghost" onClick={downloadOriginal}>Tải bản gốc</Btn>}
          <Btn variant="primary" size="md" onClick={() => setOpen(false)}>Đóng</Btn>
        </>}>
        {error && <p className="text-sm text-danger">{error}</p>}
        {!error && !source && <p className="text-sm text-muted">Đang tải…</p>}
        {source && (
          <div className="space-y-3 text-sm text-ink-2">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <span className="font-medium text-ink">
                {source.publisher}{source.year ? ` (${source.year})` : ''}
              </span>
              {source.doc_id && (
                <span className="rounded-sm bg-paper-3 px-1.5 py-0.5 font-mono text-[11px] text-ink-2">{source.doc_id}</span>
              )}
              {source.rule_code && (
                <span className="rounded-sm bg-accent-soft px-1.5 py-0.5 font-mono text-[11px] text-accent-strong">{source.rule_code}</span>
              )}
            </div>
            <div className="max-h-64 overflow-y-auto whitespace-pre-line rounded-md bg-paper-2 p-3 leading-relaxed">
              <Highlighted text={source.content} highlight={source.highlight} markRef={markRef} />
            </div>
            <div className="space-y-1 text-xs text-muted">
              <p>Tài liệu trích lọc trong kho nội bộ HealthyRoute (chỉ phục vụ tham khảo).</p>
              {source.reference && (
                <p>
                  Tài liệu gốc:{' '}
                  <a href={source.reference} target="_blank" rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 font-medium text-accent-strong underline">
                    {source.publisher}<ExternalLink size={11} aria-hidden="true" />
                  </a>
                </p>
              )}
              {source.original_url && (
                <a className="block underline" href={source.original_url} target="_blank" rel="noopener noreferrer">
                  Nguồn tệp lưu trữ gốc
                </a>
              )}
              {source.checked_at && <span className="block">Đối chiếu: {source.checked_at}</span>}
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}
