import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Check, Search, Send, Undo2, X } from 'lucide-react';
import { api } from '../lib/api.js';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { Alert, Btn, Card, Modal, Select } from '../components/ui.jsx';
import MarkdownText from '../components/MarkdownText.jsx';
import { Badge, FLAG_REASON_LABELS, FLAG_STATUS } from '../components/FlagShared.jsx';

const GOAL_LABELS = {
  LOSE_WEIGHT: 'Giảm cân',
  GAIN_WEIGHT: 'Tăng cân',
  GAIN_MUSCLE: 'Tăng cơ',
  MAINTAIN: 'Duy trì',
  BUILD_MUSCLE: 'Tăng cơ',
  MEDICAL: 'Chế độ bệnh lý',
};

const EDITABLE = ['PENDING', 'DRAFT', 'RETURNED'];
const CLOSED = ['RESOLVED', 'DISMISSED'];
const EXPERT_TABS = [['Cần xử lý', EDITABLE], ['Chờ duyệt', ['SUBMITTED']], ['Đã xong', CLOSED]];
const ADMIN_TABS = [['Cần duyệt', ['SUBMITTED']], ['Chờ chuyên gia', EDITABLE], ['Đã xong', CLOSED]];
const FIELD = 'w-full rounded-md border border-rule-2 bg-paper p-2.5 text-sm text-ink outline-none focus:border-accent-strong';

const plainText = (value) => (value || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd').toLowerCase();

const draftFrom = (item) => ({
  reply: item.expert_reply || '',
  sourceIds: (item.sources || []).map((s) => s.id),
  // Mặc định lưu đính chính vào kho; câu hỏi (đã ẩn danh) điền sẵn để chuyên gia chỉnh cho tổng quát
  addToRag: item.status === 'PENDING' ? true : Boolean(item.add_to_rag),
  ragQuestion: item.rag_question || (item.user_question || '').slice(0, 500),
  // Báo cáo liên quan bệnh nền / dị ứng: mặc định ẩn câu trả lời gốc
  hideAi: item.reason === 'UNSAFE_CONDITION',
  returnReason: '',
});

export default function ExpertChatFlags() {
  const { trAdmin, adminLocale } = useAdminTranslation();
  const isAdmin = localStorage.getItem('role') === 'ADMIN';
  const incoming = useLocation().state; // { flagId } khi mở từ Kho tài liệu
  const tabs = isAdmin ? ADMIN_TABS : EXPERT_TABS;

  const [items, setItems] = useState([]);
  const [tab, setTab] = useState(0);
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState(incoming?.flagId || null);
  const [draft, setDraft] = useState(null);
  const [returning, setReturning] = useState(false); // Admin đang nhập lý do trả lại
  const [sources, setSources] = useState([]);
  const [rejectReason, setRejectReason] = useState(null); // null = chưa mở hộp từ chối
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const selected = items.find((x) => x.id === selectedId) || null;

  function load() {
    return api.expertChatFlags('ALL')
      .then((rows) => setItems(rows || []))
      .catch((e) => setError(e.message || trAdmin('Không tải được danh sách phản hồi AI.')))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
    if (!isAdmin) api.pendingDocs('APPROVED').then((rows) => setSources(rows || [])).catch(() => setSources([]));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setDraft(selected ? draftFrom(selected) : null);
    setReturning(false);
  }, [selected?.id, selected?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const patch = (changes) => setDraft((prev) => ({ ...prev, ...changes }));

  function open(id) {
    setSelectedId(id);
    setError(null);
    setNotice(null);
  }

  async function run(request, message, close = true) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await request();
      await load();
      setNotice(message);
      if (close) setSelectedId(null);
    } catch (e) {
      setError(e.message || trAdmin('Không thể xử lý báo cáo.'));
    } finally {
      setBusy(false);
    }
  }

  const expertBody = (action) => ({
    action,
    expert_reply: draft.reply.trim() || null,
    add_to_rag: draft.addToRag,
    rag_question: draft.addToRag ? draft.ragQuestion.trim() : null,
    source_ids: draft.sourceIds,
  });

  function submit() {
    if (!draft.reply.trim()) return setError(trAdmin('Vui lòng nhập câu trả lời đính chính chuyên môn trước khi gửi.'));
    if (draft.sourceIds.length === 0) return setError(trAdmin('Vui lòng chọn ít nhất một nguồn trong Kho tài liệu.'));
    if (draft.addToRag && !draft.ragQuestion.trim()) {
      return setError(trAdmin('Vui lòng nhập câu hỏi tổng quát phi định danh để lưu vào kho tri thức RAG.'));
    }
    return run(() => api.reviewExpertChatFlag(selected.id, expertBody('SUBMIT')), trAdmin('Đã gửi đính chính cho Admin duyệt.'));
  }

  function reject() {
    const reason = rejectReason.trim();
    if (!reason) return;
    setRejectReason(null);
    run(() => api.reviewExpertChatFlag(selected.id, { action: 'REJECT', reject_reason: reason }),
      trAdmin('Đã từ chối báo cáo. Câu trả lời AI được giữ nguyên.'));
  }

  function decide(action) {
    if (action === 'RETURN' && !draft.returnReason.trim()) return setError(trAdmin('Vui lòng nhập lý do trả lại.'));
    return run(
      () => api.resolveExpertChatFlag(selected.id, {
        action,
        hide_ai_answer: action === 'APPROVE' && draft.hideAi,
        return_reason: action === 'RETURN' ? draft.returnReason.trim() : null,
      }),
      action === 'APPROVE' ? trAdmin('Đã duyệt và gửi đính chính tới người dùng.') : trAdmin('Đã trả lại cho Chuyên gia.'),
    );
  }

  // Báo cáo liên quan bệnh nền / dị ứng xếp trước, còn lại giữ thứ tự mới nhất
  const visible = items
    .filter((x) => tabs[tab][1].includes(x.status) && plainText(x.user_question).includes(plainText(query.trim())))
    .sort((a, b) => Number(b.reason === 'UNSAFE_CONDITION') - Number(a.reason === 'UNSAFE_CONDITION'));

  const statusBadge = (status) => {
    const [label, tone] = FLAG_STATUS[status] || [status, 'bg-paper-3 text-ink-2'];
    return <Badge className={tone}>{trAdmin(label)}</Badge>;
  };
  const reasonBadge = (reason) => (
    <Badge className={reason === 'UNSAFE_CONDITION' ? 'bg-danger-soft text-danger' : 'bg-warning-soft text-warning-strong'}>
      {trAdmin(FLAG_REASON_LABELS[reason] || reason)}
    </Badge>
  );
  const returnNote = (item) => item.status === 'RETURNED' && item.return_reason && (
    <p className="rounded-md bg-danger-soft p-3 text-sm text-danger">{trAdmin('Admin trả lại:')} {item.return_reason}</p>
  );

  const health = selected?.user_health_summary || {};
  const canEdit = !isAdmin && selected && EDITABLE.includes(selected.status);
  const canDecide = isAdmin && selected?.status === 'SUBMITTED';

  const context = selected && (
    <Card className="space-y-4 p-4">
      <div>
        <p className="mb-1 text-xs font-bold uppercase tracking-wide text-muted">{trAdmin('Câu hỏi người dùng')}</p>
        <p className="whitespace-pre-wrap text-sm font-semibold text-ink">{selected.user_question || trAdmin('(Không có câu hỏi liền trước)')}</p>
        {selected.user_note && <p className="mt-2 text-xs text-ink-2"><strong>{trAdmin('Ghi chú báo cáo:')}</strong> {selected.user_note}</p>}
        {!isAdmin && (health.goal || health.conditions?.length || health.allergies?.length) && (
          <div className="mt-2 flex flex-wrap gap-2">
            {health.goal && <Badge className="bg-paper-3 text-ink">{trAdmin('Mục tiêu:')} {trAdmin(GOAL_LABELS[health.goal] || health.goal)}</Badge>}
            {health.conditions?.map((c) => <Badge key={c} className="bg-danger-soft text-danger">{trAdmin('Bệnh nền:')} {c}</Badge>)}
            {health.allergies?.map((a) => <Badge key={a} className="bg-warning-soft text-warning-strong">{trAdmin('Dị ứng:')} {a}</Badge>)}
          </div>
        )}
      </div>
      <div className="border-t border-paper-3 pt-3">
        <p className="mb-1 text-xs font-bold uppercase tracking-wide text-danger">{trAdmin('Câu trả lời AI bị báo cáo')}</p>
        <div className="max-h-80 overflow-y-auto text-sm leading-relaxed text-ink-2"><MarkdownText text={selected.ai_answer} /></div>
        {!!selected.citations?.length && (
          <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-muted">{trAdmin('Nguồn:')} {selected.citations.length}</summary>
            <ul className="mt-2 space-y-2">
              {selected.citations.map((c, i) => (
                <li key={i} className="break-all">
                  <p className="font-medium">[{i + 1}] {c.title}</p>
                  <p className="text-muted">{trAdmin(c.source_type === 'EXTERNAL' ? 'Nguồn ngoài — chưa được chuyên gia duyệt' : 'Nguồn từ kho tri thức')}</p>
                  {/^https?:\/\//i.test(c.url || '') && <a className="text-accent-strong underline" href={c.url} target="_blank" rel="noopener noreferrer">{c.url}</a>}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </Card>
  );

  return (
    <div className="space-y-5">
      <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">{trAdmin('Duyệt phản hồi AI')}</h1>

      {notice && <Alert tone="success">{notice}</Alert>}
      {error && <Alert tone="danger">{trAdmin(error)}</Alert>}

      {!selected ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {tabs.map(([label, statuses], i) => (
              <button key={label} type="button" onClick={() => { setTab(i); setNotice(null); setError(null); }} aria-pressed={tab === i}
                className={`rounded-md px-4 py-2 text-sm font-semibold ${tab === i ? 'bg-accent-strong text-white' : 'bg-paper-2 text-ink-2 hover:bg-paper-3'}`}>
                {trAdmin(label)} ({items.filter((x) => statuses.includes(x.status)).length})
              </button>
            ))}
            <label className="relative min-w-[12rem] flex-1">
              <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label={trAdmin('Tìm theo câu hỏi')}
                placeholder={trAdmin('Tìm theo câu hỏi')} className="w-full rounded-md border border-rule-2 bg-paper-2 py-2 pl-9 pr-3 text-sm text-ink" />
            </label>
          </div>
          {loading ? (
            <Card className="p-6 text-center text-sm text-muted">{trAdmin('Đang tải danh sách phản hồi AI…')}</Card>
          ) : visible.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted">{trAdmin('Không có báo cáo nào ở trạng thái này.')}</Card>
          ) : visible.map((item) => (
            <button key={item.id} type="button" onClick={() => open(item.id)} className="block w-full text-left">
              <Card className="space-y-2 p-4 hover:border-accent-strong">
                <p className="line-clamp-2 text-sm font-semibold text-ink">{item.user_question || trAdmin('(Không có câu hỏi liền trước)')}</p>
                <div className="flex flex-wrap items-center gap-2">
                  {reasonBadge(item.reason)}
                  {tabs[tab][1].length > 1 && item.status !== 'PENDING' && statusBadge(item.status)}
                  <span className="ml-auto text-xs text-muted">{new Date(item.created_at).toLocaleDateString(adminLocale)}</span>
                </div>
              </Card>
            </button>
          ))}
        </>
      ) : draft && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Btn type="button" variant="subtle" onClick={() => { setSelectedId(null); setError(null); }}>← {trAdmin('Quay lại danh sách câu hỏi')}</Btn>
            <div className="flex flex-wrap gap-2">{reasonBadge(selected.reason)}{statusBadge(selected.status)}</div>
          </div>
          {returnNote(selected)}

          <div className="grid gap-4 lg:grid-cols-2">
            {context}
            {canEdit ? (
              <Card className="space-y-3 border-accent-strong/50 p-4">
                <label className="block text-sm font-semibold text-ink">{trAdmin('Câu trả lời đính chính')}
                  <textarea rows={6} maxLength={5000} value={draft.reply} onChange={(e) => patch({ reply: e.target.value })} className={`mt-1 font-normal ${FIELD}`} />
                </label>

                <div className="space-y-2">
                  <p className="text-sm font-semibold text-ink">{trAdmin('Nguồn tham khảo (bắt buộc)')}</p>
                  <div className="flex flex-wrap gap-2">
                    {draft.sourceIds.map((id) => (
                      <Badge key={id} className="bg-info-soft text-info">
                        {sources.find((s) => s.id === id)?.title || selected.sources?.find((s) => s.id === id)?.title || id}
                        <button type="button" aria-label={trAdmin('Bỏ nguồn')} onClick={() => patch({ sourceIds: draft.sourceIds.filter((x) => x !== id) })}><X size={12} /></button>
                      </Badge>
                    ))}
                  </div>
                  <Select aria-label={trAdmin('Thêm nguồn')} value="" className="w-full"
                    onChange={(e) => e.target.value && patch({ sourceIds: [...draft.sourceIds, e.target.value] })}>
                    <option value="">{trAdmin('+ Thêm nguồn')}</option>
                    {sources.filter((s) => !draft.sourceIds.includes(s.id)).map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                  </Select>
                </div>

                <label className="flex items-center gap-2 text-sm text-ink">
                  <input type="checkbox" className="h-4 w-4 accent-accent-strong" checked={draft.addToRag} onChange={(e) => patch({ addToRag: e.target.checked })} />
                  {trAdmin('Lưu vào Kho tài liệu sau khi duyệt')}
                </label>
                {draft.addToRag && (
                  <label className="block text-xs font-semibold text-ink">{trAdmin('Câu hỏi trong kho (bỏ thông tin cá nhân)')}
                    <input type="text" maxLength={500} value={draft.ragQuestion} onChange={(e) => patch({ ragQuestion: e.target.value })} className={`mt-1 font-normal ${FIELD}`} />
                  </label>
                )}

                <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                  <Btn type="button" variant="danger-subtle" size="md" disabled={busy} onClick={() => setRejectReason('')} className="mr-auto">
                    <X size={15} />{trAdmin('Từ chối báo cáo')}
                  </Btn>
                  <Btn type="button" variant="subtle" size="md" disabled={busy}
                    onClick={() => run(() => api.reviewExpertChatFlag(selected.id, expertBody('SAVE')), trAdmin('Đã lưu nháp đính chính.'), false)}>
                    {trAdmin('Lưu nháp')}
                  </Btn>
                  <Btn type="button" variant="primary" size="md" disabled={busy} onClick={submit}>
                    <Send size={15} />{busy ? trAdmin('Đang xử lý…') : trAdmin('Gửi duyệt')}
                  </Btn>
                </div>
              </Card>
            ) : (
              <Card className="space-y-3 p-4">
                {selected.expert_reply ? (
                  <>
                    <p className="text-sm font-bold text-accent-strong">{trAdmin('Đính chính của chuyên gia:')}</p>
                    <div className="text-sm text-ink"><MarkdownText text={selected.expert_reply} /></div>
                    {!!selected.sources?.length && (
                      <p className="text-xs text-muted">{trAdmin('Nguồn:')} {selected.sources.map((s) => s.title).join(' · ')}</p>
                    )}
                    {selected.add_to_rag && <p className="text-xs text-muted">{trAdmin('Câu hỏi lưu kho:')} {selected.rag_question}</p>}
                  </>
                ) : (
                  <p className="text-sm text-ink-2">
                    {selected.status === 'DISMISSED'
                      ? `${trAdmin('Đã từ chối báo cáo.')} ${selected.reject_reason || selected.expert_note || ''}`
                      : trAdmin('Đang chờ Chuyên gia xử lý.')}
                  </p>
                )}
                {canDecide && (
                  <div className="space-y-3 border-t border-paper-3 pt-3">
                    <label className="flex items-center gap-2 text-sm text-ink">
                      <input type="checkbox" className="h-4 w-4 accent-accent-strong" checked={draft.hideAi} onChange={(e) => patch({ hideAi: e.target.checked })} />
                      {trAdmin('Ẩn câu trả lời AI gốc trên giao diện người dùng')}
                    </label>
                    {returning && (
                      <label className="block text-xs font-semibold text-ink">{trAdmin('Lý do trả lại')}
                        <textarea autoFocus rows={2} maxLength={1000} value={draft.returnReason} onChange={(e) => patch({ returnReason: e.target.value })} className={`mt-1 font-normal ${FIELD}`} />
                      </label>
                    )}
                    <div className="flex flex-wrap justify-end gap-2">
                      <Btn type="button" variant="danger-subtle" size="md" disabled={busy} onClick={() => (returning ? decide('RETURN') : setReturning(true))}>
                        <Undo2 size={15} />{trAdmin(returning ? 'Xác nhận trả lại' : 'Trả lại chuyên gia')}
                      </Btn>
                      <Btn type="button" variant="primary" size="md" disabled={busy} onClick={() => decide('APPROVE')}>
                        <Check size={15} />{trAdmin('Duyệt và gửi người dùng')}
                      </Btn>
                    </div>
                  </div>
                )}
              </Card>
            )}
          </div>
        </div>
      )}

      <Modal open={rejectReason !== null} onClose={() => setRejectReason(null)} icon={<X size={22} />} tone="danger"
        title={trAdmin('Từ chối báo cáo này?')}
        footer={(
          <>
            <Btn variant="ghost" size="md" onClick={() => setRejectReason(null)}>{trAdmin('Quay lại')}</Btn>
            <Btn variant="danger" size="md" disabled={busy || !rejectReason?.trim()} onClick={reject}>{trAdmin('Xác nhận từ chối')}</Btn>
          </>
        )}>
        <p className="text-sm text-ink-2">{trAdmin('Báo cáo được đóng, không chuyển sang Admin, câu trả lời gốc vẫn hiển thị.')}</p>
        <label className="mt-3 block text-sm font-medium text-ink">{trAdmin('Lý do (bắt buộc, người dùng sẽ thấy)')}
          <textarea rows={3} maxLength={1000} value={rejectReason || ''} onChange={(e) => setRejectReason(e.target.value)} className={`mt-1 ${FIELD}`} />
        </label>
      </Modal>
    </div>
  );
}
