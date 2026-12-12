import { useArticleTranslation } from '../lib/useArticleTranslation.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
// Trang đọc bài viết kiểu báo: tiêu đề lớn, đoạn mở đầu, dòng tác giả/duyệt, ảnh bìa có chú thích,
// mục lục, thân bài chữ có chân, nguồn và kiểm duyệt, bài đọc tiếp.
import { useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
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

function formatDate(value, locale) {
  return value ? new Date(value).toLocaleDateString(locale) : null;
}

export default function ArticleDetail() {
  const { tr, lang, locale, trf } = usePageTranslation();
  const { id } = useParams();
  const highlight = useLocation().state?.highlight || '';
  const [article, setArticle] = useState(null);
  const { data: translated, note } = useArticleTranslation(article, 'full');
  const [original, setOriginal] = useState(false);
  const display = original || !translated ? article : { ...article, ...translated };
  const [error, setError] = useState(null);
  const [size, setSize] = useState(readSize);
  const [related, setRelated] = useState([]);

  useEffect(() => {
    let active = true;
    setArticle(null);
    setOriginal(false);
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

  // Đến từ nút "Xem nguồn": tô sáng và cuộn tới đúng đoạn được trích dẫn.
  useEffect(() => {
    if (!article || !highlight) return undefined;
    const squash = (text) => (text || '').replace(/\s+/g, ' ').trim();
    const wanted = squash(highlight).slice(0, 60);
    const timer = window.setTimeout(() => {
      const blocks = [...document.querySelectorAll('.nutri-article-body p, .nutri-article-body li')];
      const found = blocks.find((el) => squash(el.textContent).includes(wanted));
      if (!found) return;
      found.classList.add('rounded-sm', 'bg-warning-soft', 'px-2');
      found.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 150);
    return () => window.clearTimeout(timer);
  }, [article, highlight, translated]);

  function pickSize(key) {
    setSize(key);
    try { localStorage.setItem(SIZE_KEY, key); } catch { /* trình duyệt chặn lưu trữ: bỏ qua */ }
  }

  const bodySize = (SIZES.find((s) => s.key === size) || SIZES[1]).body;
  const parsed = display ? parseArticle(display.content || '') : { blocks: [], toc: [] };
  const approved = formatDate(article?.approved_at, locale);
  const cover = article && isSystemImage(article.cover_image_url) ? article.cover_image_url : null;

  return (
    <div className="nutri-reader mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/articles"
          className="inline-flex min-h-11 items-center gap-2 rounded-sm text-sm font-semibold text-ink-2 hover:text-accent-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          <ArrowLeft size={16} />
          {tr("Bài viết đã được công bố")}
        </Link>
        {article && (
          <div role="group" aria-label={tr("Cỡ chữ")} className="flex items-center gap-1 rounded-md bg-paper-2 p-1 shadow-hairline">
            <span className="px-2 text-xs text-ink-2">{tr("Cỡ chữ")}</span>
            {SIZES.map((s) => (
              <button
                key={s.key}
                type="button"
                aria-label={tr(s.label)}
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

      {error && <Alert>{tr(error)}</Alert>}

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
              <span className="font-bold uppercase tracking-wider text-accent-strong">{tr(article.category?.name || 'Kiến thức chung')}</span>
              <span className="text-rule" aria-hidden="true">/</span>
              <span className="text-ink-2">{article.reading_minutes || 1} {tr('phút đọc')}</span>
            </p>
            {note && <div className="rounded-md bg-paper-3 p-3 text-sm text-ink-2" role="status">{original ? tr('Xem bản gốc') : note}{translated && <button type="button" className="ml-3 underline text-accent-strong" onClick={() => setOriginal(v => !v)}>{original ? tr('Xem bản dịch') : tr('Xem bản gốc')}</button>}</div>}
            <h1 className="nutri-article-title font-display font-bold tracking-tight text-ink">{display.title}</h1>
            {display.summary && (
              <p className="nutri-article-summary leading-relaxed text-ink-2">{display.summary}</p>
            )}
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-y border-rule-2 py-3.5">
              <div className="min-w-0 text-sm leading-snug">
                <p className="text-ink [overflow-wrap:anywhere]">{article.citation_line}</p>
                {approved && <p className="text-ink-2">{trf('Chuyên gia duyệt ngày {0}', approved)}</p>}
              </div>
              {approved && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-2.5 py-1 text-xs font-bold text-accent-strong">
                  <ShieldCheck size={14} aria-hidden="true" /> {tr('Chuyên gia đã duyệt')}
                </span>
              )}
              {/^https:\/\//.test(article.source_url || '') && (
                <a href={article.source_url} target="_blank" rel="noopener noreferrer"
                  className="inline-flex min-h-11 items-center rounded-sm bg-accent-strong px-4 text-sm font-bold text-paper">
                  {tr('Mở tài liệu gốc')}
                </a>
              )}
            </div>
          </header>

          <figure className="nutri-article-cover space-y-2">
            {cover ? (
              <img
                src={mediaUrl(cover)}
                alt={`Ảnh bìa: ${display.title}`}
                className="nutri-cover-image w-full rounded-lg bg-paper-3"
              />
            ) : (
              <CategoryCover name={article.category?.name} className="aspect-[2/1] w-full rounded-lg" />
            )}
            {cover && article.image_credit && !/https?:|\/api\/v1\/media\//i.test(article.image_credit) && (
              <figcaption className="text-sm text-ink-2">{article.image_credit}</figcaption>
            )}
          </figure>

          <div className="nutri-reading-layout">
            {parsed.toc.length >= 2 && (
              <nav aria-label={tr("Mục lục")} className="nutri-toc space-y-1 rounded-md p-3">
                <p className="px-2 pb-1 text-xs font-bold uppercase tracking-wider text-accent-strong">{tr("Mục lục")}</p>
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
              {display.content
                ? <ArticleBody blocks={parsed.blocks} credit={article.image_credit} coverSrc={cover} />
                : <p className="text-base italic text-muted">{tr("Bài viết này chưa có nội dung văn bản.")}</p>}

              <section className="space-y-1 rounded-md bg-paper-3 px-4 py-3.5 font-body text-sm leading-relaxed">
                <p className="text-ink-2"><strong>{tr('Nguồn')}:</strong>{' '}
                  <cite className="not-italic">{article.citation_line || article.display_source || tr('Kho nguồn nội bộ HealthyRoute')}</cite>
                  {article.source_citation?.year ? ` (${article.source_citation.year})` : ''}
                </p>
                {article.source_citation?.section && <p className="text-ink-2"><strong>{tr('Mục')}:</strong>{' '}{article.source_citation.section}</p>}
              </section>

              <p className="border-t border-rule-2 pt-4 font-body text-sm text-muted">
                {tr("HealthyRoute chỉ hỗ trợ tham khảo, không thay thế chẩn đoán hay tư vấn của bác sĩ.")}
              </p>
            </article>
          </div>
          </div>

          {related.length > 0 && (
            <section className="space-y-3">
              <h2 className="font-display text-lg font-bold">{tr("Đọc tiếp")}</h2>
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
                      <p className="text-xs font-semibold text-accent-strong">{tr(r.category?.name || 'Kiến thức chung')} · {r.reading_minutes || 1} {tr('phút')}</p>
                      <p className="line-clamp-2 font-semibold leading-snug text-ink group-hover:text-accent-strong">{<LocalizedArticleTitle article={r} />}</p>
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

function LocalizedArticleTitle({ article }) {
  const { data, note } = useArticleTranslation(article);
  return <span>{data?.title || article.title}{note && <small className="block text-xs font-normal text-muted">{note}</small>}</span>;
}
