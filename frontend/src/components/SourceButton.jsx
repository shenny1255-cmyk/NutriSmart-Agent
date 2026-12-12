import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BookOpenCheck } from 'lucide-react';
import { api } from '../lib/api.js';
import { Btn, Modal } from './ui.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';

// Mỗi nguồn chỉ tải một lần dù nhiều thẻ cùng dẫn tới nó.
const cache = new Map();
function loadSource(id) {
  if (!cache.has(id)) {
    const request = api.source(id);
    request.catch(() => cache.delete(id));
    cache.set(id, request);
  }
  return cache.get(id);
}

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

// Nút "Xem nguồn": mở pop-up đọc tài liệu trong kho nội bộ, tô sáng + tự cuộn tới trích dẫn
// và trỏ thẳng sang bài viết tương ứng trong Kho bài viết (không dẫn link ngoài).
export default function SourceButton({ sourceId, label = 'Xem nguồn', className = '' }) {
  const navigate = useNavigate();
  const { tr } = usePageTranslation();
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState(null);
  const [error, setError] = useState('');
  const markRef = useRef(null);

  useEffect(() => {
    let alive = true;
    setSource(null);
    if (sourceId) loadSource(sourceId).then((data) => alive && setSource(data)).catch(() => {});
    return () => { alive = false; };
  }, [sourceId]);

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
    try {
      setSource(await loadSource(sourceId));
    } catch (e) {
      setError(e.message || 'Không tải được nguồn');
    }
  }

  function openInArticles() {
    if (!source?.article_id) return;
    setOpen(false);
    navigate(`/articles/${source.article_id}`, { state: { highlight: source.highlight } });
  }

  if (!sourceId) return null;
  return (
    <>
      <span className={`inline-flex max-w-full flex-col items-start gap-0.5 ${className}`}>
        <button type="button" onClick={show}
          className="inline-flex items-center gap-1 text-xs font-semibold text-accent-strong underline underline-offset-2 hover:text-accent">
          <BookOpenCheck size={13} aria-hidden="true" />{tr(label)}
        </button>
        {source?.citation_line && <cite className="text-[11px] not-italic leading-snug text-muted [overflow-wrap:anywhere]">{source.citation_line}</cite>}
      </span>
      <Modal open={open} onClose={() => setOpen(false)} icon={<BookOpenCheck size={20} />} title={source?.title || 'Nguồn tài liệu'}
        footer={<>
          {source?.article_id && (
            <Btn variant="secondary" size="md" onClick={openInArticles}>
              Xem bài viết đã được công bố
            </Btn>
          )}
          <Btn variant="primary" size="md" onClick={() => setOpen(false)}>Đóng</Btn>
        </>}>
        {error && <p className="text-sm text-danger">{error}</p>}
        {!error && !source && <p className="text-sm text-muted">Đang tải…</p>}
        {source && (
          <div className="space-y-3 text-sm text-ink-2">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <span className="font-medium text-ink">
                {source.citation_line}{source.year ? ` (${source.year})` : ''}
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
              {source.checked_at && <span className="block">Đối chiếu: {source.checked_at}</span>}
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}
