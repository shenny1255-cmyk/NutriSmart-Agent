import { usePageTranslation } from '../lib/pageTranslations.js';
import { useArticleTranslation } from '../lib/useArticleTranslation.js';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Search, X, Tag } from 'lucide-react';
import { api, mediaUrl } from '../lib/api.js';
import { Alert, Btn, Card, Field, Select } from '../components/ui.jsx';
import { CategoryCover, isSystemImage } from '../components/ArticleBody.jsx';

const PAGE_SIZE = 12;

function formatApprovedDate(value, locale = 'vi-VN') {
  if (!value) return null;
  return new Date(value).toLocaleDateString(locale);
}

function SkeletonCard() {
  return (
    <Card className="animate-pulse space-y-3 p-5">
      <div className="h-5 w-24 rounded bg-paper-3" />
      <div className="h-5 w-4/5 rounded bg-paper-3" />
      <div className="space-y-2">
        <div className="h-3 w-full rounded bg-paper-3" />
        <div className="h-3 w-full rounded bg-paper-3" />
        <div className="h-3 w-2/3 rounded bg-paper-3" />
      </div>
      <div className="h-4 w-1/2 rounded bg-paper-3" />
    </Card>
  );
}

// Mọi thẻ cùng một khuôn: ảnh bìa · danh mục + phút đọc · tiêu đề 2 dòng · tóm tắt 3 dòng · nguồn và ngày
function ArticleCard({ article, categories, isStaff, onUpdateCategory }) {
  const { tr, locale } = usePageTranslation();
  const approved = formatApprovedDate(article.approved_at, locale);
  const { data: translated, note } = useArticleTranslation(article);
  const cover = isSystemImage(article.cover_image_url) ? article.cover_image_url : null;
  return (
    <Card className="nutri-article-card group flex min-w-0 flex-col overflow-hidden p-0 transition-all duration-short ease-out hover:-translate-y-0.5 hover:shadow-card">
      <Link to={`/articles/${article.id}`} tabIndex={-1} aria-hidden="true">
        {cover
          ? <img src={mediaUrl(cover)} alt="" loading="lazy" className="aspect-video w-full bg-paper-3 object-cover" />
          : <CategoryCover name={article.category?.name} compact className="aspect-video w-full" />}
      </Link>
      <div className="flex flex-1 flex-col gap-2.5 p-5">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="truncate font-bold uppercase tracking-wide text-accent-strong">
            {tr(article.category?.name || "Chưa phân loại")}
          </span>
          <span className="shrink-0 text-ink-2">{article.reading_minutes || 1}{' '}{tr("phút đọc")}</span>
        </div>
        <h3 className="line-clamp-2 min-h-[2.6em] font-display text-lg font-bold leading-snug text-ink">
          <Link to={`/articles/${article.id}`} className="transition-colors group-hover:text-accent-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus">
            {translated?.title || article.title}
          </Link>
        </h3>
        {note && <p className="text-xs text-muted">{note}</p>}
        <p className="line-clamp-3 min-h-[4.5em] text-sm leading-relaxed text-ink-2">{translated?.excerpt || article.excerpt}</p>
        <div className="mt-auto flex items-center gap-2 border-t border-rule-2 pt-3 text-xs text-ink-2">
          <span className="min-w-0 flex-1 font-semibold text-ink [overflow-wrap:anywhere]">
            {article.citation_line || article.display_source || tr("Chưa rõ nguồn")}
          </span>
          {approved && <span className="shrink-0">{approved}</span>}
        </div>
        {isStaff && (
          <label className="flex items-center gap-2 rounded-sm bg-warning-soft px-2.5 py-2 text-xs font-semibold text-warning-strong">
            <Tag size={13} className="shrink-0" aria-hidden="true" />{tr("Danh mục")}{' '}<select
              value={article.category?.id || ''}
              onChange={(e) => onUpdateCategory(article.id, e.target.value)}
              className="min-w-0 flex-1 rounded-sm bg-paper-2 px-2 py-1 text-xs font-medium text-ink shadow-hairline focus:outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
            >
              <option value="">{tr("- Chưa phân loại -")}</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{tr(c.name)}</option>)}
            </select>
          </label>
        )}
      </div>
    </Card>
  );
}

export default function Articles() {
  const { tr } = usePageTranslation();
  const [searchParams, setSearchParams] = useSearchParams();
  const catParam = searchParams.get('category_id') || '';
  const qParam = searchParams.get('q') || '';
  const [qInput, setQInput] = useState(qParam);
  const [filters, setFilters] = useState({ q: qParam, category_id: catParam });
  const [page, setPage] = useState(1);
  const [result, setResult] = useState({ items: [], total: 0, page: 1, page_size: PAGE_SIZE });
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [firstLoad, setFirstLoad] = useState(true);
  const [error, setError] = useState(null);
  const [updateMsg, setUpdateMsg] = useState(null);

  const role = localStorage.getItem('role') || 'USER';
  const isStaff = role === 'ADMIN' || role === 'EXPERT';

  useEffect(() => { api.articleCategories().then(setCategories).catch(() => setCategories([])); }, []);

  async function load(targetPage, appliedFilters = filters) {
    setLoading(true);
    setError(null);
    try {
      const data = await api.articles({ ...appliedFilters, page: targetPage, page_size: PAGE_SIZE });
      setResult(data);
      setPage(data.page);
    } catch (e) {
      setError(e.message || tr("Không tải được kho bài viết."));
    } finally {
      setLoading(false);
      setFirstLoad(false);
    }
  }

  useEffect(() => {
    const currentCat = searchParams.get('category_id') || '';
    const currentQ = searchParams.get('q') || '';
    setQInput(currentQ);
    const nextFilters = { q: currentQ.trim(), category_id: currentCat };
    setFilters(nextFilters);
    load(1, nextFilters);
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  function applyFilters(next) {
    const params = {};
    if (next.q) params.q = next.q;
    if (next.category_id) params.category_id = next.category_id;
    if (next.q === filters.q && next.category_id === filters.category_id) load(1, next);
    else setSearchParams(params);
  }

  function submitSearch(e) {
    e.preventDefault();
    applyFilters({ ...filters, q: qInput.trim() });
  }

  function changeCategory(categoryId) {
    applyFilters({ q: qInput.trim(), category_id: categoryId });
  }

  function clearFilters() {
    setQInput('');
    applyFilters({ q: '', category_id: '' });
  }

  async function handleUpdateCategory(articleId, newCategoryId) {
    try {
      await api.updateDocCategoryAssignment(articleId, newCategoryId || null);
      // Reload categories list to update article counts
      api.articleCategories().then(setCategories).catch(() => {});
      // Update local state smoothly
      setResult((prev) => ({
        ...prev,
        items: prev.items.map((item) => {
          if (item.id === articleId) {
            const foundCat = categories.find((c) => String(c.id) === String(newCategoryId));
            return {
              ...item,
              category: foundCat ? { id: foundCat.id, name: foundCat.name, slug: foundCat.slug } : null,
            };
          }
          return item;
        }),
      }));
      setUpdateMsg(tr("Đã cập nhật danh mục bài viết."));
      setTimeout(() => setUpdateMsg(null), 3000);
    } catch (e) {
      setError(`Không thể cập nhật danh mục: ${e.message}`);
    }
  }

  const pageCount = Math.max(1, Math.ceil(result.total / result.page_size));
  const hasActiveFilters = Boolean(filters.q || filters.category_id);

  return (
    <div className="nutri-library space-y-5">
      <header>
        <h1 className="font-display text-2xl font-bold text-ink">{tr("Bài viết đã được công bố")}</h1>
        <p className="mt-1 text-sm text-ink-2">{tr("Kiến thức dinh dưỡng đã được chuyên gia kiểm duyệt và phê duyệt. Bấm vào bài viết để đọc toàn văn trực tiếp.")}{' '}</p>
      </header>

      {/* Hàng công cụ: tìm kiếm (Enter/nút) + lọc danh mục + xóa lọc */}
      <form onSubmit={submitSearch} className="nutri-library-tools flex flex-wrap items-center gap-3">
        <Field
          type="search"
          placeholder={tr("Tìm theo tiêu đề hoặc nguồn…")}
          value={qInput}
          onChange={(e) => setQInput(e.target.value)}
          disabled={loading}
          className="nutri-library-search min-w-0"
          aria-label={tr("Tìm kiếm bài viết")}
        />
        <Select
          value={filters.category_id}
          onChange={(e) => changeCategory(e.target.value)}
          disabled={loading}
          className="nutri-library-category min-w-0"
          aria-label={tr("Lọc theo danh mục")}
        >
          <option value="">{tr("Tất cả danh mục")}</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{tr(c.name)} ({c.article_count})</option>
          ))}
        </Select>
        <Btn type="submit" variant="primary" disabled={loading}>
          <Search size={15} />
          {loading ? tr("Đang tìm…") : tr("Tìm kiếm")}
        </Btn>
        {hasActiveFilters && (
          <Btn type="button" variant="ghost" onClick={clearFilters} disabled={loading}>
            <X size={15} />{tr("Xóa bộ lọc")}{' '}</Btn>
        )}
      </form>

      {updateMsg && <Alert tone="success">{updateMsg}</Alert>}

      {error && (
        <div className="space-y-2">
          <Alert tone="danger">{tr(error)}</Alert>
          <Btn variant="subtle" onClick={() => load(page)}>{tr("Thử lại")}</Btn>
        </div>
      )}

      {!error && !firstLoad && (
        <p className="text-sm text-muted">{result.total}{' '}{tr("bài viết phù hợp · Trang")}{' '}{page}/{pageCount}</p>
      )}

      {/* Lưới card: 1 cột mobile, 2 cột tablet, 3 cột desktop */}
      {firstLoad && loading ? (
        <div className="nutri-article-grid grid gap-4">
          {Array.from({ length: 6 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      ) : !error && result.items.length === 0 && !loading ? (
        <Card className="space-y-3 p-10 text-center">
          <p className="text-base text-muted">
            {hasActiveFilters ? tr("Không tìm thấy bài viết phù hợp với bộ lọc hiện tại.") : tr("Chưa có bài viết nào được phê duyệt.")}
          </p>
          {hasActiveFilters && (
            <Btn variant="subtle" onClick={clearFilters}><X size={15} />{tr("Xóa bộ lọc")}</Btn>
          )}
        </Card>
      ) : (
        <div className={`nutri-article-grid grid gap-4 ${loading ? 'opacity-60' : ''}`}>
          {result.items.map((article) => (
            <ArticleCard
              key={article.id}
              article={article}
              categories={categories}
              isStaff={isStaff}
              onUpdateCategory={handleUpdateCategory}
            />
          ))}
        </div>
      )}

      {/* Phân trang theo pattern AdminAudit */}
      {!error && !firstLoad && result.total > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted">
          <span>{result.total}{' '}{tr("bài viết · Trang")}{' '}{page}/{pageCount}</span>
          <div className="flex gap-2">
            <Btn size="sm" onClick={() => load(page - 1)} disabled={loading || page <= 1}>{tr("Trang trước")}</Btn>
            <Btn size="sm" onClick={() => load(page + 1)} disabled={loading || page >= pageCount}>{tr("Trang sau")}</Btn>
          </div>
        </div>
      )}
    </div>
  );
}

