import { useState } from 'react';
import { BookOpenCheck } from 'lucide-react';
import { api } from '../lib/api.js';
import { Btn, Modal } from './ui.jsx';

// Tô sáng đoạn highlight trong nội dung nguồn tài liệu nội bộ.
function Highlighted({ text, highlight }) {
  const index = highlight ? text.indexOf(highlight) : -1;
  if (index < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, index)}
      <mark className="rounded-sm bg-warning-soft px-0.5 text-ink">{highlight}</mark>
      {text.slice(index + highlight.length)}
    </>
  );
}

// Nút "Xem nguồn": mở pop-up đọc tài liệu trong kho nội bộ (highlight đoạn liên quan, cho tải về .txt).
export default function SourceButton({ sourceId, label = 'Xem nguồn', className = '' }) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState(null);
  const [error, setError] = useState('');

  async function show() {
    setOpen(true);
    setError('');
    if (source?.id === sourceId) return;
    try {
      setSource(await api.source(sourceId));
    } catch (e) {
      setError(e.message || 'Không tải được nguồn');
    }
  }

  function download() {
    const body = `${source.title}\n${source.publisher}\n${source.reference}\n\n${source.content}\n`;
    const url = URL.createObjectURL(new Blob([body], { type: 'text/plain;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${source.id}.txt`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function downloadOriginal() {
    try {
      const blob = await api.sourceOriginal(sourceId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a'); link.href = url; link.download = source.original_filename; link.click(); URL.revokeObjectURL(url);
    } catch (e) { setError(e.message); }
  }
  if (!sourceId) return null;
  return (
    <>
      <button type="button" onClick={show}
        className={`inline-flex items-center gap-1 text-xs font-semibold text-accent-strong underline underline-offset-2 hover:text-accent ${className}`}>
        <BookOpenCheck size={13} />{label}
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
            <p className="text-xs text-muted">{source.publisher}</p>
            <div className="whitespace-pre-line rounded-md bg-paper-2 p-3 leading-relaxed">
              <Highlighted text={source.content} highlight={source.highlight} />
            </div>
            <p className="text-xs text-muted">
              Bản tóm tắt nội bộ của nhóm, chỉ tham khảo. {source.reference && <>Bản gốc: <a href={source.reference} target="_blank" rel="noopener noreferrer" className="underline">{source.publisher}</a></>}
              {source.original_url && <a className="block underline" href={source.original_url} target="_blank" rel="noopener noreferrer">Nguồn của tệp tải về</a>}
              {source.checked_at && <span className="block">Đối chiếu nguồn: {source.checked_at}</span>}
            </p>
          </div>
        )}
      </Modal>
    </>
  );
}
