import { useArticleTranslation } from '../lib/useArticleTranslation.js';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { useEffect, useRef, useState } from 'react';
import {
  RotateCcw, AlertTriangle, Check, X, Upload, Eye, Layers,
  CheckSquare, Square, FileText, Tag, PencilLine, Send
} from 'lucide-react';
import { api } from '../lib/api.js';
import { Btn, Select, Alert, Card, Modal } from '../components/ui.jsx';
import ArticleComposer from '../components/ArticleComposer.jsx';

export default function ExpertReview() {
  const { trAdmin } = useAdminTranslation();
  const [docs, setDocs] = useState([]);
  const [reviewStatus, setReviewStatus] = useState('PENDING');
  const [cats, setCats] = useState([]);
  const [docCategoryMap, setDocCategoryMap] = useState({});
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(null);
  const [activeTab, setActiveTab] = useState('compose'); // 'compose' | 'upload'

  // Batch selection state
  const [selectedIds, setSelectedIds] = useState([]);
  const [batchActioning, setBatchActioning] = useState(false);

  const [showResetModal, setShowResetModal] = useState(false);
  // Tài liệu đang chờ xác nhận từ chối: { ids: [...], label }
  const [rejectTarget, setRejectTarget] = useState(null);
  const [rejectReason, setRejectReason] = useState('');
  // Chỉ Admin được reset (backend cũng chặn); Expert không thấy nút này.
  const isAdmin = (() => { try { return localStorage.getItem('role') === 'ADMIN'; } catch { return false; } })();

  // Chỉ Admin duyệt cuối bài đã gửi; Expert sửa và gửi duyệt bản nháp hoặc bài bị từ chối.
  const canReview = isAdmin && reviewStatus === 'PENDING';
  const canSubmit = !isAdmin && (reviewStatus === 'DRAFT' || reviewStatus === 'REJECTED');
  const [editingDoc, setEditingDoc] = useState(null);
  const composerRef = useRef(null);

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

  function showList(status) {
    if (status && status !== reviewStatus) setReviewStatus(status);
    else loadDocs();
  }

  function startEdit(id) {
    setEditingDoc(docs.find((d) => d.id === id) || null);
    setPreviewData(null);
    setActiveTab('compose');
    setErr(null);
    setMsg(null);
    requestAnimationFrame(() => composerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  async function submitForReview(id) {
    const title = titleOf(id);
    setErr(null);
    setMsg(null);
    try {
      await api.submitDoc(id);
      setPreviewData(null);
      if (editingDoc?.id === id) setEditingDoc(null);
      setMsg(trAdmin("Đã gửi bài \"{0}\" vào hàng chờ duyệt.", title));
      showList('PENDING');
    } catch (e) {
      setErr(trAdmin("Không thể gửi duyệt: {0}", e.message));
    }
  }

  const toggleSelectAll = () => {
    if (selectedIds.length === docs.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(docs.map(d => d.id));
    }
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
          <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">{trAdmin("Duyệt & Biên tập tài liệu dinh dưỡng")}</h1>
          <p className="mt-1 text-base text-ink-2">{trAdmin(isAdmin ? "Admin quyết định duyệt hoặc từ chối tài liệu trước khi hiển thị và index RAG." : "Soạn hoặc tải tài liệu có nguồn rõ ràng, kiểm tra lại rồi bấm Gửi duyệt. Admin là người duyệt cuối.")}</p>
        </div>
        {false && (
          <Btn variant="danger-subtle" size="md" onClick={() => setShowResetModal(true)} className="text-sm font-medium">
            <RotateCcw size={15} />{trAdmin("Reset danh sách để Demo")}</Btn>
        )}
      </header>

      {/* Tabs navigation */}
      {!isAdmin && <div ref={composerRef}><Card className="p-2 shadow-sm">
        <div className="flex flex-wrap items-center gap-2 border-b border-paper-3 pb-2 text-base font-semibold">
          <button
            onClick={() => { setActiveTab('compose'); setEditingDoc(null); setErr(null); setMsg(null); }}
            className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold transition-all ${
              activeTab === 'compose'
                ? 'rounded-md bg-accent-strong text-white shadow-sm'
                : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
            }`}
          >
            <FileText size={15} />{trAdmin("Tự viết bài")}</button>

          <span className="text-paper-3 select-none font-light">|</span>

          <button
            onClick={() => { setActiveTab('upload'); setEditingDoc(null); setErr(null); setMsg(null); }}
            className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold transition-all ${
              activeTab === 'upload'
                ? 'rounded-md bg-accent-strong text-white shadow-sm'
                : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
            }`}
          >
            <Upload size={15} />{trAdmin("Tải file PDF / Word / TXT / MD")}</button>
        </div>

        {/* Nội dung bên trong Tab */}
        <div className="p-4">
          <ArticleComposer
            key={editingDoc ? `edit-${editingDoc.id}` : activeTab}
            mode={editingDoc ? 'compose' : activeTab}
            editing={editingDoc}
            onCancel={() => setEditingDoc(null)}
            onDone={(m, status) => { setMsg(m); setErr(null); setEditingDoc(null); showList(status); loadCats(); }}
            onError={(m) => { setErr(m); setMsg(null); }}
          />
        </div>
      </Card></div>}
      {/* Thông báo kết quả thao tác */}
      {msg && <Alert tone="success">{msg}</Alert>}
      {err && <Alert tone="warning">{trAdmin(err)}</Alert>}
      <Select aria-label={trAdmin("Trạng thái tài liệu")} value={reviewStatus} onChange={e => setReviewStatus(e.target.value)}>
        {!isAdmin && <option value="DRAFT">{trAdmin("Bản nháp")}</option>}
        <option value="PENDING">{trAdmin("Chờ Admin duyệt")}</option>
        <option value="REJECTED">{trAdmin("Đã từ chối")}</option>
        <option value="APPROVED">{trAdmin("Đã duyệt")}</option>
      </Select>

      {/* Action Bar for Pending Documents & Batch Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-md bg-paper-2 p-4 shadow-hairline">
        <div className="flex items-center gap-4">
          {canReview && <button
            onClick={toggleSelectAll}
            className="flex items-center gap-2 text-sm font-semibold text-ink hover:text-accent-strong"
          >
            {selectedIds.length > 0 && selectedIds.length === docs.length ? (
              <CheckSquare size={20} className="text-accent-strong" />
            ) : (
              <Square size={20} className="text-ink-2" />
            )}
            {selectedIds.length === docs.length && docs.length > 0 ? trAdmin("Bỏ chọn tất cả") : trAdmin("Chọn tất cả")}
          </button>}
          <span className="text-sm font-medium text-ink-2">{"" + trAdmin(reviewStatus === "DRAFT" ? "Bản nháp:" : reviewStatus === "REJECTED" ? "Đã từ chối:" : reviewStatus === "APPROVED" ? "Đã duyệt:" : "Đang chờ duyệt:") + " "}<strong className="text-ink text-base">{docs.length}</strong>{" " + trAdmin("bài")}{selectedIds.length > 0 && trAdmin(" (Đã chọn {0})", selectedIds.length)}
          </span>
        </div>

        {canReview && selectedIds.length > 0 && (
          <div className="flex items-center gap-3">
            <Btn
              variant="primary"
              size="md"
              disabled={batchActioning}
              onClick={() => handleBatchReview('APPROVED')}
              className="text-sm font-semibold"
            >
              <Check size={16} />{trAdmin("Duyệt chọn (")}{selectedIds.length})
            </Btn>
            <Btn
              variant="danger-subtle"
              size="md"
              disabled={batchActioning}
              onClick={() => setRejectTarget({ ids: selectedIds, label: trAdmin("{0} tài liệu đã chọn", selectedIds.length) })}
              className="text-sm font-semibold"
            >
              <X size={16} />{trAdmin("Từ chối chọn (")}{selectedIds.length})
            </Btn>
          </div>
        )}
      </div>

      {docs.length === 0 && (
        <Card className="p-10 text-center text-base text-muted">{trAdmin("Không có tài liệu nào trong mục này.")}</Card>
      )}

      {/* Danh sách bài theo trạng thái */}
      <div className="space-y-4">
        {docs.map((d) => {
          const isSelected = selectedIds.includes(d.id);
          const textLen = d.raw_text ? d.raw_text.length : 0;
          const estChunks = Math.ceil(textLen / 800) || 1;

          return (
            <Card
              key={d.id}
              className={`flex flex-wrap items-center justify-between gap-4 p-5 transition-all duration-short ease-out hover:-translate-y-0.5 hover:shadow-card ${
                isSelected ? 'border-accent-strong/50 bg-accent-soft/10' : ''
              }`}
            >
              <div className="flex min-w-0 items-start gap-4">
                {canReview && <button
                  type="button"
                  onClick={() => toggleSelectOne(d.id)}
                  className="mt-1 shrink-0 text-ink-2 hover:text-ink"
                >
                  {isSelected ? (
                    <CheckSquare size={22} className="text-accent-strong" />
                  ) : (
                    <Square size={22} />
                  )}
                </button>}
                <div className="min-w-0">
                  <p
                    className="cursor-pointer text-base font-bold text-ink hover:text-accent-strong [overflow-wrap:anywhere]"
                    onClick={() => handlePreview(d.id)}
                  >
                    <PendingLocalizedTitle article={d} />
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-ink-2">
                    <span className="font-semibold text-ink">{d.source_name || trAdmin("Nguồn web")}</span>
                    {(d.source_name === 'Đính chính chuyên môn HealthyRoute' || d.source_name === 'Chuyên gia dinh dưỡng HealthyRoute (Đính chính hội thoại)') && (
                      <span className="rounded-full bg-info-soft px-2.5 py-0.5 text-xs font-bold text-info">
                        {trAdmin("Đính chính phản hồi AI")}
                      </span>
                    )}
                    {d.source_url && (
                      <>
                        <span>·</span>
                        <a
                          href={d.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-sm font-medium text-accent-strong underline decoration-accent/40 underline-offset-2 hover:decoration-accent"
                        >{trAdmin("xem nguồn gốc")}</a>
                      </>
                    )}
                    <span>·</span>
                    <span className="rounded bg-paper-3 px-2 py-0.5 font-mono text-xs font-semibold text-ink">
                      {(textLen / 1000).toFixed(1)}{trAdmin("k ký tự")}</span>
                    <span className="rounded bg-accent-soft/60 px-2 py-0.5 font-mono text-xs font-semibold text-accent-strong">
                      ~{estChunks} chunks RAG
                    </span>
                    <span>·</span>
                    <div className="flex items-center gap-1.5">
                      <Tag size={13} className="text-ink-2" />
                      <span className="text-xs font-semibold text-ink">{trAdmin("Danh mục:")}</span>
                      <select
                        value={docCategoryMap[d.id] || ''}
                        disabled={!canReview}
                        onChange={(e) => setDocCategoryMap(prev => ({ ...prev, [d.id]: e.target.value }))}
                        className="rounded border border-paper-3 bg-paper px-2 py-1 text-xs font-medium text-ink focus:border-accent-strong focus:outline-none"
                      >
                        <option value="">{trAdmin("- Chưa phân loại -")}</option>
                        {cats.map(c => <option key={c.id} value={c.id}>{trAdmin(c.name)}</option>)}
                      </select>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2.5">
                <Btn variant="subtle" size="md" onClick={() => handlePreview(d.id)} disabled={loadingPreview} className="text-sm font-medium">
                  <Eye size={15} />{trAdmin("Xem trước & Chunks")}</Btn>
                {d.reject_reason && <p className="text-sm text-danger">{trAdmin("Lý do từ chối:")} {d.reject_reason}</p>}
                {canReview && <>
                  <Btn variant="primary" size="md" onClick={() => reviewSingle(d.id, 'APPROVED')} className="text-sm font-semibold">
                    <Check size={15} />{trAdmin("Duyệt")}</Btn>
                  <Btn variant="danger-subtle" size="md" onClick={() => setRejectTarget({ ids: [d.id], label: `"${d.title}"` })} className="text-sm font-semibold">
                    <X size={15} />{trAdmin("Từ chối")}</Btn>
                </>}
                {canSubmit && <>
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

      {/* Modal Xem trước Văn bản bóc tách & Chunks RAG */}
      {previewData && (
        <Modal
          open={Boolean(previewData)}
          onClose={() => setPreviewData(null)}
          icon={<Layers size={22} />}
          title={trAdmin("Xem trước: {0}", previewData.title)}
          footer={
            <div className="flex w-full justify-between gap-3">
              <Btn variant="ghost" size="md" onClick={() => setPreviewData(null)} className="text-sm font-medium">{trAdmin("Đóng")}</Btn>
              <div className="flex gap-3">
                {canReview && <>
                  <Btn variant="danger-subtle" size="md" onClick={() => setRejectTarget({ ids: [previewData.id], label: `"${previewData.title}"` })} className="text-sm font-semibold">
                    <X size={15} />{trAdmin("Từ chối")}</Btn>
                  <Btn variant="primary" size="md" onClick={() => reviewSingle(previewData.id, 'APPROVED', previewCategory || null)} className="text-sm font-semibold">
                    <Check size={15} />{trAdmin("Duyệt vào RAG Index")}</Btn>
                </>}
                {canSubmit && <>
                  <Btn variant="subtle" size="md" onClick={() => startEdit(previewData.id)} className="text-sm font-medium">
                    <PencilLine size={15} />{trAdmin("Sửa")}</Btn>
                  <Btn variant="primary" size="md" onClick={() => submitForReview(previewData.id)} className="text-sm font-semibold">
                    <Send size={15} />{trAdmin("Gửi duyệt")}</Btn>
                </>}
              </div>
            </div>
          }
        >
          <div className="max-h-[60vh] space-y-5 overflow-y-auto pr-1 text-base text-ink">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-paper-3 pb-3">
              <div>
                <span className="font-bold text-ink">{"" + trAdmin("Nguồn:") + " "}</span>
                <span className="text-ink-2">{previewData.source_name || trAdmin("Không rõ")}{previewData.source_url ? ` (${previewData.source_url})` : ''}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold text-ink">{trAdmin("Danh mục:")}</span>
                <select
                  value={previewCategory}
                  disabled={!canReview}
                  onChange={(e) => {
                    setPreviewCategory(e.target.value);
                    if (previewData) {
                      setDocCategoryMap(prev => ({ ...prev, [previewData.id]: e.target.value }));
                    }
                  }}
                  className="rounded border border-paper-3 bg-paper px-3 py-1.5 text-sm font-medium text-ink focus:border-accent-strong focus:outline-none"
                >
                  <option value="">{trAdmin("- Chưa phân loại -")}</option>
                  {cats.map(c => <option key={c.id} value={c.id}>{trAdmin(c.name)}</option>)}
                </select>
              </div>
            </div>

            <div>
              <h4 className="mb-2 font-bold text-ink">{trAdmin("Văn bản bóc tách thô (Raw Text):")}</h4>
              <div className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded bg-paper-2 p-4 font-mono text-sm leading-relaxed text-ink-2 shadow-inner">
                {previewData.raw_text}
              </div>
            </div>

            <div>
              <h4 className="mb-3 font-bold text-ink">{trAdmin("Phân đoạn Ngữ nghĩa RAG (")}{previewData.estimated_chunks?.length || 0} chunks):
              </h4>
              <div className="space-y-3">
                {previewData.estimated_chunks?.map((chunk, idx) => (
                  <div key={idx} className="rounded border border-accent-soft bg-paper p-4 text-sm shadow-hairline">
                    <div className="mb-2 flex justify-between font-bold text-accent-strong">
                      <span>Chunk #{chunk.chunk_index + 1}</span>
                      <span>{chunk.token_count}{" " + trAdmin("từ (tokens)")}</span>
                    </div>
                    <p className="whitespace-pre-wrap text-ink-2">{chunk.content}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Modal>
      )}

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

function PendingLocalizedTitle({ article }) {
  const { data, note } = useArticleTranslation(article, 'staff-title');
  return <span>{data?.title || article.title}{data && <small className="block text-xs font-normal text-muted">{article.title}</small>}{note && <small className="block text-xs font-normal text-muted">{note}</small>}</span>;
}
