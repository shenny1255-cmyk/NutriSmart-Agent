import { useEffect, useState } from 'react';
import {
  RotateCcw, AlertTriangle, Check, X, Upload, Eye, Layers,
  CheckSquare, Square, FileText, Tag
} from 'lucide-react';
import { api } from '../lib/api.js';
import { Btn, Field, Select, Alert, Card, Modal } from '../components/ui.jsx';

export default function ExpertReview() {
  const [docs, setDocs] = useState([]);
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
  // Chỉ Admin được reset (backend cũng chặn); Expert không thấy nút này.
  const isAdmin = (() => { try { return localStorage.getItem('role') === 'ADMIN'; } catch { return false; } })();

  // Document preview modal state
  const [previewData, setPreviewData] = useState(null);
  const [previewCategory, setPreviewCategory] = useState('');
  const [loadingPreview, setLoadingPreview] = useState(false);

  const loadDocs = () => {
    api.pendingDocs().then(data => {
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
  }, []);

  function titleOf(id) {
    return docs.find((d) => d.id === id)?.title || (previewData?.id === id ? previewData.title : 'tài liệu');
  }

  async function reviewSingle(id, status, catOverride = null) {
    const title = titleOf(id);
    setErr(null);
    setMsg(null);
    try {
      const catId = catOverride !== null ? catOverride : (docCategoryMap[id] || null);
      await api.reviewDoc(id, status, catId ? Number(catId) : null);
      if (previewData && previewData.id === id) {
        setPreviewData(null);
      }
      setMsg(status === 'APPROVED'
        ? `Đã duyệt "${title}". Bài đã có trong Kho bài viết; Trợ lý AI dùng được sau khi hệ thống tạo xong vector RAG (có thể mất vài phút).`
        : `Đã từ chối "${title}".`);
      loadDocs();
      loadCats();
    } catch (e) {
      setErr(`Không thể xử lý: ${e.message}`);
    }
  }

  async function handleBatchReview(status) {
    if (selectedIds.length === 0) return;
    setBatchActioning(true);
    setErr(null);
    setMsg(null);
    try {
      await Promise.all(
        selectedIds.map(id =>
          api.reviewDoc(id, status, docCategoryMap[id] ? Number(docCategoryMap[id]) : null)
        )
      );
      setMsg(`Đã ${status === 'APPROVED' ? 'duyệt' : 'từ chối'} thành công ${selectedIds.length} tài liệu!`);
      loadDocs();
      loadCats();
    } catch (e) {
      setErr(`Lỗi thao tác hàng loạt: ${e.message}`);
    } finally {
      setBatchActioning(false);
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
      setErr(`Không thể tải xem trước: ${e.message}`);
    } finally {
      setLoadingPreview(false);
    }
  }

  function confirmReject() {
    const target = rejectTarget;
    setRejectTarget(null);
    if (!target) return;
    if (target.ids.length === 1) reviewSingle(target.ids[0], 'REJECTED');
    else handleBatchReview('REJECTED');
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
      setErr(`Không thể reset: ${e.message}`);
    }
  }

  return (
    <div className="relative space-y-6">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">Duyệt & Biên tập tài liệu dinh dưỡng</h1>
          <p className="mt-1 text-base text-ink-2">
            Tự soạn bài viết hoặc tải tài liệu có nguồn gốc rõ ràng (.txt, .md, .pdf), xem trước Semantic Chunks và duyệt vào Kho bài viết & RAG.
          </p>
        </div>
        {isAdmin && (
          <Btn variant="danger-subtle" size="md" onClick={() => setShowResetModal(true)} className="text-sm font-medium">
            <RotateCcw size={15} />
            Reset danh sách để Demo
          </Btn>
        )}
      </header>

      {/* Tabs navigation */}
      <Card className="p-2 shadow-sm">
        <div className="flex flex-wrap items-center gap-2 border-b border-paper-3 pb-2 text-base font-semibold">
          <button
            onClick={() => { setActiveTab('compose'); setErr(null); setMsg(null); }}
            className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold transition-all ${
              activeTab === 'compose'
                ? 'rounded-md bg-accent-strong text-white shadow-sm'
                : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
            }`}
          >
            <FileText size={15} />
            Tự soạn bài báo
          </button>

          <span className="text-paper-3 select-none font-light">|</span>

          <button
            onClick={() => { setActiveTab('upload'); setErr(null); setMsg(null); }}
            className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold transition-all ${
              activeTab === 'upload'
                ? 'rounded-md bg-accent-strong text-white shadow-sm'
                : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
            }`}
          >
            <Upload size={15} />
            Upload file (.txt, .md, .pdf)
          </button>
        </div>

        {/* Nội dung bên trong Tab */}
        <div className="p-4">
          <UploadTaiLieu
            mode={activeTab}
            onDone={(m) => { setMsg(m); setErr(null); loadDocs(); loadCats(); }}
            onError={(m) => { setErr(m); setMsg(null); }}
          />

          {/* Contextual feedback message */}
          {msg && <div className="mt-4"><Alert tone="success">{msg}</Alert></div>}
          {err && <div className="mt-4"><Alert tone="warning">{err}</Alert></div>}
        </div>
      </Card>

      {/* Action Bar for Pending Documents & Batch Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-md bg-paper-2 p-4 shadow-hairline">
        <div className="flex items-center gap-4">
          <button
            onClick={toggleSelectAll}
            className="flex items-center gap-2 text-sm font-semibold text-ink hover:text-accent-strong"
          >
            {selectedIds.length > 0 && selectedIds.length === docs.length ? (
              <CheckSquare size={20} className="text-accent-strong" />
            ) : (
              <Square size={20} className="text-ink-2" />
            )}
            {selectedIds.length === docs.length && docs.length > 0 ? 'Bỏ chọn tất cả' : 'Chọn tất cả'}
          </button>
          <span className="text-sm font-medium text-ink-2">
            Đang chờ duyệt: <strong className="text-ink text-base">{docs.length}</strong> bài
            {selectedIds.length > 0 && ` (Đã chọn ${selectedIds.length})`}
          </span>
        </div>

        {selectedIds.length > 0 && (
          <div className="flex items-center gap-3">
            <Btn
              variant="primary"
              size="md"
              disabled={batchActioning}
              onClick={() => handleBatchReview('APPROVED')}
              className="text-sm font-semibold"
            >
              <Check size={16} />
              Duyệt chọn ({selectedIds.length})
            </Btn>
            <Btn
              variant="danger-subtle"
              size="md"
              disabled={batchActioning}
              onClick={() => setRejectTarget({ ids: selectedIds, label: `${selectedIds.length} tài liệu đã chọn` })}
              className="text-sm font-semibold"
            >
              <X size={16} />
              Từ chối chọn ({selectedIds.length})
            </Btn>
          </div>
        )}
      </div>

      {docs.length === 0 && (
        <Card className="p-10 text-center text-base text-muted">
          Không có tài liệu nào đang chờ duyệt. Hãy bấm nút cào hoặc tải file ở trên để thêm bài viết mới.
        </Card>
      )}

      {/* Danh sách bài chờ duyệt */}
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
                <button
                  type="button"
                  onClick={() => toggleSelectOne(d.id)}
                  className="mt-1 shrink-0 text-ink-2 hover:text-ink"
                >
                  {isSelected ? (
                    <CheckSquare size={22} className="text-accent-strong" />
                  ) : (
                    <Square size={22} />
                  )}
                </button>
                <div className="min-w-0">
                  <p
                    className="cursor-pointer text-base font-bold text-ink hover:text-accent-strong [overflow-wrap:anywhere]"
                    onClick={() => handlePreview(d.id)}
                  >
                    {d.title}
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-ink-2">
                    <span className="font-semibold text-ink">{d.source_name || 'Nguồn web'}</span>
                    {d.source_url && (
                      <>
                        <span>·</span>
                        <a
                          href={d.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-sm font-medium text-accent-strong underline decoration-accent/40 underline-offset-2 hover:decoration-accent"
                        >
                          xem nguồn gốc
                        </a>
                      </>
                    )}
                    <span>·</span>
                    <span className="rounded bg-paper-3 px-2 py-0.5 font-mono text-xs font-semibold text-ink">
                      {(textLen / 1000).toFixed(1)}k ký tự
                    </span>
                    <span className="rounded bg-accent-soft/60 px-2 py-0.5 font-mono text-xs font-semibold text-accent-strong">
                      ~{estChunks} chunks RAG
                    </span>
                    <span>·</span>
                    <div className="flex items-center gap-1.5">
                      <Tag size={13} className="text-ink-2" />
                      <span className="text-xs font-semibold text-ink">Danh mục:</span>
                      <select
                        value={docCategoryMap[d.id] || ''}
                        onChange={(e) => setDocCategoryMap(prev => ({ ...prev, [d.id]: e.target.value }))}
                        className="rounded border border-paper-3 bg-paper px-2 py-1 text-xs font-medium text-ink focus:border-accent-strong focus:outline-none"
                      >
                        <option value="">- Chưa phân loại -</option>
                        {cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                      </select>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2.5">
                <Btn variant="subtle" size="md" onClick={() => handlePreview(d.id)} disabled={loadingPreview} className="text-sm font-medium">
                  <Eye size={15} />
                  Xem trước & Chunks
                </Btn>
                <Btn
                  variant="primary"
                  size="md"
                  onClick={() => reviewSingle(d.id, 'APPROVED')}
                  className="text-sm font-semibold"
                >
                  <Check size={15} />
                  Duyệt
                </Btn>
                <Btn
                  variant="danger-subtle"
                  size="md"
                  onClick={() => setRejectTarget({ ids: [d.id], label: `"${d.title}"` })}
                  className="text-sm font-semibold"
                >
                  <X size={15} />
                  Từ chối
                </Btn>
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
          title={`Xem trước: ${previewData.title}`}
          footer={
            <div className="flex w-full justify-between gap-3">
              <Btn variant="ghost" size="md" onClick={() => setPreviewData(null)} className="text-sm font-medium">
                Đóng
              </Btn>
              <div className="flex gap-3">
                <Btn
                  variant="danger-subtle"
                  size="md"
                  onClick={() => setRejectTarget({ ids: [previewData.id], label: `"${previewData.title}"` })}
                  className="text-sm font-semibold"
                >
                  <X size={15} />
                  Từ chối
                </Btn>
                <Btn
                  variant="primary"
                  size="md"
                  onClick={() => reviewSingle(previewData.id, 'APPROVED', previewCategory || null)}
                  className="text-sm font-semibold"
                >
                  <Check size={15} />
                  Duyệt vào RAG Index
                </Btn>
              </div>
            </div>
          }
        >
          <div className="max-h-[60vh] space-y-5 overflow-y-auto pr-1 text-base text-ink">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-paper-3 pb-3">
              <div>
                <span className="font-bold text-ink">Nguồn: </span>
                <span className="text-ink-2">{previewData.source_name || 'Không rõ'} ({previewData.source_url})</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold text-ink">Danh mục:</span>
                <select
                  value={previewCategory}
                  onChange={(e) => {
                    setPreviewCategory(e.target.value);
                    if (previewData) {
                      setDocCategoryMap(prev => ({ ...prev, [previewData.id]: e.target.value }));
                    }
                  }}
                  className="rounded border border-paper-3 bg-paper px-3 py-1.5 text-sm font-medium text-ink focus:border-accent-strong focus:outline-none"
                >
                  <option value="">- Chưa phân loại -</option>
                  {cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
            </div>

            <div>
              <h4 className="mb-2 font-bold text-ink">Văn bản bóc tách thô (Raw Text):</h4>
              <div className="max-h-48 overflow-y-auto rounded bg-paper-2 p-4 font-mono text-sm text-ink-2 shadow-inner">
                {previewData.raw_text}
              </div>
            </div>

            <div>
              <h4 className="mb-3 font-bold text-ink">
                Phân đoạn Ngữ nghĩa RAG ({previewData.estimated_chunks?.length || 0} chunks):
              </h4>
              <div className="space-y-3">
                {previewData.estimated_chunks?.map((chunk, idx) => (
                  <div key={idx} className="rounded border border-accent-soft bg-paper p-4 text-sm shadow-hairline">
                    <div className="mb-2 flex justify-between font-bold text-accent-strong">
                      <span>Chunk #{chunk.chunk_index + 1}</span>
                      <span>{chunk.token_count} từ (tokens)</span>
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
        title="Xóa vĩnh viễn toàn bộ tài liệu?"
        footer={
          <>
            <Btn variant="ghost" size="md" onClick={() => setShowResetModal(false)} className="text-sm font-medium">
              Hủy bỏ
            </Btn>
            <Btn variant="danger" size="md" onClick={confirmResetDocs} className="text-sm font-semibold">
              Xóa vĩnh viễn
            </Btn>
          </>
        }
      >
        <div className="space-y-2 text-sm text-ink-2">
          <p>
            <span className="font-semibold text-danger">Thao tác này không hoàn tác được.</span>{' '}
            Toàn bộ tài liệu sẽ bị xóa, gồm cả bài đã duyệt đang hiện trong Kho bài viết, bài chờ duyệt, bài đã
            từ chối và mọi đoạn vector RAG. Trợ lý AI sẽ không còn tri thức để trích dẫn cho tới khi bạn cào và duyệt lại.
          </p>
          <p>Lịch sử chat của người dùng và kho few-shot được giữ nguyên.</p>
        </div>
      </Modal>

      <Modal
        open={rejectTarget !== null}
        onClose={() => setRejectTarget(null)}
        icon={<X size={22} />}
        tone="danger"
        title="Từ chối tài liệu?"
        footer={
          <>
            <Btn variant="ghost" size="md" onClick={() => setRejectTarget(null)} className="text-sm font-medium">
              Quay lại
            </Btn>
            <Btn variant="danger" size="md" disabled={batchActioning} onClick={confirmReject} className="text-sm font-semibold">
              Từ chối
            </Btn>
          </>
        }
      >
        <p className="text-sm text-ink-2">
          {rejectTarget?.label} sẽ không được đưa vào Kho bài viết và RAG. Trang này chưa có mục xem lại bài đã từ
          chối, và đường dẫn đã từ chối sẽ không cào lại được.
        </p>
      </Modal>
    </div>
  );
}

function UploadTaiLieu({ mode, onDone, onError }) {
  const [title, setTitle] = useState('');
  const [sourceName, setSourceName] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [rawText, setRawText] = useState('');
  const [file, setFile] = useState(null);
  const [cats, setCats] = useState([]);
  const [dangTai, setDangTai] = useState(false);

  useEffect(() => { api.docCategories().then(setCats).catch(() => setCats([])); }, []);

  const isUpload = mode === 'upload';
  const canSubmit = !dangTai && title.trim().length >= 2 && sourceName.trim().length >= 2 && (isUpload ? Boolean(file) : Boolean(rawText.trim()));

  async function submit(e) {
    e.preventDefault();
    setDangTai(true);
    try {
      const doc = await api.uploadDoc({
        title: title.trim(),
        source_name: sourceName.trim(),
        category_id: categoryId || undefined,
        raw_text: !isUpload ? rawText.trim() : undefined,
        file: isUpload ? (file || undefined) : undefined,
      });
      setTitle(''); setSourceName(''); setRawText(''); setFile(null); setCategoryId('');
      e.target.reset();
      onDone(`Đã lưu bài viết "${doc.title}" (Nguồn: ${doc.source_name}). Tài liệu đang chờ duyệt.`);
    } catch (err) {
      onError(`Không thể lưu bài viết: ${err.message}`);
    } finally {
      setDangTai(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm font-medium text-ink-2">
        {isUpload
          ? 'Tải lên tệp văn bản (.txt, .md, .pdf tối đa 10MB) và khai báo nguồn phát hành gốc.'
          : 'Tự soạn hoặc dán nội dung bài viết dinh dưỡng cùng tên cơ quan/tài liệu phát hành gốc.'}
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Field
          required
          placeholder="Tiêu đề bài báo *"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="w-full text-sm"
        />
        <Field
          required
          placeholder="Nguồn phát hành * (vd: Viện Dinh Dưỡng Quốc Gia)"
          value={sourceName}
          onChange={(e) => setSourceName(e.target.value)}
          className="w-full text-sm"
        />
        <Select value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className="w-full text-sm">
          <option value="">- Chưa phân loại -</option>
          {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      </div>

      {isUpload ? (
        <div>
          <input
            type="file"
            accept=".txt,.md,.pdf"
            required
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="w-full min-h-10 rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink-2 shadow-hairline file:mr-3 file:rounded-sm file:border-0 file:bg-accent-soft file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-accent-strong"
          />
        </div>
      ) : (
        <textarea
          rows={6}
          required
          placeholder="Nhập hoặc dán toàn văn nội dung bài viết (hỗ trợ định dạng Markdown, tối thiểu 100 ký tự)…"
          value={rawText}
          onChange={(e) => setRawText(e.target.value)}
          className="w-full rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink shadow-hairline placeholder:text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        />
      )}

      <Btn type="submit" variant="primary" size="md" disabled={!canSubmit} className="text-sm font-semibold">
        {isUpload ? <Upload size={15} /> : <FileText size={15} />}
        {dangTai ? 'Đang lưu bài viết…' : isUpload ? 'Tải lên & Chờ duyệt' : 'Lưu bài viết & Chờ duyệt'}
      </Btn>
    </form>
  );
}
