import { usePageTranslation } from '../lib/pageTranslations.js';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Send, Bot, User, BookOpenText, ChevronDown, Trash2, Sparkles, Flag, CheckCircle2, Clock } from 'lucide-react';
import { api } from '../lib/api.js';
import { Modal, Btn } from '../components/ui.jsx';
import WarningList from '../components/WarningList.jsx';
import MarkdownText from '../components/MarkdownText.jsx';

const QUICK_PROMPTS = [
  'Gợi ý thực đơn giảm cân hôm nay cho tôi',
  'Chế độ ăn phù hợp cho người cao huyết áp',
  'Thịt bò và sữa có tốt cho người tăng huyết áp không?',
  'Mẹo uống đủ 2 lít nước mỗi ngày',
];

const FLAG_REASONS = [
  { value: 'INACCURATE', label: 'Thông tin chưa chính xác' },
  { value: 'UNSAFE_CONDITION', label: 'Chưa phù hợp bệnh nền / dị ứng' },
  { value: 'MISSING_CITATION', label: 'Thiếu nguồn trích dẫn tin cậy' },
  { value: 'OTHER', label: 'Lý do khác' },
];

function nextClientKey() {
  return `k-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

export default function Chat() {
  const { tr, lang } = usePageTranslation();
  const [messages, setMessages] = useState([]);   // { id?, role, content, citations?, flag? }
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);
  const [clearing, setClearing] = useState(false);
  const endRef = useRef(null);

  function loadHistory() {
    return api.chatHistory()
      .then((rows) => setMessages(rows.map((m) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        citations: m.citations,
        flag: m.flag || null,
      }))))
      .catch(() => { });
  }

  // Tải lịch sử trò chuyện khi mở trang
  useEffect(() => {
    loadHistory();
  }, []);

  // Tự cuộn xuống tin nhắn mới nhất
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  async function sendPrompt(text) {
    const promptText = (text || input).trim();
    if (!promptText || sending) return;

    setError(null);
    setInput('');

    setMessages((m) => [
      ...m,
      { clientKey: nextClientKey(), role: 'user', content: promptText },
      { clientKey: nextClientKey(), role: 'assistant', content: '', citations: [] },
    ]);
    setSending(true);

    await api.streamChat(promptText, {
      language: lang,
      onToken: (token) => {
        setMessages((m) => {
          const next = [...m];
          const last = next[next.length - 1];
          if (last && last.role === 'assistant') {
            next[next.length - 1] = {
              ...last,
              content: last.content + token,
            };
          }
          return next;
        });
      },
      onDone: (citations, warnings, messageId) => {
        setMessages((m) => {
          const next = [...m];
          const last = next[next.length - 1];
          if (last && last.role === 'assistant') {
            next[next.length - 1] = {
              ...last,
              ...(messageId ? { id: messageId } : {}),
              citations,
              warnings,
            };
          }
          return next;
        });
        setSending(false);
      },
      onError: (err) => {
        setError(err || tr("Trợ lý AI chưa phản hồi được."));
        setSending(false);
      },
    });
  }

  function send(e) {
    e?.preventDefault();
    sendPrompt(input);
  }

  async function confirmClearHistory() {
    setClearing(true);
    try {
      await api.clearChatHistory();
      setMessages([]);
      setConfirmClearOpen(false);
    } catch {
      setError(tr("Không thể xóa lịch sử trò chuyện."));
    } finally {
      setClearing(false);
    }
  }

  return (
    <div className="nutri-chat mx-auto flex max-w-3xl flex-col">
      <header className="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-ink">{tr("Trợ lý AI")}</h1>
          <p className="text-sm font-medium text-ink-2">{tr("Tư vấn dinh dưỡng cá nhân hóa dựa trên hồ sơ và lộ trình của bạn.")}{' '}</p>
        </div>
        {messages.length > 0 && (
          <button
            onClick={() => setConfirmClearOpen(true)}
            className="flex items-center gap-1.5 rounded-xl border border-danger-soft bg-paper-2 px-3.5 py-1.5 text-xs font-semibold text-danger hover:bg-danger-soft transition-colors shadow-whisper"
            title={tr("Xóa lịch sử chat")}
          >
            <Trash2 size={14} />{tr("Xóa lịch sử")}{' '}</button>
        )}
      </header>

      {/* Khung chứa tin nhắn với Viền Gradient Glassmorphic Sang trọng (Luxurious Aura Ring) */}
      <div className="nutri-chat-panel relative flex-1 min-h-0 rounded-xl border border-rule-2 bg-paper-2">
        <div className="flex h-full flex-col space-y-4 overflow-y-auto rounded-xl bg-paper-2 p-5 pt-6 backdrop-blur-xl md:p-6 [&::-webkit-scrollbar]:w-1.5 [&::-webkit-scrollbar-track]:bg-transparent [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-rule-2 hover:[&::-webkit-scrollbar-thumb]:bg-rule">
          {messages.length === 0 && !sending && (
            <div className="flex h-full flex-col items-center justify-center p-4 text-center">
              <span className="mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-accent-soft text-accent-strong shadow-whisper border border-accent/20">
                <Bot size={32} />
              </span>
              <h2 className="font-display text-lg font-bold text-ink">{tr("Xin chào! Tôi có thể giúp gì cho dinh dưỡng của bạn?")}</h2>
              <p className="mt-1 max-w-md text-sm font-medium text-ink-2">{tr("Bấm chọn nhanh câu hỏi gợi ý bên dưới hoặc tự nhập thắc mắc của bạn để bắt đầu.")}{' '}</p>

              {/* Quick Suggestion Chips nổi bật sắc nét */}
              <div className="mt-6 flex flex-wrap justify-center gap-2.5 max-w-xl">
                {QUICK_PROMPTS.map((prompt, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => sendPrompt(tr(prompt))}
                    className="flex items-center gap-2 rounded-xl border border-rule-2 bg-paper-3 px-4 py-2.5 text-xs font-semibold text-ink shadow-whisper transition-all duration-short hover:scale-[1.02] hover:bg-accent-soft hover:border-accent-strong hover:shadow-card active:scale-100"
                  >
                    <Sparkles size={14} className="shrink-0 text-accent-strong" />
                    {tr(prompt)}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, i) => {
            const isWaitingFirstToken = sending && i === messages.length - 1 && m.role === 'assistant' && !m.content;
            if (isWaitingFirstToken) {
              return (
                <div key={i} className="flex items-center gap-3">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-strong border border-accent/20">
                    <Bot size={16} />
                  </span>
                  <span className="flex items-center gap-1 rounded-2xl bg-paper-2 px-4 py-3 shadow-whisper border border-rule-2" aria-label={tr("Đang soạn câu trả lời")}>
                    <Dot delay="0ms" /><Dot delay="150ms" /><Dot delay="300ms" />
                  </span>
                </div>
              );
            }
            if (m.role === 'assistant' && !m.content) return null;
            return (
              <Bubble
                key={m.clientKey || m.id || i}
                messageId={m.id}
                role={m.role}
                content={m.content}
                citations={m.citations}
                warnings={m.warnings}
                flag={m.flag}
                onFlagged={(nextFlag) => {
                  setMessages((prev) => prev.map((item, idx) => (idx === i ? { ...item, flag: nextFlag } : item)));
                }}
              />
            );
          })}

          <div ref={endRef} />
        </div>
      </div>

      {error && (
        <p className="mt-2 rounded-lg bg-danger-soft px-3.5 py-2 text-xs font-medium text-danger">{tr(error)}</p>
      )}

      {/* Input controls hợp nhất với Viền Gradient Sang trọng */}
      <form onSubmit={send} className="mt-3.5 flex items-center gap-2 rounded-2xl p-[1.5px] bg-rule-2 shadow-card shrink-0">
        <div className="flex w-full items-center gap-2 rounded-[14px] bg-paper-2 p-1.5 pl-4 backdrop-blur-md">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={tr("Nhập câu hỏi của bạn…")}
            disabled={sending}
            className="min-w-0 flex-1 bg-transparent py-2 text-sm text-ink outline-none placeholder:text-muted disabled:cursor-not-allowed disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className={[
              'flex h-10 items-center gap-2 rounded-xl bg-accent-strong px-5 text-sm font-semibold text-accent-ink shadow-whisper',
              'transition-all duration-short ease-out',
              'hover:shadow-card hover:scale-[1.02] active:scale-[0.98]',
              'disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:shadow-whisper disabled:hover:scale-100',
            ].join(' ')}
          >
            <Send size={15} />
            <span className="hidden sm:inline">{sending ? tr("Đang gửi…") : tr("Gửi")}</span>
          </button>
        </div>
      </form>

      {/* Modal xác nhận xóa lịch sử trò chuyện */}
      <Modal
        open={confirmClearOpen}
        onClose={() => !clearing && setConfirmClearOpen(false)}
        icon={<Trash2 size={20} />}
        tone="danger"
        title={tr("Xóa lịch sử trò chuyện")}
        footer={
          <>
            <Btn variant="ghost" onClick={() => setConfirmClearOpen(false)} disabled={clearing}>{tr("Hủy bỏ")}{' '}</Btn>
            <Btn variant="danger" onClick={confirmClearHistory} disabled={clearing}>
              {clearing ? tr("Đang xóa…") : tr("Xóa tất cả")}
            </Btn>
          </>
        }
      >
        <p className="text-ink-2">{tr("Bạn có chắc chắn muốn xóa toàn bộ lịch sử trò chuyện này không? Hành động này không thể hoàn tác.")}{' '}</p>
      </Modal>
    </div>
  );
}

function Dot({ delay }) {
  return (
    <span
      className="h-1.5 w-1.5 rounded-full bg-muted animate-bounce motion-reduce:animate-none"
      style={{ animationDelay: delay, animationDuration: '900ms' }}
    />
  );
}

function Bubble({ messageId, role, content, citations, warnings, flag, onFlagged }) {
  const isUser = role === 'user';
  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      <div
        className={[
          'flex h-8 w-8 shrink-0 items-center justify-center rounded-full shadow-whisper',
          isUser ? 'bg-accent-strong text-accent-ink' : 'bg-accent-soft text-accent-strong border border-accent/20',
        ].join(' ')}
      >
        {isUser ? <User size={16} /> : <Bot size={16} />}
      </div>
      <div className={`min-w-0 max-w-[85%] sm:max-w-[80%] ${isUser ? 'items-end' : ''}`}>
        <div
          className={[
            'rounded-2xl px-4 py-3 text-sm leading-relaxed [overflow-wrap:anywhere] shadow-whisper',
            isUser
              ? 'whitespace-pre-wrap rounded-tr-xs bg-accent-strong text-accent-ink font-medium'
              : 'rounded-tl-xs bg-paper-2 text-ink border border-rule-2',
          ].join(' ')}
        >
          {/* Câu trả lời AI: hiển thị markdown (đậm, danh sách...) thay vì lộ dấu ** */}
          {isUser ? content : <MarkdownText text={content} />}
        </div>
        {!isUser && <WarningList warnings={warnings} compact limit={3} />}
        {!isUser && citations?.length > 0 && <Citations items={citations} />}
        {!isUser && <FlagControl messageId={messageId} flag={flag} onFlagged={onFlagged} />}
      </div>
    </div>
  );
}

function FlagControl({ messageId, flag, onFlagged }) {
  const { tr } = usePageTranslation();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('INACCURATE');
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState(null);

  if (flag?.status === 'RESOLVED' && flag?.expert_reply) {
    return (
      <div className="mt-2 rounded-xl border border-rule-2 bg-accent-soft p-3 text-sm text-ink shadow-whisper">
        <p className="mb-1 flex items-center gap-1.5 text-xs font-bold text-ink">
          <CheckCircle2 size={14} className="shrink-0 text-accent-strong" />{tr("Chuyên gia dinh dưỡng đã đính chính:")}{' '}</p>
        <div className="text-sm leading-relaxed text-ink">
          <MarkdownText text={flag.expert_reply} />
        </div>
      </div>
    );
  }

  if (flag && flag.status !== 'RESOLVED' && flag.status !== 'DISMISSED') {
    const choDuyet = flag.status === 'SUBMITTED' || flag.status === 'RETURNED';
    return (
      <div className="mt-1.5 space-y-1">
        <p className="inline-flex items-center gap-1.5 rounded-full bg-warning-soft px-3 py-1 text-xs font-medium text-warning-strong">
          <Clock size={12} />{choDuyet ? tr("Đính chính đang chờ duyệt") : tr("Đã gửi chuyên gia kiểm tra")}</p>
        {flag.reason === 'UNSAFE_CONDITION' && (
          <p className="text-xs text-warning-strong">{tr("Câu trả lời này đang được kiểm tra. Chưa nên làm theo, nhất là khi bạn có bệnh nền.")}</p>
        )}
      </div>
    );
  }

  if (!messageId) return null;

  async function submitFlag(e) {
    e.preventDefault();
    setSubmitting(true);
    setErr(null);
    try {
      const data = await api.flagChatMessage(messageId, {
        reason,
        user_note: note.trim() || null,
      });
      onFlagged?.(data);
      setOpen(false);
      setNote('');
    } catch (e2) {
      setErr(e2.message || tr("Không gửi được báo cáo."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mt-1.5">
      {flag?.status === 'DISMISSED' && (
        <div className="mb-1.5 rounded-xl border border-rule-2 bg-paper-2 p-3 text-sm text-ink">
          <p className="text-xs font-bold">{tr("Chuyên gia đã kiểm tra: câu trả lời được giữ nguyên")}</p>
          {flag.reject_reason && <p className="mt-1 text-xs text-muted">{flag.reject_reason}</p>}
        </div>
      )}
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="inline-flex min-h-8 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium text-muted transition-colors hover:bg-warning-soft hover:text-warning-strong"
        >
          <Flag size={12} />{tr("Báo cáo chưa chuẩn")}{' '}</button>
      ) : (
        <form onSubmit={submitFlag} className="mt-1.5 space-y-2 rounded-xl border border-paper-3 bg-paper-2 p-3 text-xs shadow-whisper">
          <p className="font-semibold text-ink">{tr("Báo cáo câu trả lời cần chuyên gia kiểm tra")}</p>
          <select
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="w-full rounded-md border border-paper-3 bg-paper px-2.5 py-1.5 text-xs text-ink outline-none focus:border-accent-strong"
          >
            {FLAG_REASONS.map((r) => (
              <option key={r.value} value={r.value}>{tr(r.label)}</option>
            ))}
          </select>
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={1000}
            placeholder={tr("Ghi chú thêm cho chuyên gia (tùy chọn)…")}
            className="w-full rounded-md border border-paper-3 bg-paper px-2.5 py-1.5 text-xs text-ink outline-none focus:border-accent-strong"
          />
          <p className="text-[11px] text-muted">{tr("Chuyên gia sẽ xem câu hỏi, câu trả lời, ghi chú này cùng mục tiêu, bệnh nền và dị ứng của bạn. Hệ thống tự động che họ tên, email, số điện thoại; bạn không nên ghi thêm thông tin định danh.")}{' '}</p>
          {err && <p className="text-danger">{tr(err)}</p>}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => { setOpen(false); setErr(null); }}
              className="rounded-md px-2.5 py-1 font-medium text-ink-2 hover:bg-paper-3"
              disabled={submitting}
            >{tr("Hủy")}{' '}</button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-md bg-accent-strong px-3 py-1 font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
            >
              {submitting ? tr("Đang gửi…") : tr("Gửi báo cáo")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function Citations({ items }) {
  const { tr } = usePageTranslation();
  const [open, setOpen] = useState(true);
  return (
    <div className="mt-1.5">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className={[
          'flex min-h-9 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium',
          'transition-colors duration-short ease-out',
          'text-muted hover:bg-accent-soft hover:text-accent-strong active:bg-accent-soft',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
          open && 'bg-accent-soft text-accent-strong',
        ].filter(Boolean).join(' ')}
      >
        <BookOpenText size={13} />
        {items.length}{' '}{tr("tài liệu tham khảo")}{' '}<ChevronDown
          size={13}
          className={`transition-transform duration-short ease-in-out ${open ? 'rotate-180' : ''}`}
        />
      </button>

      <div
        className="grid transition-[grid-template-rows] duration-short ease-out"
        style={{ gridTemplateRows: open ? '1fr' : '0fr' }}
      >
        <ul className="min-h-0 space-y-1 overflow-hidden">
          {items.map((c, i) => {
            const title = c.title ?? c.source ?? c.name ?? (typeof c === 'string' ? c : `${tr("Tài liệu")} ${i + 1}`);
            const snippet = c.snippet ?? c.excerpt;
            return (
              <li key={i} className="mt-1 rounded-xl bg-paper-2 p-3 shadow-whisper border border-rule-2">
                <div className="flex items-start justify-between gap-2">
                  <p className="min-w-0 text-xs font-semibold text-ink [overflow-wrap:anywhere]">
                    <span className="mr-1.5 text-accent-strong [font-variant-numeric:tabular-nums]">[{i + 1}]</span>
                    {title}
                  </p>
                  {/* Không có id = bài đã gỡ hoặc bản đính chính, không có trang để đọc */}
                  {c.document_id && (
                    <Link
                      to={`/articles/${c.document_id}`}
                      aria-label={`${tr("Đọc bài")}: ${title}`}
                      className="inline-flex h-8 shrink-0 items-center gap-1 rounded-sm bg-accent-soft/70 px-2.5 text-[11px] font-semibold text-accent-strong transition-colors duration-short ease-out hover:bg-accent-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                    >
                      <BookOpenText size={13} />
                      <span>{tr("Đọc bài")}</span>
                    </Link>
                  )}
                </div>
                <p className="mt-1 text-[11px] font-medium text-muted">{tr(c.source_type === 'EXTERNAL' ? 'Nguồn ngoài — chưa được chuyên gia duyệt' : 'Nguồn từ kho tri thức')}</p>
                {/^https?:\/\//i.test(c.url || '') && <a href={c.url} target="_blank" rel="noopener noreferrer" className="mt-1 block break-all text-xs text-accent-strong underline">{tr('Nguồn')}: {c.url}</a>}
                {snippet && <p className="mt-1 text-xs leading-relaxed text-ink-2">{snippet}</p>}
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}