import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Check, Eye, PencilLine, Search, Send, ShieldAlert, Undo2, X } from 'lucide-react';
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

const EXPERT_TABS = ['PENDING', 'DRAFT', 'SUBMITTED', 'RETURNED', 'RESOLVED', 'DISMISSED'];
const ADMIN_TABS = ['SUBMITTED', 'RETURNED', 'RESOLVED', 'DISMISSED', 'PENDING'];
const EDITABLE = ['PENDING', 'DRAFT', 'RETURNED'];
const FIELD = 'w-full rounded-md border border-rule-2 bg-paper p-2.5 text-sm text-ink outline-none focus:border-accent-strong';

const plainText = (value) => (value || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd').toLowerCase();

const draftFrom = (item) => ({
  reply: item.expert_reply || '',
  sourceIds: (item.sources || []).map((s) => s.id),
  addToRag: Boolean(item.add_to_rag && item.status !== 'PENDING'),
  ragQuestion: item.rag_question || '',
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
  const [tab, setTab] = useState(tabs[0]);
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState(incoming?.flagId || null);
  const [draft, setDraft] = useState(null);
  const [sources, setSources] = useState([]);
  const [rejectReason, setRejectReason] = useState(null); // null = chưa mở hộp từ chối
  const [showPreview, setShowPreview] = useState(false);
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
    .filter((x) => x.status === tab && plainText(x.user_question).includes(plainText(query.trim())))
    .sort((a, b) => Number(b.reason === 'UNSAFE_CONDITION') - Number(a.reason === 'UNSAFE_CONDITION'));

  const statusBadge = (status) => {
    const [label, tone] = FLAG_STATUS[status] || [status, 'bg-paper-3 text-ink-2'];
    return <Badge className={tone}>{trAdmin(label)}</Badge>;
  };
  const reasonBadge = (reason) => (
    <>
      <Badge className={reason === 'UNSAFE_CONDITION' ? 'bg-danger-soft text-danger' : 'bg-warning-soft text-warning-strong'}>
        {trAdmin(FLAG_REASON_LABELS[reason] || reason)}
      </Badge>
      {reason === 'UNSAFE_CONDITION' && <Badge className="bg-danger-soft text-danger"><ShieldAlert size={11} />{trAdmin('Ưu tiên cao')}</Badge>}
    </>
  );
  const returnNote = (item) => item.status === 'RETURNED' && item.return_reason && (
    <p className="rounded-md bg-danger-soft p-3 text-sm text-danger">{trAdmin('Admin trả lại:')} {item.return_reason}</p>
  );

  const health = selected?.user_health_summary || {};
  const canEdit = !isAdmin && selected && EDITABLE.includes(selected.status);
  const canDecide = isAdmin && selected?.status === 'SUBMITTED';

  const context = selected && (
    <div className="space-y-3">
      {!isAdmin && (
        <Card className="flex flex-wrap items-center gap-2 p-4 text-xs">
          <span className="font-semibold text-ink">{trAdmin('Hồ sơ ẩn danh:')}</span>
          {health.goal && <Badge className="bg-paper-3 text-ink">{trAdmin('Mục tiêu:')} {trAdmin(GOAL_LABELS[health.goal] || health.goal)}</Badge>}
          {health.conditions?.length
            ? health.conditions.map((c) => <Badge key={c} className="bg-danger-soft text-danger">{trAdmin('Bệnh nền:')} {c}</Badge>)
            : <span className="text-muted">{trAdmin('Không có bệnh nền')}</span>}
          {health.allergies?.map((a) => <Badge key={a} className="bg-warning-soft text-warning-strong">{trAdmin('Dị ứng:')} {a}</Badge>)}
        </Card>
      )}
      <Card className="p-4">
        <p className="mb-1 text-xs font-bold uppercase tracking-wide text-muted">{trAdmin('Câu hỏi người dùng')}</p>
        <p className="whitespace-pre-wrap text-sm text-ink">{selected.user_question || trAdmin('(Không có câu hỏi liền trước)')}</p>
        {selected.user_note && <p className="mt-2 rounded bg-warning-soft/60 p-2 text-xs text-ink"><strong>{trAdmin('Ghi chú báo cáo:')}</strong> {selected.user_note}</p>}
      </Card>
      <Card className="p-4">
        <p className="mb-1 text-xs font-bold uppercase tracking-wide text-danger">{trAdmin('Câu trả lời AI bị báo cáo')}</p>
        <div className="text-sm leading-relaxed text-ink-2"><MarkdownText text={selected.ai_answer} /></div>
        {!!selected.citations?.length && (
          <ul className="mt-3 space-y-2 border-t border-rule-2 pt-2">
            {selected.citations.map((c, i) => (
              <li key={i} className="break-all text-xs">
                <p className="font-medium">[{i + 1}] {c.title}</p>
                <p className="text-muted">{trAdmin(c.source_type === 'EXTERNAL' ? 'Nguồn ngoài — chưa được chuyên gia duyệt' : 'Nguồn từ kho tri thức')}</p>
                {/^https?:\/\//i.test(c.url || '') && <a className="text-accent-strong underline" href={c.url} target="_blank" rel="noopener noreferrer">{c.url}</a>}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );

  return (
    <div className="space-y-5">
      <header>
        <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">{trAdmin('Duyệt phản hồi AI')}</h1>
        <p className="mt-1 text-base text-ink-2">
          {trAdmin(isAdmin
            ? 'Duyệt cuối đính chính do Chuyên gia gửi, hoặc trả lại kèm lý do.'
            : 'Xem từng báo cáo, từ chối nếu AI trả lời đúng, hoặc sửa lại và gửi Admin duyệt.')}
        </p>
      </header>

      {notice && <Alert tone="success">{notice}</Alert>}
      {error && <Alert tone="danger">{trAdmin(error)}</Alert>}

      {!selected ? (
        <>
          <label className="relative block">
            <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label={trAdmin('Tìm theo câu hỏi')}
              placeholder={trAdmin('Tìm theo câu hỏi')} className="w-full rounded-md border border-rule-2 bg-paper-2 py-2.5 pl-9 pr-3 text-sm text-ink" />
          </label>
          <div className="flex flex-wrap gap-2 border-b border-paper-3 pb-2">
            {tabs.map((key) => (
              <button key={key} type="button" onClick={() => { setTab(key); setNotice(null); setError(null); }} aria-pressed={tab === key}
                className={`rounded-md px-4 py-2 text-sm font-semibold ${tab === key ? 'bg-accent-strong text-white' : 'bg-paper-2 text-ink-2 hover:bg-paper-3'}`}>
                {trAdmin(FLAG_STATUS[key][0])} ({items.filter((x) => x.status === key).length})
              </button>
            ))}
          </div>
          {loading ? (
            <Card className="p-6 text-center text-sm text-muted">{trAdmin('Đang tải danh sách phản hồi AI…')}</Card>
          ) : visible.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted">{trAdmin('Không có báo cáo nào ở trạng thái này.')}</Card>
          ) : visible.map((item) => (
            <Card key={item.id} className={`space-y-2 p-4 ${item.reason === 'UNSAFE_CONDITION' ? 'border-danger/60' : ''}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-2">{reasonBadge(item.reason)}</div>
                {statusBadge(item.status)}
              </div>
              <p className="line-clamp-2 text-sm font-semibold text-ink">{item.user_question || trAdmin('(Không có câu hỏi liền trước)')}</p>
              {returnNote(item)}
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-muted">{new Date(item.created_at).toLocaleString(adminLocale)}</span>
                <Btn type="button" size="sm" variant={(isAdmin ? item.status === 'SUBMITTED' : EDITABLE.includes(item.status)) ? 'primary' : 'subtle'} onClick={() => open(item.id)}>
                  {(isAdmin ? item.status === 'SUBMITTED' : EDITABLE.includes(item.status)) ? trAdmin('Xem & Xử lý') : trAdmin('Xem chi tiết')}
                </Btn>
              </div>
            </Card>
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
                <p className="text-sm font-semibold text-ink">{trAdmin('Chọn hướng xử lý')}</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <button type="button" onClick={() => setRejectReason('')} className="rounded-md border border-rule-2 p-3 text-left hover:bg-danger-soft">
                    <span className="flex items-center gap-1.5 text-sm font-bold text-danger"><X size={15} />{trAdmin('Từ chối báo cáo')}</span>
                    <span className="block text-xs text-muted">{trAdmin('AI trả lời đúng. Kết thúc tại đây.')}</span>
                  </button>
                  <div className="rounded-md border border-accent-strong bg-accent-soft/30 p-3">
                    <span className="flex items-center gap-1.5 text-sm font-bold text-accent-strong"><PencilLine size={15} />{trAdmin('Sửa lại câu trả lời')}</span>
                    <span className="block text-xs text-muted">{trAdmin('Soạn đính chính rồi gửi Admin duyệt.')}</span>
                  </div>
                </div>

                <label className="block text-sm font-semibold text-ink">{trAdmin('Câu trả lời đính chính (người dùng sẽ đọc)')}
                  <textarea rows={6} maxLength={5000} value={draft.reply} onChange={(e) => patch({ reply: e.target.value })} className={`mt-1 font-normal ${FIELD}`} />
                </label>

                <div className="space-y-2">
                  <p className="text-sm font-semibold text-ink">{trAdmin('Nguồn tham khảo (bắt buộc, chọn từ Kho tài liệu)')}</p>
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
                  {trAdmin('Đề xuất đưa vào Kho tài liệu sau khi được duyệt')}
                </label>
                {draft.addToRag && (
                  <label className="block text-xs font-semibold text-ink">{trAdmin('Câu hỏi tổng quát để lưu RAG (không chứa thông tin cá nhân)')}
                    <input type="text" maxLength={500} value={draft.ragQuestion} onChange={(e) => patch({ ragQuestion: e.target.value })} className={`mt-1 font-normal ${FIELD}`} />
                  </label>
                )}

                <div className="flex flex-wrap justify-end gap-2 pt-1">
                  <Btn type="button" variant="subtle" size="md" disabled={busy}
                    onClick={() => run(() => api.reviewExpertChatFlag(selected.id, expertBody('SAVE')), trAdmin('Đã lưu nháp đính chính.'), false)}>
                    {trAdmin('Lưu nháp')}
                  </Btn>
                  <Btn type="button" variant="subtle" size="md" disabled={!draft.reply.trim()} onClick={() => setShowPreview(true)}>
                    <Eye size={15} />{trAdmin('Xem như người dùng')}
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
                    <label className="block text-xs font-semibold text-ink">{trAdmin('Lý do trả lại (bắt buộc khi trả lại)')}
                      <textarea rows={2} maxLength={1000} value={draft.returnReason} onChange={(e) => patch({ returnReason: e.target.value })} className={`mt-1 font-normal ${FIELD}`} />
                    </label>
                    <div className="flex flex-wrap justify-end gap-2">
                      <Btn type="button" variant="danger-subtle" size="md" disabled={busy} onClick={() => decide('RETURN')}>
                        <Undo2 size={15} />{trAdmin('Trả lại chuyên gia')}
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

      <Modal open={showPreview} onClose={() => setShowPreview(false)} icon={<Eye size={22} />} title={trAdmin('Xem như người dùng')}
        footer={<Btn variant="ghost" size="md" onClick={() => setShowPreview(false)}>{trAdmin('Đóng')}</Btn>}>
        <div className="max-h-[60vh] overflow-y-auto rounded-md bg-accent-soft/40 p-3 text-sm text-ink">
          <p className="mb-1 text-xs font-bold">{trAdmin('Chuyên gia dinh dưỡng đã đính chính:')}</p>
          <MarkdownText text={draft?.reply || ''} />
        </div>
      </Modal>
    </div>
  );
}
