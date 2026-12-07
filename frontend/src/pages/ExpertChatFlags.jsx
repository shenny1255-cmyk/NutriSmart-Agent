import { useEffect, useState } from 'react';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import {
  CheckCircle2, Clock, Flag, MessageSquareWarning, Send, ShieldAlert, XCircle,
} from 'lucide-react';
import { api } from '../lib/api.js';
import { Alert, Btn, Card } from '../components/ui.jsx';
import MarkdownText from '../components/MarkdownText.jsx';

const TABS = [
  { key: 'PENDING', label: 'Chờ xử lý' },
  { key: 'RESOLVED', label: 'Đã đính chính' },
  { key: 'DISMISSED', label: 'Đã bỏ qua' },
];

const STATUS_LABELS = {
  PENDING: 'Chờ xử lý',
  RESOLVED: 'Đã đính chính',
  DISMISSED: 'Đã bỏ qua',
};

const REASON_LABELS = {
  INACCURATE: 'Thông tin chưa chính xác',
  UNSAFE_CONDITION: 'Chưa phù hợp bệnh nền / dị ứng',
  MISSING_CITATION: 'Thiếu nguồn trích dẫn tin cậy',
  OTHER: 'Lý do khác',
};

const GOAL_LABELS = {
  LOSE_WEIGHT: 'Giảm cân',
  GAIN_WEIGHT: 'Tăng cân',
  GAIN_MUSCLE: 'Tăng cơ',
  MAINTAIN: 'Duy trì',
  BUILD_MUSCLE: 'Tăng cơ',
  MEDICAL: 'Chế độ bệnh lý',
};

export default function ExpertChatFlags() {
  const { trAdmin, adminLocale } = useAdminTranslation();
  const isAdmin = localStorage.getItem('role') === 'ADMIN';
  const [statusTab, setStatusTab] = useState('PENDING');
  const [items, setItems] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [feedback, setFeedback] = useState(null);

  // State riêng cho từng mục: { [flagId]: { reply, note, ragQuestion, addToRag, busy } }
  const [drafts, setDrafts] = useState({});

  function loadFlags(targetStatus = statusTab) {
    setLoading(true);
    setError(null);
    api.expertChatFlags(targetStatus)
      .then((rows) => {
        const list = rows || [];
        setItems(list);
        setSelectedId((prev) => (list.some((r) => r.id === prev) ? prev : null));
        const nextDrafts = {};
        list.forEach((r) => {
          nextDrafts[r.id] = {
            reply: r.expert_reply || '',
            hideAi: r.hide_ai_answer ?? true,
            note: r.expert_note || '',
            ragQuestion: '',
            // Mặc định không tự gửi vào RAG để chuyên gia chủ động cân nhắc khi cần lưu kho tri thức
            addToRag: false,
            busy: false,
          };
        });
        setDrafts(nextDrafts);
      })
      .catch((e) => setError(e.message || trAdmin('Không tải được danh sách phản hồi AI.')))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    setSelectedId(null);
    loadFlags(statusTab);
  }, [statusTab]); // eslint-disable-line react-hooks/exhaustive-deps

  function updateDraft(id, patch) {
    setDrafts((prev) => ({
      ...prev,
      [id]: {
        ...(prev[id] || { reply: '', note: '', ragQuestion: '', addToRag: false, busy: false }),
        ...patch,
      },
    }));
  }

  async function handleAction(flagId, action) {
    const draft = drafts[flagId] || { reply: '', note: '', ragQuestion: '', addToRag: false };
    if (action === 'RESOLVE' && !draft.reply.trim()) {
      setError(trAdmin('Vui lòng nhập câu trả lời đính chính chuyên môn trước khi gửi.'));
      return;
    }
    if (action === 'RESOLVE' && draft.addToRag && !draft.ragQuestion.trim()) {
      setError(trAdmin('Vui lòng nhập câu hỏi tổng quát phi định danh để lưu vào kho tri thức RAG.'));
      return;
    }

    setError(null);
    setFeedback(null);
    updateDraft(flagId, { busy: true });
    try {
      const res = await api.resolveExpertChatFlag(flagId, {
        action,
        hide_ai_answer: action === 'RESOLVE' && Boolean(draft.hideAi),
        expert_reply: action === 'RESOLVE' ? draft.reply.trim() : null,
        expert_note: draft.note?.trim() || null,
        add_to_rag: Boolean(draft.addToRag),
        rag_question: action === 'RESOLVE' && draft.addToRag ? draft.ragQuestion.trim() : null,
      });
      if (action !== 'RESOLVE') {
        setFeedback({ tone: 'success', text: trAdmin('Đã bỏ qua báo cáo này (AI trả lời đúng).') });
      } else if (!res.document_id) {
        setFeedback({ tone: 'success', text: trAdmin('Đã gửi đính chính tới người dùng.') });
      } else {
        setFeedback({
          tone: 'success',
          text: trAdmin('Đã gửi đính chính tới người dùng và chuyển cặp Hỏi-Đáp sang hàng đợi Duyệt tài liệu (chưa tự đưa vào RAG cho đến khi được duyệt).'),
        });
      }
      setSelectedId(null);
      loadFlags(statusTab);
    } catch (e) {
      setError(e.message || trAdmin('Không thể xử lý báo cáo.'));
      updateDraft(flagId, { busy: false });
    }
  }

  const selectedItem = items.find((x) => x.id === selectedId) || null;
  const selectedDraft = selectedItem
    ? (drafts[selectedItem.id] || { reply: '', note: '', ragQuestion: '', addToRag: false, busy: false })
    : null;
  const selectedHealth = selectedItem?.user_health_summary || {};
  const selectedConditions = selectedHealth.conditions || [];
  const selectedAllergies = selectedHealth.allergies || [];
  const selectedGoalLabel = GOAL_LABELS[selectedHealth.goal] || selectedHealth.goal;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">{trAdmin('Duyệt phản hồi AI')}</h1>
        <p className="mt-1 text-base text-ink-2">
          {trAdmin('Kiểm duyệt các câu trả lời AI bị người dùng báo cáo, gửi đính chính chuyên môn và đề xuất tài liệu chờ duyệt nếu cần bổ sung tri thức.')}
        </p>
      </header>

      <div className="flex flex-wrap gap-2 border-b border-paper-3 pb-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => { setStatusTab(t.key); setFeedback(null); setError(null); }}
            className={`rounded-md px-4 py-2 text-sm font-semibold transition-colors ${
              statusTab === t.key
                ? 'bg-accent-strong text-white shadow-whisper'
                : 'bg-paper-2 text-ink-2 hover:bg-paper-3 hover:text-ink'
            }`}
          >
            {trAdmin(t.label)}
          </button>
        ))}
      </div>

      {feedback && <Alert tone={feedback.tone}>{feedback.text}</Alert>}
      {error && <Alert tone="danger">{trAdmin(error)}</Alert>}

      <div className="space-y-4">
        {/* Cột trái: Danh sách dạng list gọn */}
        {!selectedItem && <div className="space-y-2.5">
          {loading ? (
            <Card className="p-6 text-center text-sm text-muted">{trAdmin('Đang tải danh sách phản hồi AI…')}</Card>
          ) : items.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted">{trAdmin('Không có báo cáo nào ở trạng thái này.')}</Card>
          ) : (
            items.map((item) => {
              const active = selectedId === item.id;
              return (
                <Card
                  key={item.id}
                  className={`space-y-2 p-4 transition-colors ${
                    active ? 'ring-2 ring-accent-strong bg-paper-2' : 'hover:bg-paper-3/60'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-warning-soft px-2.5 py-0.5 text-xs font-semibold text-warning-strong">
                      <Flag size={12} />
                      {trAdmin(REASON_LABELS[item.reason] || item.reason)}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-full bg-paper-3 px-2.5 py-0.5 text-xs font-semibold text-ink-2">
                      {item.status === 'PENDING' && <Clock size={12} />}
                      {item.status === 'RESOLVED' && <CheckCircle2 size={12} className="text-accent-strong" />}
                      {item.status === 'DISMISSED' && <XCircle size={12} />}
                      {trAdmin(STATUS_LABELS[item.status] || item.status)}
                    </span>
                  </div>

                  <button type="button" onClick={() => { setSelectedId(item.id); setError(null); setFeedback(null); }} className="block w-full text-left text-sm font-medium text-ink hover:text-accent-strong focus-visible:outline focus-visible:outline-focus">
                    <span className="line-clamp-2">{item.user_question || trAdmin('(Không có câu hỏi liền trước)')}</span>
                  </button>

                  <div className="flex items-center justify-between gap-2 pt-0.5">
                    <span className="text-xs text-muted">
                      {new Date(item.created_at).toLocaleString(adminLocale)}
                    </span>
                    <Btn
                      type="button"
                      size="sm"
                      variant={active ? 'primary' : 'subtle'}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedId(item.id);
                        setError(null);
                        setFeedback(null);
                      }}
                    >
                      {item.status === 'PENDING' ? trAdmin('Xem & Xử lý') : trAdmin('Xem chi tiết')}
                    </Btn>
                  </div>
                </Card>
              );
            })
          )}
        </div>}

        {selectedItem && (
          <div className="space-y-3">
            <Btn type="button" variant="subtle" onClick={() => { setSelectedId(null); setError(null); setFeedback(null); }}>← {trAdmin('Quay lại danh sách câu hỏi')}</Btn>
            <Card className="space-y-4 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-paper-3 pb-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-warning-soft px-3 py-1 text-xs font-semibold text-warning-strong">
                    <Flag size={13} />
                    {trAdmin(REASON_LABELS[selectedItem.reason] || selectedItem.reason)}
                  </span>
                  <span className="text-xs text-muted">
                    {new Date(selectedItem.created_at).toLocaleString(adminLocale)}
                  </span>
                </div>
                <span className="inline-flex items-center gap-1 rounded-full bg-paper-3 px-2.5 py-0.5 text-xs font-semibold text-ink-2">
                  {trAdmin(STATUS_LABELS[selectedItem.status] || selectedItem.status)}
                </span>
              </div>

              {/* Hồ sơ sức khỏe ẩn danh */}
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-ink">{trAdmin('Hồ sơ ẩn danh:')}</span>
                {selectedGoalLabel && (
                  <span className="rounded-full bg-paper-3 px-2.5 py-0.5 font-medium text-ink">
                    {trAdmin('Mục tiêu:')} {trAdmin(selectedGoalLabel)}
                  </span>
                )}
                {selectedConditions.length > 0 ? selectedConditions.map((c, idx) => (
                  <span key={`c-${idx}`} className="inline-flex items-center gap-1 rounded-full bg-danger-soft px-2.5 py-0.5 font-medium text-danger">
                    <ShieldAlert size={11} />
                    {trAdmin('Bệnh nền:')} {c}
                  </span>
                )) : (
                  <span className="text-muted">{trAdmin('Không có bệnh nền')}</span>
                )}
                {selectedAllergies.map((a, idx) => (
                  <span key={`a-${idx}`} className="rounded-full bg-warning-soft px-2.5 py-0.5 font-medium text-warning-strong">
                    {trAdmin('Dị ứng:')} {a}
                  </span>
                ))}
              </div>

              {/* Ngữ cảnh Hỏi & Đáp */}
              <div className="space-y-3">
                <div className="rounded-md bg-paper-2 p-3.5 shadow-hairline">
                  <p className="mb-1 text-xs font-bold uppercase tracking-wide text-muted">{trAdmin('Câu hỏi người dùng')}</p>
                  <p className="whitespace-pre-wrap text-sm text-ink">
                    {selectedItem.user_question || trAdmin('(Không có câu hỏi liền trước)')}
                  </p>
                  {selectedItem.user_note && (
                    <div className="mt-2.5 rounded bg-warning-soft/60 p-2 text-xs text-ink">
                      <span className="font-semibold">{trAdmin('Ghi chú báo cáo:')}</span> {selectedItem.user_note}
                    </div>
                  )}
                </div>

                <div className="rounded-md bg-paper-2 p-3.5 shadow-hairline">
                  <p className="mb-1 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-danger">
                    <MessageSquareWarning size={13} />
                    {trAdmin('Câu trả lời AI bị báo cáo')}
                  </p>
                  <div className="text-sm leading-relaxed text-ink-2">
                    <MarkdownText text={selectedItem.ai_answer} />
                    {!!selectedItem.citations?.length && <ul className="mt-3 space-y-2 border-t border-rule-2 pt-2">
                      {selectedItem.citations.map((c, i) => <li key={i} className="text-xs break-all">
                        <p className="font-medium">[{i + 1}] {c.title}</p>
                        <p className="text-muted">{trAdmin(c.source_type === 'EXTERNAL' ? 'Nguồn ngoài — chưa được chuyên gia duyệt' : 'Nguồn từ kho tri thức')}</p>
                        {/^https?:\/\//i.test(c.url || '') && <a className="text-accent-strong underline" href={c.url} target="_blank" rel="noopener noreferrer">{c.url}</a>}
                      </li>)}
                    </ul>}
                  </div>
                </div>
              </div>

              {selectedItem.status === 'PENDING' && isAdmin ? (
                <div className="space-y-3 border-t border-paper-3 pt-3">
                  <div>
                    <label className="mb-1 block text-sm font-semibold text-ink">
                      {trAdmin('Câu trả lời đính chính của chuyên gia')}
                    </label>
                    <textarea
                      rows={4}
                      value={selectedDraft.reply}
                      onChange={(e) => updateDraft(selectedItem.id, { reply: e.target.value })}
                      maxLength={5000}
                      placeholder={trAdmin('Nhập câu trả lời chuẩn chuyên môn để hiển thị cho người dùng…')}
                      className="w-full rounded-md border border-paper-3 bg-paper p-3 text-sm text-ink outline-none focus:border-accent-strong"
                    />
                  </div>

                  <label className="flex cursor-pointer items-center gap-2 text-sm text-ink">
                    <input
                      type="checkbox"
                      checked={selectedDraft.addToRag}
                      onChange={(e) => updateDraft(selectedItem.id, { addToRag: e.target.checked })}
                      className="h-4 w-4 accent-accent-strong"
                    />
                    {trAdmin('Đề xuất đưa vào hàng đợi Duyệt tài liệu (cần chuyên viên duyệt trước khi AI học)')}
                  </label>

                  {selectedDraft.addToRag && (
                    <div className="w-full">
                      <label className="mb-1 block text-xs font-semibold text-ink">
                        {trAdmin('Câu hỏi tổng quát để lưu RAG (không chứa thông tin cá nhân)')}
                      </label>
                      <input
                        type="text"
                        value={selectedDraft.ragQuestion || ''}
                        onChange={(e) => updateDraft(selectedItem.id, { ragQuestion: e.target.value })}
                        maxLength={500}
                        placeholder={trAdmin('VD: Người bị tiểu đường và dị ứng đậu phộng có nên dùng bơ đậu phộng không?')}
                        className="w-full rounded-md border border-paper-3 bg-paper px-3 py-2 text-sm text-ink outline-none focus:border-accent-strong"
                      />
                      <p className="mt-1 text-xs text-muted">
                        {trAdmin('Bản đính chính sẽ vào trạng thái Chờ duyệt ở mục Duyệt tài liệu; con người kiểm tra và bấm Duyệt thì AI mới dùng trong RAG.')}
                      </p>
                    </div>
                  )}

                  <label className="flex gap-2 text-sm"><input type="checkbox" checked={Boolean(selectedDraft.hideAi)} onChange={e => updateDraft(selectedItem.id, {hideAi: e.target.checked})} />Ẩn câu trả lời AI gốc trên giao diện người dùng</label>
                  <div className="flex flex-wrap justify-end gap-2 pt-1">
                    <Btn
                      type="button"
                      variant="ghost"
                      size="md"
                      disabled={selectedDraft.busy}
                      onClick={() => handleAction(selectedItem.id, 'DISMISS')}
                    >
                      <XCircle size={15} />
                      {trAdmin('Bỏ qua (AI trả lời đúng)')}
                    </Btn>
                    <Btn
                      type="button"
                      variant="primary"
                      size="md"
                      disabled={selectedDraft.busy}
                      onClick={() => handleAction(selectedItem.id, 'RESOLVE')}
                    >
                      <Send size={15} />
                      {selectedDraft.busy ? trAdmin('Đang xử lý…') : trAdmin('Gửi đính chính')}
                    </Btn>
                  </div>
                </div>
              ) : (
                <div className="rounded-md bg-accent-soft/40 p-3.5 text-sm">
                  {selectedItem.expert_reply ? (
                    <>
                      <p className="mb-1 font-bold text-accent-strong">{trAdmin('Đính chính của chuyên gia:')}</p>
                      <MarkdownText text={selectedItem.expert_reply} />
                    </>
                  ) : (
                    <p className="text-ink-2">
                      {trAdmin('Đã bỏ qua báo cáo.')}
                      {selectedItem.expert_note ? trAdmin(' Ghi chú: {0}', selectedItem.expert_note) : ''}
                    </p>
                  )}
                </div>
              )}
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}
