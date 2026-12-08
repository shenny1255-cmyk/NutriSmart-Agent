import { useAdminTranslation } from '../lib/adminTranslations.js';
// Đăng bài mới: tải file PDF/Word/TXT/Markdown (tách chữ, tiêu đề mục, ảnh để soạn tiếp) hoặc tự viết bài.
// Không nhận link và không lấy bài từ trang web khác. Có ảnh bìa, tóm tắt, nguồn ảnh,
// tab "Xem như người đọc" và bảng kiểm tra trước khi gửi duyệt.
import { useEffect, useRef, useState } from 'react';
import {
  Bold, Eye, FileUp, Heading2, Heading3, ImagePlus, Link2Off, List, PencilLine, Quote, Save, Send, X,
} from 'lucide-react';
import { api, mediaUrl } from '../lib/api.js';
import { Btn, Field, Select } from './ui.jsx';
import ArticleBody, { CategoryCover, parseArticle } from './ArticleBody.jsx';

const SUMMARY_MAX = 300;
const MIN_CONTENT = 100;
const IMG_IN_TEXT = /!\[([^\]]*)\]\(([^)\s]+)\)/g;

function Check({ level, title, text }) {
  const look = {
    ok: ['bg-paper-3', 'bg-accent-strong', '✓', 'text-ink'],
    warn: ['bg-warning-soft', 'bg-warning-strong', '!', 'text-warning-strong'],
    err: ['bg-danger-soft', 'bg-danger', '×', 'text-danger'],
  }[level];
  return (
    <li className={`flex gap-2.5 rounded-sm px-3 py-2.5 ${look[0]}`}>
      <span aria-hidden="true" className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-extrabold text-white ${look[1]}`}>{look[2]}</span>
      <span className="min-w-0">
        <span className={`block text-sm font-semibold ${look[3]}`}>{title}</span>
        <span className="block text-xs leading-snug text-ink-2">{text}</span>
      </span>
    </li>
  );
}

// editing: bản nháp hoặc bài bị từ chối đang được sửa (null khi viết bài mới)
export default function ArticleComposer({ mode, editing = null, onCancel, onDone, onError }) {
  const { trAdmin } = useAdminTranslation();
  const isFile = mode === 'upload';
  const [title, setTitle] = useState(editing?.title || '');
  const [sourceUrl, setSourceUrl] = useState(editing?.source_url || '');
  const [sourceName, setSourceName] = useState(editing?.source_name || '');
  const [categoryId, setCategoryId] = useState(editing?.category_id ? String(editing.category_id) : '');
  const [summary, setSummary] = useState(editing?.summary || '');
  const [credit, setCredit] = useState(editing?.image_credit || '');
  const [content, setContent] = useState(editing?.raw_text || '');
  const [coverUrl, setCoverUrl] = useState(editing?.cover_image_url || '');
  const [fileInfo, setFileInfo] = useState(null);   // { name, images }
  const [cats, setCats] = useState([]);
  const [tab, setTab] = useState('edit');
  const [busy, setBusy] = useState(null);           // 'extract' | 'image' | 'cover' | 'save' | 'draft'
  const editorRef = useRef(null);
  const inlineImageRef = useRef(null);

  useEffect(() => { api.docCategories().then(setCats).catch(() => setCats([])); }, []);

  const categoryName = cats.find((c) => String(c.id) === String(categoryId))?.name;
  const parsed = parseArticle(content);
  const imagesInText = [...content.matchAll(IMG_IN_TEXT)];
  const noCaption = imagesInText.filter((m) => !m[1].trim()).length;
  const hasImages = Boolean(coverUrl) || imagesInText.length > 0;
  const words = content.replace(IMG_IN_TEXT, ' ').split(/\s+/).filter(Boolean).length;
  const minutes = Math.max(1, Math.round(words / 200));
  const contentReady = content.trim().length >= MIN_CONTENT;
  const sumLen = summary.trim().length;

  const checks = [
    isFile
      ? (fileInfo ? { level: 'ok', title: trAdmin("Đã đọc {0}", fileInfo.name), text: trAdmin("{0} chữ, {1} ảnh trong file.", words, fileInfo.images.length) }
        : { level: 'err', title: trAdmin("Chưa có file"), text: trAdmin("Chọn file .pdf, .docx, .txt hoặc .md.") })
      : null,
    title.trim().length >= 2 ? { level: 'ok', title: trAdmin("Có tiêu đề"), text: trAdmin("{0} ký tự", title.trim().length) }
      : { level: 'err', title: trAdmin("Thiếu tiêu đề"), text: trAdmin("Người đọc và trợ lý AI cần tiêu đề để tìm bài.") },
    sourceName.trim().length >= 2 ? { level: 'ok', title: trAdmin("Có tác giả / nguồn"), text: sourceName.trim() }
      : { level: 'err', title: trAdmin("Thiếu tác giả / nguồn"), text: trAdmin("Ghi rõ ai viết hoặc tài liệu của đơn vị nào.") },
    contentReady ? { level: 'ok', title: trAdmin("Đủ nội dung"), text: trAdmin("Khoảng {0} phút đọc.", minutes) }
      : { level: 'err', title: trAdmin("Nội dung quá ngắn"), text: trAdmin("Cần ít nhất {0} ký tự.", MIN_CONTENT) },
    sumLen >= 20 && sumLen <= SUMMARY_MAX ? { level: 'ok', title: trAdmin("Có tóm tắt"), text: trAdmin("{0}/{1} ký tự", sumLen, SUMMARY_MAX) }
      : { level: 'warn', title: sumLen ? trAdmin("Tóm tắt chưa vừa") : trAdmin("Chưa có tóm tắt"), text: sumLen ? trAdmin("Nên 20–{0} ký tự.", SUMMARY_MAX) : trAdmin("Hệ thống sẽ cắt đầu bài, dễ bị cụt giữa câu.") },
    coverUrl ? { level: 'ok', title: trAdmin("Có ảnh bìa"), text: trAdmin("Hiện trên thẻ bài và đầu trang đọc.") }
      : { level: 'warn', title: trAdmin("Chưa có ảnh bìa"), text: trAdmin("Bài sẽ dùng ảnh bìa mặc định của danh mục.") },
    !hasImages || credit.trim() ? { level: 'ok', title: trAdmin("Nguồn ảnh"), text: hasImages ? credit.trim() : trAdmin("Bài không có ảnh.") }
      : { level: 'err', title: trAdmin("Thiếu nguồn ảnh"), text: trAdmin("Ghi ảnh do ai chụp hoặc lấy từ đâu và có quyền dùng.") },
    noCaption === 0 ? { level: 'ok', title: trAdmin("Ảnh có chú thích"), text: trAdmin("{0} ảnh trong bài", imagesInText.length) }
      : { level: 'warn', title: trAdmin("{0} ảnh chưa có chú thích", noCaption), text: trAdmin("Viết chú thích trong ![chú thích](…).") },
    parsed.toc.length >= 2 ? { level: 'ok', title: trAdmin("{0} tiêu đề mục", parsed.toc.length), text: trAdmin("Trang đọc sẽ có mục lục.") }
      : { level: 'warn', title: trAdmin("Chưa chia mục"), text: trAdmin("Thêm ít nhất 2 dòng “## Tiêu đề mục”.") },
  ].filter(Boolean);
  const hasError = checks.some((c) => c.level === 'err');
  const blocked = hasError || busy !== null;

  async function chooseFile(file) {
    if (!file) return;
    setBusy('extract');
    try {
      const res = await api.extractDoc(file);
      setContent(res.content);
      if (!title.trim()) setTitle(res.title_guess || '');
      setFileInfo({ name: file.name, images: res.images || [] });
      setCoverUrl((res.images || [])[0] || '');
      setTab('edit');
      if (!res.content.trim()) onError(trAdmin("Không tìm thấy chữ trong file. PDF dạng ảnh scan cần chuyển sang Word hoặc gõ lại."));
    } catch (e) {
      onError(e.message);
    } finally {
      setBusy(null);
    }
  }

  async function uploadCover(file) {
    if (!file) return;
    setBusy('cover');
    try {
      setCoverUrl((await api.uploadArticleImage(file)).url);
    } catch (e) {
      onError(e.message);
    } finally {
      setBusy(null);
    }
  }

  function insert(snippet) {
    const el = editorRef.current;
    const start = el ? el.selectionStart : content.length;
    const end = el ? el.selectionEnd : content.length;
    const next = content.slice(0, start) + snippet + content.slice(end);
    setContent(next);
    requestAnimationFrame(() => {
      if (!el) return;
      el.focus();
      el.selectionStart = el.selectionEnd = start + snippet.length;
    });
  }

  async function insertImage(file) {
    if (!file) return;
    setBusy('image');
    try {
      const { url } = await api.uploadArticleImage(file);
      insert(`\n\n![Chú thích ảnh](${url})\n\n`);
    } catch (e) {
      onError(e.message);
    } finally {
      setBusy(null);
    }
  }

  // asDraft = true: chỉ lưu nháp để kiểm tra tiếp; false: gửi sang Admin duyệt
  async function save(asDraft) {
    if (blocked) return;
    setBusy(asDraft ? 'draft' : 'save');
    try {
      const fields = {
        title: title.trim(),
        source_name: sourceName.trim(),
        source_url: sourceUrl.trim() || undefined,
        category_id: categoryId || undefined,
        summary: summary.trim() || undefined,
        cover_image_url: coverUrl || undefined,
        image_credit: credit.trim() || undefined,
      };
      let doc;
      if (editing) {
        doc = await api.updateDoc(editing.id, { ...fields, category_id: categoryId ? Number(categoryId) : undefined, content });
        if (!asDraft) doc = await api.submitDoc(editing.id);
      } else {
        doc = await api.uploadDoc({ ...fields, raw_text: content, as_draft: asDraft });
      }
      setTitle(''); setSourceName(''); setSourceUrl(''); setCategoryId(''); setSummary(''); setCredit('');
      setContent(''); setCoverUrl(''); setFileInfo(null); setTab('edit');
      onDone(asDraft
        ? trAdmin("Đã lưu nháp \"{0}\". Kiểm tra lại rồi bấm Gửi duyệt.", doc.title)
        : trAdmin("Đã gửi bài \"{0}\" vào hàng chờ duyệt.", doc.title), doc.status);
    } catch (err) {
      onError(trAdmin("Không thể lưu bài viết: {0}", err.message));
    } finally {
      setBusy(null);
    }
  }

  const tools = [
    { icon: Heading2, label: trAdmin("Tiêu đề mục"), run: () => insert('\n\n## Tiêu đề mục\n\n') },
    { icon: Heading3, label: trAdmin("Tiêu đề phụ"), run: () => insert('\n\n### Tiêu đề phụ\n\n') },
    { icon: Bold, label: trAdmin("In đậm"), run: () => insert('**chữ đậm**') },
    { icon: List, label: trAdmin("Gạch đầu dòng"), run: () => insert('\n- Ý thứ nhất\n- Ý thứ hai\n') },
    { icon: Quote, label: trAdmin("Câu trích nổi bật"), run: () => insert('\n\n> Câu trích nổi bật\n\n') },
  ];
  const showEditor = !isFile || fileInfo;

  function submit(e) {
    e.preventDefault();
    save(false);
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {editing && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-sm bg-accent-soft px-3 py-2.5">
          <p className="min-w-0 text-sm font-semibold text-ink [overflow-wrap:anywhere]">{trAdmin("Đang sửa bài \"{0}\"", editing.title)}</p>
          <Btn type="button" size="sm" variant="ghost" onClick={onCancel}>{trAdmin("Hủy sửa")}</Btn>
        </div>
      )}
      {editing?.reject_reason && <p className="rounded-sm bg-danger-soft px-3 py-2.5 text-sm text-danger">{trAdmin("Lý do từ chối:")} {editing.reject_reason}</p>}
      <p className="flex items-start gap-2 rounded-sm bg-paper-3 px-3 py-2.5 text-sm text-ink-2">
        <Link2Off size={16} className="mt-0.5 shrink-0 text-warning-strong" aria-hidden="true" />
        <span>{"" + trAdmin("Chỉ nhận") + " "}<b className="text-ink">file PDF, Word, TXT, Markdown</b>{" " + trAdmin("hoặc") + " "}<b className="text-ink">{trAdmin("bài tự viết")}</b>{trAdmin(". Không dán link và không lấy bài tự động từ trang web khác.")}</span>
      </p>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-4">
          {isFile && !fileInfo && (
            <label className="flex cursor-pointer flex-col items-center gap-2 rounded-md border-2 border-dashed border-rule bg-paper px-6 py-10 text-center transition-colors hover:border-accent hover:bg-accent-soft/40 focus-within:outline focus-within:outline-2 focus-within:outline-focus">
              <FileUp size={36} className="text-accent-strong" aria-hidden="true" />
              <span className="text-base font-bold text-ink">{busy === 'extract' ? trAdmin("Đang đọc file…") : trAdmin("Chọn file PDF, Word, TXT hoặc Markdown")}</span>
              <span className="max-w-md text-sm text-ink-2">{trAdmin(".pdf, .docx, .txt hoặc .md, tối đa 10 MB. Chữ, tiêu đề mục và ảnh trong file Word được tách ra để bạn chỉnh trước khi gửi.")}</span>
              <span className="text-xs text-muted">{trAdmin("PDF dạng ảnh scan không đọc được chữ, hãy dùng file Word hoặc PDF xuất từ Word. File TXT và Markdown cần lưu dạng UTF-8.")}</span>
              <input
                type="file"
                accept=".pdf,.docx,.txt,.md,text/plain,text/markdown,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                className="sr-only"
                disabled={busy === 'extract'}
                onChange={(e) => { chooseFile(e.target.files?.[0]); e.target.value = ''; }}
              />
            </label>
          )}

          {isFile && fileInfo && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 rounded-sm bg-paper-3 px-3 py-2.5">
                <span className="min-w-0 flex-1 truncate text-sm font-semibold text-ink">{fileInfo.name}</span>
                <Btn type="button" size="sm" variant="ghost" onClick={() => { setFileInfo(null); setContent(''); setCoverUrl(''); }}>{trAdmin("Đổi file")}</Btn>
              </div>
              {fileInfo.images.length > 0 && (
                <div className="space-y-2">
                  <p className="text-sm font-semibold text-ink">{trAdmin("Ảnh tìm thấy trong file · chọn một ảnh làm ảnh bìa")}</p>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {fileInfo.images.map((url) => (
                      <button
                        key={url}
                        type="button"
                        aria-pressed={coverUrl === url}
                        onClick={() => setCoverUrl(coverUrl === url ? '' : url)}
                        className={`overflow-hidden rounded-sm bg-paper-2 text-left text-xs font-semibold ${coverUrl === url ? 'outline outline-2 outline-accent-strong' : 'shadow-hairline'}`}
                      >
                        <img src={mediaUrl(url)} alt="" className="aspect-video w-full object-cover" />
                        <span className={`block px-2 py-1 ${coverUrl === url ? 'text-accent-strong' : 'text-ink-2'}`}>{coverUrl === url ? trAdmin("Ảnh bìa") : trAdmin("Chọn làm ảnh bìa")}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {showEditor && (
            <>
              <div className="flex flex-wrap items-center gap-3 rounded-sm bg-paper px-3 py-3 shadow-hairline">
                <div className="aspect-video w-32 shrink-0 overflow-hidden rounded-sm">
                  {coverUrl
                    ? <img src={mediaUrl(coverUrl)} alt={trAdmin("Ảnh bìa đã chọn")} className="h-full w-full object-cover" />
                    : <CategoryCover name={categoryName || trAdmin("Kiến thức dinh dưỡng")} compact className="h-full w-full [&_span]:text-xs" />}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-ink">{trAdmin("Ảnh bìa")}</p>
                  <p className="text-xs text-ink-2">{trAdmin("JPG, PNG hoặc WEBP, ảnh ngang 16:9, tối đa 5 MB. Không có thì dùng ảnh mặc định của danh mục.")}</p>
                </div>
                <div className="flex gap-2">
                  <label className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-sm bg-paper-2 px-3 text-xs font-semibold text-accent-strong shadow-hairline hover:bg-accent-soft focus-within:outline focus-within:outline-2 focus-within:outline-focus">
                    <ImagePlus size={14} aria-hidden="true" /> {busy === 'cover' ? trAdmin("Đang tải…") : trAdmin("Tải ảnh bìa")}
                    <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => { uploadCover(e.target.files?.[0]); e.target.value = ''; }} />
                  </label>
                  {coverUrl && (
                    <Btn type="button" size="sm" variant="ghost" onClick={() => setCoverUrl('')} aria-label={trAdmin("Gỡ ảnh bìa")}><X size={14} /></Btn>
                  )}
                </div>
              </div>

              <label className="block space-y-1.5 text-sm font-semibold text-ink">{trAdmin("Tiêu đề *")}<Field value={title} onChange={(e) => setTitle(e.target.value)} placeholder={trAdmin("Ví dụ: Giảm muối trong bữa ăn hằng ngày")} className="w-full text-base font-semibold" />
              </label>
              <label className="block space-y-1.5 text-sm font-semibold text-ink">
                <span className="flex justify-between gap-2">{"" + trAdmin("Tóm tắt 1–2 câu") + " "}<span className={`font-medium ${sumLen > SUMMARY_MAX ? 'text-danger' : 'text-ink-2'}`}>{sumLen}/{SUMMARY_MAX}</span></span>
                <textarea
                  rows={2}
                  value={summary}
                  maxLength={SUMMARY_MAX}
                  onChange={(e) => setSummary(e.target.value)}
                  placeholder={trAdmin("Hiện trên thẻ bài viết và ngay dưới tiêu đề trang đọc.")}
                  className="w-full rounded-sm bg-paper-2 px-3 py-2 text-sm font-normal text-ink shadow-hairline placeholder:text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                />
              </label>
              <div className="grid gap-3 sm:grid-cols-3">
                <label className="block space-y-1.5 text-sm font-semibold text-ink">{trAdmin("Danh mục")}<Select value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className="w-full font-normal">
                    <option value="">{trAdmin("- Chưa phân loại -")}</option>
                    {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </Select>
                </label>
                <label className="block space-y-1.5 text-sm font-semibold text-ink">{trAdmin("Tác giả / nguồn *")}<Field value={sourceName} onChange={(e) => setSourceName(e.target.value)} placeholder={trAdmin("Ví dụ: Chuyên gia HealthyRoute")} className="w-full font-normal" />
                </label>
                <label className="block space-y-1.5 text-sm font-semibold text-ink">{trAdmin("URL nguồn bài viết (không bắt buộc)")}<Field type="url" maxLength={2048} value={sourceUrl} onChange={e=>setSourceUrl(e.target.value)} placeholder="https://..." className="w-full font-normal" /></label>
                <label className="block space-y-1.5 text-sm font-semibold text-ink">{"" + trAdmin("Nguồn ảnh") + " "}{hasImages && '*'}
                  <Field value={credit} onChange={(e) => setCredit(e.target.value)} maxLength={200} placeholder={trAdmin("Ví dụ: Ảnh do HealthyRoute chụp")} className="w-full font-normal" />
                </label>
              </div>

              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink">{trAdmin("Nội dung *")}</span>
                  <div role="tablist" aria-label={trAdmin("Chế độ nội dung")} className="flex gap-1 rounded-sm bg-paper-3 p-1">
                    <button type="button" role="tab" aria-selected={tab === 'edit'} onClick={() => setTab('edit')}
                      className={`inline-flex min-h-9 items-center gap-1.5 rounded-sm px-3 text-xs font-semibold ${tab === 'edit' ? 'bg-paper-2 text-ink shadow-hairline' : 'text-ink-2'}`}>
                      <PencilLine size={14} aria-hidden="true" />{" " + trAdmin("Soạn")}</button>
                    <button type="button" role="tab" aria-selected={tab === 'preview'} onClick={() => setTab('preview')}
                      className={`inline-flex min-h-9 items-center gap-1.5 rounded-sm px-3 text-xs font-semibold ${tab === 'preview' ? 'bg-paper-2 text-ink shadow-hairline' : 'text-ink-2'}`}>
                      <Eye size={14} aria-hidden="true" />{" " + trAdmin("Xem như người đọc")}</button>
                  </div>
                </div>

                {tab === 'edit' ? (
                  <div className="overflow-hidden rounded-sm bg-paper-2 shadow-hairline">
                    <div role="toolbar" aria-label={trAdmin("Định dạng")} className="flex flex-wrap gap-1 border-b border-rule-2 bg-paper p-1.5">
                      {tools.map(({ icon: Icon, label, run }) => (
                        <button key={label} type="button" onClick={run} aria-label={label} title={label}
                          className="inline-flex min-h-9 min-w-9 items-center justify-center rounded-sm text-ink hover:bg-paper-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus">
                          <Icon size={16} aria-hidden="true" />
                        </button>
                      ))}
                      <button type="button" onClick={() => inlineImageRef.current?.click()} disabled={busy === 'image'}
                        className="inline-flex min-h-9 items-center gap-1.5 rounded-sm px-2.5 text-xs font-semibold text-ink hover:bg-paper-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus disabled:opacity-50">
                        <ImagePlus size={16} aria-hidden="true" /> {busy === 'image' ? trAdmin("Đang tải ảnh…") : trAdmin("Chèn ảnh")}
                      </button>
                      <input ref={inlineImageRef} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1}
                        onChange={(e) => { insertImage(e.target.files?.[0]); e.target.value = ''; }} />
                    </div>
                    <label htmlFor="article-content" className="sr-only">{trAdmin("Nội dung bài viết")}</label>
                    <textarea
                      id="article-content"
                      ref={editorRef}
                      rows={16}
                      value={content}
                      onChange={(e) => setContent(e.target.value)}
                      placeholder={trAdmin("## Tiêu đề mục đầu tiên\n\nViết đoạn mở đầu ở đây. Để một dòng trống giữa hai đoạn.\n\n- Gạch đầu dòng\n\n> Câu trích nổi bật")}
                      className="block w-full resize-y bg-paper-2 px-3 py-3 font-mono text-sm leading-relaxed text-ink placeholder:text-muted focus-visible:outline-none"
                    />
                  </div>
                ) : (
                  <div className="space-y-4 rounded-sm bg-paper-2 px-5 py-6 shadow-hairline sm:px-8">
                    <p className="text-xs font-bold uppercase tracking-wider text-accent-strong">{categoryName || trAdmin("Chưa phân loại")} · {minutes}{" " + trAdmin("phút đọc")}</p>
                    <h2 className="font-display text-2xl font-extrabold leading-tight text-ink sm:text-3xl">{title.trim() || trAdmin("[Chưa có tiêu đề]")}</h2>
                    {summary.trim() && <p className="font-body text-lg leading-relaxed text-ink-2">{summary.trim()}</p>}
                    {coverUrl
                      ? <img src={mediaUrl(coverUrl)} alt="" className="aspect-[2/1] w-full rounded-md object-cover" />
                      : <CategoryCover name={categoryName} className="aspect-[2/1] w-full rounded-md" />}
                    <div className="space-y-4 font-body text-[18px] leading-[1.75] text-ink-2">
                      {content.trim() ? <ArticleBody blocks={parsed.blocks} credit={credit.trim()} coverSrc={coverUrl} /> : <p className="font-body text-sm italic text-muted">{trAdmin("Chưa có nội dung.")}</p>}
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        <aside className="space-y-3">
          <h3 className="text-sm font-bold text-ink">{trAdmin("Kiểm tra trước khi gửi duyệt")}</h3>
          <p className="text-xs text-ink-2">{trAdmin("Lỗi đỏ phải sửa mới gửi được, cảnh báo cam nên sửa.")}</p>
          <ul className="space-y-2">
            {checks.map((c) => <Check key={c.title} {...c} />)}
          </ul>
          <Btn type="submit" variant="primary" disabled={blocked} className="w-full">
            <Send size={15} /> {busy === 'save' ? trAdmin("Đang gửi…") : hasError ? trAdmin("Sửa lỗi đỏ để gửi duyệt") : trAdmin("Gửi duyệt")}
          </Btn>
          <Btn type="button" variant="subtle" disabled={blocked} onClick={() => save(true)} className="w-full">
            <Save size={15} /> {busy === 'draft' ? trAdmin("Đang lưu…") : trAdmin("Lưu nháp")}
          </Btn>
        </aside>
      </div>
    </form>
  );
}
