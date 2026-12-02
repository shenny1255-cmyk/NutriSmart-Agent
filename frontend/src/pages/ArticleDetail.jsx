// Trang đọc bài viết kiểu báo: tiêu đề lớn, đoạn mở đầu, dòng tác giả/duyệt, ảnh bìa có chú thích,
// mục lục, thân bài chữ có chân, nguồn và kiểm duyệt, bài đọc tiếp.
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ShieldCheck } from 'lucide-react';
import { api, mediaUrl } from '../lib/api.js';
import { Alert } from '../components/ui.jsx';
import ArticleBody, { CategoryCover, isSystemImage, parseArticle } from '../components/ArticleBody.jsx';

const SIZES = [
  { key: 's', label: 'Chữ nhỏ', button: 'text-[13px]', body: 'article-font-small' },
  { key: 'm', label: 'Chữ vừa', button: 'text-base', body: 'article-font-medium' },
  { key: 'l', label: 'Chữ lớn', button: 'text-[19px]', body: 'article-font-large' },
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
    <div className="nutri-reader mx-auto space-y-5">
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
          <div className="nutri-reading-surface">
          <header className="nutri-reader-header space-y-4">
            <p className="flex flex-wrap items-center gap-2.5 text-sm">
              <span className="font-bold uppercase tracking-wider text-accent-strong">{article.category?.name || 'Kiến thức chung'}</span>
              <span className="text-rule" aria-hidden="true">/</span>
              <span className="text-ink-2">{article.reading_minutes || 1} phút đọc</span>
            </p>
            <h1 className="nutri-article-title font-display font-bold tracking-tight text-ink">{article.title}</h1>
            {article.summary && (
              <p className="nutri-article-summary leading-relaxed text-ink-2">{article.summary}</p>
            )}
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-y border-rule-2 py-3.5">
              <div className="flex min-w-0 max-w-full items-start gap-2.5">
                <span aria-hidden="true" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent-strong text-sm font-bold text-accent-ink">
                  {source.trim().slice(0, 1).toUpperCase()}
                </span>
                <div className="min-w-0 text-sm leading-snug">
                  <p className="break-words font-bold text-ink">{source}</p>
                  {/^https?:\/\//i.test(article.source_url || "") && <a className="text-accent-strong underline break-words" href={article.source_url} target="_blank" rel="noopener noreferrer">Đọc bài gốc ↗</a>}
                  {approved && <p className="text-ink-2">Chuyên gia duyệt ngày {approved}</p>}
                </div>
              </div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-1 text-xs font-bold text-accent-strong">
                <ShieldCheck size={14} aria-hidden="true" /> Chuyên gia đã duyệt
              </span>
            </div>
          </header>

          <figure className="nutri-article-cover space-y-2">
            {cover ? (
              <img
                src={mediaUrl(cover)}
                alt={`Ảnh bìa: ${article.title}`}
                className="nutri-cover-image w-full rounded-lg bg-paper-3"
              />
            ) : (
              <CategoryCover name={article.category?.name} className="aspect-[2/1] w-full rounded-lg" />
            )}
            {cover && article.image_credit && (
              <figcaption className="text-sm text-ink-2">{article.image_credit}</figcaption>
            )}
          </figure>

          <div className="nutri-reading-layout">
            {parsed.toc.length >= 2 && (
              <nav aria-label="Mục lục" className="nutri-toc space-y-1 rounded-md p-3">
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

            <article className={`nutri-article-body min-w-0 space-y-5 leading-[1.8] text-ink-2 [overflow-wrap:anywhere] ${bodySize}`}>
              {article.content
                ? <ArticleBody blocks={parsed.blocks} credit={article.image_credit} coverSrc={cover} />
                : <p className="text-base italic text-muted">Bài viết này chưa có nội dung văn bản.</p>}

              <section className="space-y-1 rounded-md bg-paper-3 px-4 py-3.5 font-body text-sm leading-relaxed">
                <p className="font-bold text-ink">Nguồn và kiểm duyệt</p>
                <p className="text-ink-2">
                  {source}{approved ? ` · Chuyên gia duyệt ngày ${approved}` : ''}
                  {article.image_credit ? ` · ${article.image_credit}` : ''}
                </p>
                {/^https?:\/\//i.test(article.source_url || "") && <a className="block break-all text-accent-strong underline" href={article.source_url} target="_blank" rel="noopener noreferrer">{article.source_url}</a>}
              </section>

              <p className="border-t border-rule-2 pt-4 font-body text-sm text-muted">
                NutriSmart chỉ hỗ trợ tham khảo, không thay thế chẩn đoán hay tư vấn của bác sĩ.
              </p>
            </article>
          </div>
          </div>

          {related.length > 0 && (
            <section className="space-y-3">
              <h2 className="font-display text-lg font-bold">Đọc tiếp</h2>
              <div className="nutri-article-grid grid gap-4">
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
