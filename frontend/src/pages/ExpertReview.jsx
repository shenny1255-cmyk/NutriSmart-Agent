import { useArticleTranslation } from '../lib/useArticleTranslation.js';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  RotateCcw, AlertTriangle, Check, X, Eye, CheckSquare, Square, PencilLine, Search, Send
} from 'lucide-react';
import { api } from '../lib/api.js';
import { Btn, Select, Alert, Card, Modal } from '../components/ui.jsx';
import ArticlePreview from '../components/ArticlePreview.jsx';
import { OriginalChatModal } from '../components/FlagShared.jsx';

const STATUS_FILTERS = [
  ['ALL', 'Tất cả'], ['DRAFT', 'Nháp'], ['PENDING', 'Chờ duyệt'], ['APPROVED', 'Đã duyệt'], ['REJECTED', 'Từ chối'],
];
const STATUS_BADGE = {
  DRAFT: ['Nháp', 'bg-paper-3 text-ink-2'],
  PENDING: ['Chờ duyệt', 'bg-warning-soft text-warning-strong'],
  APPROVED: ['Đã duyệt', 'bg-accent-soft text-accent-strong'],
  REJECTED: ['Từ chối', 'bg-danger-soft text-danger'],
};
const plainText = (value) => (value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase();
const sourceLabel = (name) => (/^Kho nguồn nội bộ/.test(name || '') ? 'HealthyRoute' : name);
const isCorrection = (d) => /^(Đính chính chuyên môn|Chuyên gia dinh dưỡng)\b.*(HealthyRoute|NutriSmart)/.test(d.source_name || '');
// Bộ lọc trạng thái dùng chung cho tab Đính chính AI
const FLAG_BY_FILTER = { ALL: ['SUBMITTED', 'RETURNED', 'RESOLVED'], PENDING: ['SUBMITTED'], APPROVED: ['RESOLVED'], REJECTED: ['RETURNED'], DRAFT: [] };
const FLAG_BADGE = {
  SUBMITTED: ['Chờ Admin duyệt', 'bg-info-soft text-info'],
  RETURNED: ['Bị trả lại', 'bg-danger-soft text-danger'],
  RESOLVED: ['Đã duyệt', 'bg-accent-soft text-accent-strong'],
};

// "Kho tài liệu" của Chuyên gia và "Bài viết chờ duyệt" của Admin.
export default function ExpertReview() {
  const { trAdmin, adminLocale } = useAdminTranslation();
  const navigate = useNavigate();
  const incoming = useLocation().state; // {message, status} khi vừa lưu bài ở tab Tạo tài liệu
  // Chỉ Admin được reset (backend cũng chặn); Expert không thấy nút này.
  const isAdmin = (() => { try { return localStorage.getItem('role') === 'ADMIN'; } catch { return false; } })();
  const [docs, setDocs] = useState([]);
  const [reviewStatus, setReviewStatus] = useState(incoming?.status || (isAdmin ? 'PENDING' : 'ALL'));
  const [query, setQuery] = useState('');
  const [cats, setCats] = useState([]);
  const [docCategoryMap, setDocCategoryMap] = useState({});
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(incoming?.message || null);

  // Batch selection state
  const [selectedIds, setSelectedIds] = useState([]);
  const [batchActioning, setBatchActioning] = useState(false);

  const [showResetModal, setShowResetModal] = useState(false);
  // Tài liệu đang chờ xác nhận từ chối: { ids: [...], label }
  const [rejectTarget, setRejectTarget] = useState(null);
  const [rejectReason, setRejectReason] = useState('');

  // Chỉ Admin duyệt cuối bài đã gửi; Expert sửa và gửi duyệt bản nháp hoặc bài bị từ chối.
  const canReview = (doc) => isAdmin && doc.status === 'PENDING';
  const canSubmit = (doc) => !isAdmin && (doc.status === 'DRAFT' || doc.status === 'REJECTED');
  const filters = STATUS_FILTERS.filter(([key]) => !isAdmin || key !== 'DRAFT');
  const [tab, setTab] = useState('docs'); // 'docs' = bài viết & tài liệu, 'ai' = đính chính AI
  const [flags, setFlags] = useState([]);
  const [chatFlag, setChatFlag] = useState(null);
  const matches = (value) => plainText(value).includes(plainText(query.trim()));
  const corrections = flags.filter((f) => f.add_to_rag && FLAG_BY_FILTER[reviewStatus].includes(f.status)
    && matches(`${f.rag_question} ${f.expert_reply}`));
  // Tài liệu đính chính đã gắn với một báo cáo thì hiện bằng thẻ đính chính, không lặp lại
  const linked = new Set(flags.map((f) => f.document_id).filter(Boolean));
  const inTab = (d) => (tab === 'docs' ? !isCorrection(d) : isCorrection(d) && !linked.has(d.id));
  const visible = docs.filter((d) => inTab(d) && matches(d.title));
  const docTotal = docs.filter((d) => !isCorrection(d)).length;
  const aiTotal = corrections.length + docs.filter((d) => isCorrection(d) && !linked.has(d.id)).length;
  const total = visible.length + (tab === 'ai' ? corrections.length : 0);
  const selectable = visible.filter(canReview);

  // Document preview modal state
  const [previewData, setPreviewData] = useState(null);
  const [previewCategory, setPreviewCategory] = useState('');
  const [loadingPreview, setLoadingPreview] = useState(false);

  const loadDocs = () => {
    api.pendingDocs(reviewStatus).then(data => {
      setDocs(data);
      setSelectedIds([]);
      const map = {};
      data.forEach(d => {
        if (d.category_id) map[d.id] = String(d.category_id);
      });
      setDocCategoryMap(map);
    }).catch((e) => setErr(e.message));
  };

  const loadCats = () => {
    api.docCategories().then(setCats).catch(() => setCats([]));
  };

  useEffect(() => {
    loadDocs();
    loadCats();
  }, [reviewStatus]);

  useEffect(() => {
    api.expertChatFlags('ALL').then((rows) => setFlags(rows || [])).catch((e) => setErr(e.message));
  }, []);

  function openFlag(flagId) {
    navigate(isAdmin ? '/admin/flagged-ai' : '/expert/chat-flags', { state: { flagId } });
  }

  function titleOf(id) {
    return docs.find((d) => d.id === id)?.title || (previewData?.id === id ? previewData.title : trAdmin("tài liệu"));
  }

  async function reviewSingle(id, status, catOverride = null, reason = null) {
    const title = titleOf(id);
    setErr(null);
    setMsg(null);
    try {
      const catId = catOverride !== null ? catOverride : (docCategoryMap[id] || null);
      await api.reviewDoc(id, status, catId ? Number(catId) : null, reason);
      if (previewData && previewData.id === id) {
        setPreviewData(null);
      }
      setMsg(status === 'APPROVED'
        ? trAdmin("Đã duyệt \"{0}\". Bài đã có trong Kho bài viết; Trợ lý AI dùng được sau khi hệ thống tạo xong vector RAG (có thể mất vài phút).", title)
        : trAdmin("Đã từ chối \"{0}\".", title));
      loadDocs();
      loadCats();
    } catch (e) {
      setErr(trAdmin("Không thể xử lý: {0}", e.message));
    }
  }

  async function handleBatchReview(status, reason = null) {
    if (selectedIds.length === 0) return;
    setBatchActioning(true);
    setErr(null);
    setMsg(null);
    try {
      await Promise.all(
        selectedIds.map(id =>
          api.reviewDoc(id, status, docCategoryMap[id] ? Number(docCategoryMap[id]) : null, reason)
        )
      );
      setMsg(trAdmin("Đã {0} thành công {1} tài liệu!", trAdmin(status === 'APPROVED' ? 'duyệt' : 'từ chối'), selectedIds.length));
      loadDocs();
      loadCats();
    } catch (e) {
      setErr(trAdmin("Lỗi thao tác hàng loạt: {0}", e.message));
    } finally {
      setBatchActioning(false);
    }
  }

  function startEdit(id) {
    navigate('/expert/review', { state: { editing: docs.find((d) => d.id === id) } });
  }

  async function submitForReview(id) {
    const title = titleOf(id);
    setErr(null);
    setMsg(null);
    try {
      await api.submitDoc(id);
      setPreviewData(null);
      setMsg(trAdmin("Đã gửi bài \"{0}\" vào hàng chờ duyệt.", title));
      loadDocs();
    } catch (e) {
      setErr(trAdmin("Không thể gửi duyệt: {0}", e.message));
    }
  }

  const toggleSelectAll = () => {
    setSelectedIds(selectedIds.length === selectable.length ? [] : selectable.map(d => d.id));
  };

  const toggleSelectOne = (id) => {
    setSelectedIds(prev =>
      prev.includes(id) ? prev.filter(i => i !== id) : [...prev, id]
    );
  };

  async function handlePreview(id) {
    setLoadingPreview(true);
    try {
      const res = await api.previewDoc(id);
      setPreviewData(res);
      setPreviewCategory(docCategoryMap[id] || (res.category_id ? String(res.category_id) : ''));
    } catch (e) {
      setErr(trAdmin("Không thể tải xem trước: {0}", e.message));
    } finally {
      setLoadingPreview(false);
    }
  }

  const categoryName = (id) => cats.find((c) => String(c.id) === String(id))?.name;

  function confirmReject() {
    const target = rejectTarget;
    const reason = rejectReason.trim();
    if (!target || !reason) return;
    setRejectTarget(null);
    setRejectReason('');
    if (target.ids.length === 1) reviewSingle(target.ids[0], 'REJECTED', null, reason);
    else handleBatchReview('REJECTED', reason);
  }

  async function confirmResetDocs() {
    setShowResetModal(false);
    setErr(null);
    setMsg(null);
    try {
      const res = await api.resetDocs();
      setMsg(res.message);
      loadDocs();
    } catch (e) {
      setErr(trAdmin("Không thể reset: {0}", e.message));
    }
  }

  return (
    <div className="relative space-y-6">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">{trAdmin(isAdmin ? "Duyệt & Biên tập tài liệu dinh dưỡng" : "Kho tài liệu")}</h1>
          <p className="mt-1 text-base text-ink-2">{trAdmin(isAdmin ? "Admin quyết định duyệt hoặc từ chối tài liệu trước khi hiển thị và index RAG." : "Tìm, lọc, xem trước, sửa và gửi duyệt các tài liệu đã tạo.")}</p>
        </div>
        {false && (
          <Btn variant="danger-subtle" size="md" onClick={() => setShowResetModal(true)} className="text-sm font-medium">
            <RotateCcw size={15} />{trAdmin("Reset danh sách để Demo")}</Btn>
        )}
      </header>

      {/* Thông báo kết quả thao tác */}
      {msg && <Alert tone="success">{msg}</Alert>}
      {err && <Alert tone="warning">{trAdmin(err)}</Alert>}

      <div role="tablist" className="grid grid-cols-2 gap-1 rounded-md bg-paper-2 p-1">
        {[['docs', 'Bài viết & tài liệu', docTotal], ['ai', 'Đính chính AI', aiTotal]].map(([key, label, count]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key}
            onClick={() => { setTab(key); setSelectedIds([]); if (key === 'ai') setReviewStatus('ALL'); }}
            className={`rounded-sm px-3 py-2.5 text-sm font-semibold ${tab === key ? 'bg-accent-strong text-white' : 'text-ink-2 hover:bg-paper-3'}`}>
            {trAdmin(label)} ({count})
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <label className="relative min-w-[14rem] flex-1">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
          <input type="search" value={query} onChange={(e) => { setQuery(e.target.value); setSelectedIds([]); }}
            aria-label={trAdmin(tab === 'ai' ? "Tìm theo câu hỏi hoặc nội dung đính chính" : "Tìm theo tên tài liệu")} placeholder={trAdmin(tab === 'ai' ? "Tìm theo câu hỏi hoặc nội dung đính chính" : "Tìm theo tên tài liệu")}
            className="w-full rounded-md border border-rule-2 bg-paper-2 py-2.5 pl-9 pr-3 text-sm text-ink" />
        </label>
        <Select aria-label={trAdmin("Trạng thái tài liệu")} value={reviewStatus} onChange={e => setReviewStatus(e.target.value)}>
          {filters.map(([key, label]) => <option key={key} value={key}>{trAdmin(label)}</option>)}
        </Select>
      </div>

      {/* Action Bar for Pending Documents & Batch Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-md bg-paper-2 p-4 shadow-hairline">
        <div className="flex items-center gap-4">
          {selectable.length > 0 && <button
            type="button"
            onClick={toggleSelectAll}
            className="flex items-center gap-2 text-sm font-semibold text-ink hover:text-accent-strong"
          >
            {selectedIds.length === selectable.length ? (
              <CheckSquare size={20} className="text-accent-strong" />
            ) : (
              <Square size={20} className="text-ink-2" />
            )}
            {selectedIds.length === selectable.length ? trAdmin("Bỏ chọn tất cả") : trAdmin("Chọn tất cả")}
          </button>}
          <span className="text-sm font-medium text-ink-2">{trAdmin("Số tài liệu:")} <strong className="text-base text-ink">{total}</strong>{selectedIds.length > 0 && trAdmin(" (Đã chọn {0})", selectedIds.length)}</span>
        </div>

        {isAdmin && selectedIds.length > 0 && (
          <div className="flex items-center gap-3">
            <Btn variant="primary" size="md" disabled={batchActioning} onClick={() => handleBatchReview('APPROVED')} className="text-sm font-semibold">
              <Check size={16} />{trAdmin("Duyệt chọn (")}{selectedIds.length})
            </Btn>
            <Btn variant="danger-subtle" size="md" disabled={batchActioning}
              onClick={() => setRejectTarget({ ids: selectedIds, label: trAdmin("{0} tài liệu đã chọn", selectedIds.length) })} className="text-sm font-semibold">
              <X size={16} />{trAdmin("Từ chối chọn (")}{selectedIds.length})
            </Btn>
          </div>
        )}
      </div>

      {total === 0 && (
        <Card className="p-10 text-center text-base text-muted">{trAdmin("Không có tài liệu nào trong mục này.")}</Card>
      )}

      {tab === 'ai' && corrections.map((f) => {
        const [label, tone] = FLAG_BADGE[f.status];
        return (
          <Card key={f.id} className="space-y-3 p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p className="min-w-0 text-base font-bold text-ink [overflow-wrap:anywhere]">{f.rag_question}</p>
              <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${tone}`}>{trAdmin(label)}</span>
            </div>
            <p className="line-clamp-3 whitespace-pre-wrap text-sm text-ink">{f.expert_reply}</p>
            {!!f.sources?.length && <p className="text-xs text-muted">{trAdmin("Nguồn:")} {f.sources.map((s) => s.title).join(' · ')}</p>}
            {f.status === 'RETURNED' && f.return_reason && (
              <p className="rounded-md bg-danger-soft p-3 text-sm text-danger">{trAdmin("Admin trả lại:")} {f.return_reason}</p>
            )}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Btn variant="subtle" size="md" onClick={() => setChatFlag(f)} className="text-sm font-medium">{trAdmin("Xem hội thoại gốc")}</Btn>
              {f.document_id && <Btn variant="subtle" size="md" onClick={() => handlePreview(f.document_id)} className="text-sm font-medium">
                <Eye size={15} />{trAdmin("Xem trước")}</Btn>}
              {isAdmin && f.status === 'SUBMITTED' && <Btn variant="primary" size="md" onClick={() => openFlag(f.id)} className="text-sm font-semibold">{trAdmin("Mở để duyệt")}</Btn>}
              {!isAdmin && f.status === 'RETURNED' && <Btn variant="primary" size="md" onClick={() => openFlag(f.id)} className="text-sm font-semibold">{trAdmin("Sửa và gửi lại")}</Btn>}
            </div>
          </Card>
        );
      })}

      {/* Danh sách tài liệu, mới nhất trước */}
      <div className="space-y-4">
        {visible.map((d) => {
          const isSelected = selectedIds.includes(d.id);
          const [statusLabel, statusClass] = STATUS_BADGE[d.status] || [d.status, 'bg-paper-3 text-ink-2'];
          const correction = d.source_name === 'Đính chính chuyên môn HealthyRoute' || d.source_name === 'Chuyên gia dinh dưỡng HealthyRoute (Đính chính hội thoại)';

          return (
            <Card key={d.id} className={`space-y-3 p-5 ${isSelected ? 'border-accent-strong/50 bg-accent-soft/10' : ''}`}>
              <div className="flex min-w-0 items-start gap-3">
                {canReview(d) && <button type="button" onClick={() => toggleSelectOne(d.id)} aria-pressed={isSelected}
                  aria-label={trAdmin("Chọn tài liệu")} className="mt-0.5 shrink-0 text-ink-2 hover:text-ink">
                  {isSelected ? <CheckSquare size={22} className="text-accent-strong" /> : <Square size={22} />}
                </button>}
                <button type="button" onClick={() => handlePreview(d.id)}
                  className="min-w-0 text-left text-base font-bold text-ink hover:text-accent-strong [overflow-wrap:anywhere]">
                  <PendingLocalizedTitle article={d} />
                </button>
              </div>

              <dl className="grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2">
                <Info label={trAdmin("Tác giả:")}>{d.author_name || trAdmin("Chưa rõ")}</Info>
                <Info label={trAdmin("Nguồn:")}>
                  {d.source_organization || sourceLabel(d.source_name) || trAdmin("Chưa rõ")}
                  {correction && <span className="ml-2 rounded-full bg-info-soft px-2 py-0.5 text-xs font-bold text-info">{trAdmin("Đính chính phản hồi AI")}</span>}
                </Info>
                <Info label={trAdmin("Số ký tự:")}>{(d.raw_text?.length || 0).toLocaleString(adminLocale)}</Info>
                <Info label={trAdmin("Ngày tạo:")}>{new Date(d.created_at).toLocaleDateString(adminLocale)}</Info>
                <Info label={trAdmin("Danh mục:")}>
                  {canReview(d) ? (
                    <select aria-label={trAdmin("Danh mục:")} value={docCategoryMap[d.id] || ''}
                      onChange={(e) => setDocCategoryMap(prev => ({ ...prev, [d.id]: e.target.value }))}
                      className="rounded border border-paper-3 bg-paper px-2 py-1 text-xs font-medium text-ink">
                      <option value="">{trAdmin("- Chưa phân loại -")}</option>
                      {cats.map(c => <option key={c.id} value={c.id}>{trAdmin(c.name)}</option>)}
                    </select>
                  ) : trAdmin(categoryName(d.category_id) || "- Chưa phân loại -")}
                </Info>
              </dl>

              <p className="text-sm">
                <span className="text-muted">{trAdmin("Trạng thái:")}</span>{' '}
                <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${statusClass}`}>{trAdmin(statusLabel)}</span>
              </p>
              {d.status === 'REJECTED' && d.reject_reason && (
                <p className="rounded-md bg-danger-soft p-3 text-sm text-danger">{trAdmin("Lý do từ chối:")} {d.reject_reason}</p>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <Btn variant="subtle" size="md" onClick={() => handlePreview(d.id)} disabled={loadingPreview} className="text-sm font-medium">
                  <Eye size={15} />{trAdmin("Xem trước")}</Btn>
                {canReview(d) && <>
                  <Btn variant="primary" size="md" onClick={() => reviewSingle(d.id, 'APPROVED')} className="text-sm font-semibold">
                    <Check size={15} />{trAdmin("Duyệt")}</Btn>
                  <Btn variant="danger-subtle" size="md" onClick={() => setRejectTarget({ ids: [d.id], label: `"${d.title}"` })} className="text-sm font-semibold">
                    <X size={15} />{trAdmin("Từ chối")}</Btn>
                </>}
                {canSubmit(d) && <>
                  <Btn variant="subtle" size="md" onClick={() => startEdit(d.id)} className="text-sm font-medium">
                    <PencilLine size={15} />{trAdmin("Sửa")}</Btn>
                  <Btn variant="primary" size="md" onClick={() => submitForReview(d.id)} className="text-sm font-semibold">
                    <Send size={15} />{trAdmin("Gửi duyệt")}</Btn>
                </>}
              </div>
            </Card>
          );
        })}
      </div>

      {/* Xem trước dạng bài báo như người đọc */}
      {previewData && (
        <Modal
          open={Boolean(previewData)}
          onClose={() => setPreviewData(null)}
          icon={<Eye size={22} />}
          title={trAdmin("Xem trước")}
          footer={
            <div className="flex w-full flex-wrap justify-between gap-3">
              <Btn variant="ghost" size="md" onClick={() => setPreviewData(null)} className="text-sm font-medium">{trAdmin("Đóng")}</Btn>
              <div className="flex gap-3">
                {canReview(previewData) && <>
                  <Btn variant="danger-subtle" size="md" onClick={() => setRejectTarget({ ids: [previewData.id], label: `"${previewData.title}"` })} className="text-sm font-semibold">
                    <X size={15} />{trAdmin("Từ chối")}</Btn>
                  <Btn variant="primary" size="md" onClick={() => reviewSingle(previewData.id, 'APPROVED', previewCategory || null)} className="text-sm font-semibold">
                    <Check size={15} />{trAdmin("Duyệt")}</Btn>
                </>}
                {canSubmit(previewData) && <>
                  <Btn variant="subtle" size="md" onClick={() => startEdit(previewData.id)} className="text-sm font-medium">
                    <PencilLine size={15} />{trAdmin("Sửa")}</Btn>
                  <Btn variant="primary" size="md" onClick={() => submitForReview(previewData.id)} className="text-sm font-semibold">
                    <Send size={15} />{trAdmin("Gửi duyệt")}</Btn>
                </>}
              </div>
            </div>
          }
        >
          <div className="max-h-[60vh] space-y-4 overflow-y-auto pr-1 text-base text-ink">
            {canReview(previewData) && (
              <label className="flex items-center gap-2 text-sm font-bold text-ink">{trAdmin("Danh mục:")}
                <select value={previewCategory}
                  onChange={(e) => {
                    setPreviewCategory(e.target.value);
                    setDocCategoryMap(prev => ({ ...prev, [previewData.id]: e.target.value }));
                  }}
                  className="rounded border border-paper-3 bg-paper px-3 py-1.5 text-sm font-medium text-ink">
                  <option value="">{trAdmin("- Chưa phân loại -")}</option>
                  {cats.map(c => <option key={c.id} value={c.id}>{trAdmin(c.name)}</option>)}
                </select>
              </label>
            )}
            <ArticlePreview article={previewData} categoryName={categoryName(previewCategory || previewData.category_id)} />
          </div>
        </Modal>
      )}

      <OriginalChatModal flag={chatFlag} onClose={() => setChatFlag(null)} trAdmin={trAdmin} />

      {/* Modal Reset */}
      <Modal
        open={showResetModal}
        onClose={() => setShowResetModal(false)}
        icon={<AlertTriangle size={22} />}
        tone="danger"
        title={trAdmin("Xóa vĩnh viễn toàn bộ tài liệu?")}
        footer={
          <>
            <Btn variant="ghost" size="md" onClick={() => setShowResetModal(false)} className="text-sm font-medium">{trAdmin("Hủy bỏ")}</Btn>
            <Btn variant="danger" size="md" onClick={confirmResetDocs} className="text-sm font-semibold">{trAdmin("Xóa vĩnh viễn")}</Btn>
          </>
        }
      >
        <div className="space-y-2 text-sm text-ink-2">
          <p>
            <span className="font-semibold text-danger">{trAdmin("Thao tác này không hoàn tác được.")}</span>{' '}{trAdmin("Toàn bộ tài liệu sẽ bị xóa, gồm cả bài đã duyệt đang hiện trong Kho bài viết, bài chờ duyệt, bài đã từ chối và mọi đoạn vector RAG. Trợ lý AI sẽ không còn tri thức để trích dẫn cho tới khi bạn đăng và duyệt lại bài viết.")}</p>
          <p>{trAdmin("Lịch sử chat của người dùng và kho few-shot được giữ nguyên.")}</p>
        </div>
      </Modal>

      <Modal
        open={rejectTarget !== null}
        onClose={() => { setRejectTarget(null); setRejectReason(''); }}
        icon={<X size={22} />}
        tone="danger"
        title={trAdmin("Từ chối tài liệu?")}
        footer={
          <>
            <Btn variant="ghost" size="md" onClick={() => setRejectTarget(null)} className="text-sm font-medium">{trAdmin("Quay lại")}</Btn>
            <Btn variant="danger" size="md" disabled={batchActioning || !rejectReason.trim()} onClick={confirmReject} className="text-sm font-semibold">{trAdmin("Từ chối")}</Btn>
          </>
        }
      >
        <p className="text-sm text-ink-2">
          {rejectTarget?.label}{" " + trAdmin("sẽ không được đưa vào Kho bài viết và RAG. Bạn có thể xem lại lý do trong bộ lọc Đã từ chối.")}</p>
        <label className="mt-3 block text-sm font-medium text-ink">{trAdmin("Lý do từ chối (bắt buộc)")}
          <textarea value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} maxLength={1000} rows={3}
            placeholder={trAdmin("Nhập lý do để người đăng biết và chỉnh sửa lại")}
            className="mt-1 w-full rounded-md border border-rule-2 bg-paper p-2 text-sm" />
        </label>
      </Modal>
    </div>
  );
}

function Info({ label, children }) {
  return <div className="flex flex-wrap items-center gap-1.5"><dt className="text-muted">{label}</dt><dd className="font-medium text-ink [overflow-wrap:anywhere]">{children}</dd></div>;
}

function PendingLocalizedTitle({ article }) {
  const { data, note } = useArticleTranslation(article, 'staff-title');
  return <span>{data?.title || article.title}{data && <small className="block text-xs font-normal text-muted">{article.title}</small>}{note && <small className="block text-xs font-normal text-muted">{note}</small>}</span>;
}
