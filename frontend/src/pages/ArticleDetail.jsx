// Trang đọc bài viết kiểu báo: tiêu đề lớn, đoạn mở đầu, dòng tác giả/duyệt, ảnh bìa có chú thích,
// mục lục, thân bài chữ có chân, nguồn và kiểm duyệt, bài đọc tiếp.
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ExternalLink, ShieldCheck } from 'lucide-react';
import { api, mediaUrl } from '../lib/api.js';
import { Alert } from '../components/ui.jsx';
import ArticleBody, { CategoryCover, isSystemImage, parseArticle } from '../components/ArticleBody.jsx';

const SIZES = [
  { key: 's', label: 'Chữ nhỏ', button: 'text-[13px]', body: 'text-[17px]' },
  { key: 'm', label: 'Chữ vừa', button: 'text-base', body: 'text-[19px]' },
  { key: 'l', label: 'Chữ lớn', button: 'text-[19px]', body: 'text-[21px]' },
];
const SIZE_KEY = 'nutrismart_article_font';

function readSize() {
  try { return localStorage.getItem(SIZE_KEY) || 'm'; } catch { return 'm'; }
}

function formatDate(value) {
  return value ? new Date(value).toLocaleDateString('vi-VN') : null;
}

export default function ArticleDetail() {
  const { id } = useParams();
  const [article, setArticle] = useState(null);
  const [error, setError] = useState(null);
  const [size, setSize] = useState(readSize);
  const [related, setRelated] = useState([]);

  useEffect(() => {
    let active = true;
    setArticle(null);
    setError(null);
    setRelated([]);
    window.scrollTo?.(0, 0);
    api.article(id)
      .then((data) => {
        if (!active) return;
        setArticle(data);
        const params = { page: 1, page_size: 6, ...(data.category ? { category_id: data.category.id } : {}) };
        api.articles(params)
          .then((res) => active && setRelated((res.items || []).filter((a) => a.id !== data.id).slice(0, 3)))
          .catch(() => {});
      })
      .catch((e) => active && setError(e.status === 404
        ? 'Không tìm thấy bài viết, hoặc bài chưa được chuyên gia duyệt.'
        : e.message || 'Không tải được bài viết.'));
    return () => { active = false; };
  }, [id]);

  function pickSize(key) {
    setSize(key);
    try { localStorage.setItem(SIZE_KEY, key); } catch { /* trình duyệt chặn lưu trữ: bỏ qua */ }
  }

  const bodySize = (SIZES.find((s) => s.key === size) || SIZES[1]).body;
  const parsed = article ? parseArticle(article.content || '') : { blocks: [], toc: [] };
  const approved = formatDate(article?.approved_at);
  const cover = article && isSystemImage(article.cover_image_url) ? article.cover_image_url : null;
  const source = article?.display_source || article?.source_name || 'Chưa rõ nguồn';

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/articles"
          className="inline-flex min-h-11 items-center gap-2 rounded-sm text-sm font-semibold text-ink-2 hover:text-accent-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          <ArrowLeft size={16} />
          Kho bài viết
        </Link>
        {article && (
          <div role="group" aria-label="Cỡ chữ" className="flex items-center gap-1 rounded-md bg-paper-2 p-1 shadow-hairline">
            <span className="px-2 text-xs text-ink-2">Cỡ chữ</span>
            {SIZES.map((s) => (
              <button
                key={s.key}
                type="button"
                aria-label={s.label}
                aria-pressed={size === s.key}
                onClick={() => pickSize(s.key)}
                className={`min-h-9 min-w-10 rounded-sm font-bold ${s.button} ${size === s.key ? 'bg-ink text-paper' : 'text-ink hover:bg-paper-3'}`}
              >
                A
              </button>
            ))}
          </div>
        )}
      </div>

      {error && <Alert>{error}</Alert>}

      {!article && !error && (
        <div className="animate-pulse space-y-4" aria-busy="true">
          <div className="h-4 w-40 rounded bg-paper-3" />
          <div className="h-10 w-4/5 rounded bg-paper-3" />
          <div className="h-5 w-3/5 rounded bg-paper-3" />
          <div className="aspect-[2/1] w-full rounded-lg bg-paper-3" />
        </div>
      )}

      {article && (
        <>
          <header className="max-w-3xl space-y-4">
            <p className="flex flex-wrap items-center gap-2.5 text-sm">
              <span className="font-bold uppercase tracking-wider text-accent-strong">{article.category?.name || 'Kiến thức chung'}</span>
              <span className="text-rule" aria-hidden="true">/</span>
              <span className="text-ink-2">{article.reading_minutes || 1} phút đọc</span>
            </p>
            <h1 className="font-display text-3xl font-extrabold leading-[1.1] tracking-tight text-ink sm:text-[44px]">{article.title}</h1>
            {article.summary && (
              <p className="font-serif text-lg leading-relaxed text-ink-2 sm:text-xl">{article.summary}</p>
            )}
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-y border-rule-2 py-3.5">
              <div className="flex min-w-0 items-center gap-2.5">
                <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent-strong text-sm font-bold text-accent-ink">
                  {source.trim().slice(0, 1).toUpperCase()}
                </span>
                <div className="min-w-0 text-sm leading-snug">
                  <p className="truncate font-bold text-ink">{source}</p>
                  {approved && <p className="text-ink-2">Chuyên gia duyệt ngày {approved}</p>}
                </div>
              </div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-1 text-xs font-bold text-accent-strong">
                <ShieldCheck size={14} aria-hidden="true" /> Chuyên gia đã duyệt
              </span>
            </div>
          </header>

          <figure className="space-y-2">
            {cover ? (
              <img
                src={mediaUrl(cover)}
                alt={`Ảnh bìa: ${article.title}`}
                className="aspect-[2/1] w-full rounded-lg bg-paper-3 object-cover"
              />
            ) : (
              <CategoryCover name={article.category?.name} className="aspect-[2/1] w-full rounded-lg" />
            )}
            {cover && article.image_credit && (
              <figcaption className="text-sm text-ink-2">{article.image_credit}</figcaption>
            )}
          </figure>

          <div className="flex flex-wrap items-start gap-8">
            {parsed.toc.length >= 2 && (
              <nav aria-label="Mục lục" className="w-full space-y-1 rounded-md bg-paper-2 p-4 shadow-hairline md:sticky md:top-4 md:w-56 md:shrink-0">
                <p className="px-2 pb-1 text-xs font-bold uppercase tracking-wider text-accent-strong">Mục lục</p>
                {parsed.toc.map((t) => (
                  <a
                    key={t.id}
                    href={`#${t.id}`}
                    onClick={(e) => {
                      e.preventDefault();
                      document.getElementById(t.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    }}
                    className="flex min-h-10 items-center rounded-sm px-2 py-1.5 text-sm font-medium leading-snug text-ink-2 hover:bg-accent-soft hover:text-accent-strong"
                  >
                    {t.label}
                  </a>
                ))}
              </nav>
            )}

            <article className={`min-w-0 max-w-[700px] flex-[999_1_520px] space-y-5 rounded-lg bg-paper-2 px-5 py-7 font-serif leading-[1.75] text-ink-2 shadow-hairline sm:px-10 sm:py-9 ${bodySize}`}>
              {article.content
                ? <ArticleBody blocks={parsed.blocks} credit={article.image_credit} coverSrc={cover} />
                : <p className="text-base italic text-muted">Bài viết này chưa có nội dung văn bản.</p>}

              <section className="space-y-1 rounded-md bg-paper-3 px-4 py-3.5 font-body text-sm leading-relaxed">
                <p className="font-bold text-ink">Nguồn và kiểm duyệt</p>
                <p className="text-ink-2">
                  {source}{approved ? ` · Chuyên gia duyệt ngày ${approved}` : ''}
                  {article.image_credit ? ` · ${article.image_credit}` : ''}
                </p>
                {article.source_url && (
                  <a
                    href={article.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-9 items-center gap-1.5 font-semibold text-accent-strong hover:underline"
                  >
                    <ExternalLink size={14} /> Xem bài gốc
                  </a>
                )}
              </section>

              <p className="border-t border-rule-2 pt-4 font-body text-sm text-muted">
                NutriSmart chỉ hỗ trợ tham khảo, không thay thế chẩn đoán hay tư vấn của bác sĩ.
              </p>
            </article>
          </div>

          {related.length > 0 && (
            <section className="space-y-3">
              <h2 className="font-display text-lg font-bold">Đọc tiếp</h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {related.map((r) => (
                  <Link
                    key={r.id}
                    to={`/articles/${r.id}`}
                    className="group flex flex-col overflow-hidden rounded-md bg-paper-2 shadow-hairline transition-transform duration-short ease-out hover:-translate-y-0.5"
                  >
                    {isSystemImage(r.cover_image_url)
                      ? <img src={mediaUrl(r.cover_image_url)} alt="" loading="lazy" className="aspect-video w-full object-cover" />
                      : <CategoryCover name={r.category?.name} compact className="aspect-video w-full" />}
                    <div className="space-y-1 p-4">
                      <p className="text-xs font-semibold text-accent-strong">{r.category?.name || 'Kiến thức chung'} · {r.reading_minutes || 1} phút</p>
                      <p className="line-clamp-2 font-semibold leading-snug text-ink group-hover:text-accent-strong">{r.title}</p>
                    </div>
                  </Link>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
