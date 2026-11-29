import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, BookOpenText, Building2, CalendarDays, Search, X, Tag } from 'lucide-react';
import { api } from '../lib/api.js';
import { Alert, Btn, Card, Field, Select } from '../components/ui.jsx';
import MarkdownText from '../components/MarkdownText.jsx';

const PAGE_SIZE = 12;
const EMPTY_FILTERS = { q: '', category_id: '' };

function formatApprovedDate(value) {
  if (!value) return null;
  return new Date(value).toLocaleDateString('vi-VN');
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

function ArticleCard({ article, categories, isStaff, onUpdateCategory }) {
  const approved = formatApprovedDate(article.approved_at);
  return (
    <Card className="flex flex-col gap-3 p-5 transition-all duration-short ease-out hover:-translate-y-0.5 hover:shadow-card">
      <div className="flex items-center justify-between gap-2">
        {isStaff ? (
          <div className="flex items-center gap-1.5">
            <Tag size={13} className="text-accent-strong shrink-0" />
            <select
              value={article.category?.id || ''}
              onChange={(e) => onUpdateCategory(article.id, e.target.value)}
              className="rounded border border-paper-3 bg-paper px-2 py-1 text-xs font-semibold text-accent-strong transition-colors hover:border-accent-strong focus:border-accent-strong focus:outline-none"
              title="Đổi danh mục cho bài viết này"
            >
              <option value="">- Chưa phân loại -</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
        ) : article.category ? (
          <span className="w-max rounded-full bg-accent-soft px-2.5 py-1 text-xs font-semibold text-accent-strong">
            {article.category.name}
          </span>
        ) : (
          <span className="text-xs text-muted">Chưa phân loại</span>
        )}
      </div>

      <h3 className="font-display text-base font-bold leading-snug text-ink">
        <Link to={`/articles/${article.id}`} className="hover:text-accent-strong transition-colors">
          {article.title}
        </Link>
      </h3>
      {article.excerpt && <p className="text-sm leading-relaxed text-ink-2">{article.excerpt}</p>}
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span className="inline-flex items-center gap-1 rounded-full bg-paper-2 px-2.5 py-0.5 font-medium text-ink-2 shadow-hairline">
          <Building2 size={12} className="text-accent-strong" />
          Nguồn: {article.display_source || article.source_name || 'Chưa rõ nguồn'}
        </span>
        {approved && (
          <span className="inline-flex items-center gap-1">
            <CalendarDays size={12} />
            Duyệt ngày {approved}
          </span>
        )}
      </div>
      <div className="mt-auto pt-1">
        <Link
          to={`/articles/${article.id}`}
          className="inline-flex min-h-9 items-center gap-1.5 rounded-sm bg-paper-2 px-3 py-1.5 text-xs font-semibold text-accent-strong shadow-hairline transition-[background-color] duration-short ease-out hover:bg-accent-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
        >
          <BookOpenText size={14} />
          Đọc bài viết
        </Link>
      </div>
    </Card>
  );
}

function ArticleReader({ articleId }) {
  const [article, setArticle] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api.articleDetail(articleId)
      .then((data) => {
        if (active) setArticle(data);
      })
      .catch((e) => {
        if (active) setError(e.status === 404 ? 'Bài viết không tồn tại hoặc chưa được phê duyệt.' : (e.message || 'Không tải được nội dung bài viết.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [articleId]);

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <Link
          to="/articles"
          className="inline-flex min-h-10 items-center gap-2 rounded-md bg-paper-2 px-3.5 py-2 text-sm font-semibold text-ink-2 shadow-hairline transition-colors hover:bg-accent-soft hover:text-accent-strong"
        >
          <ArrowLeft size={16} />
          Quay lại Kho bài viết
        </Link>
      </div>

      {loading ? (
        <Card className="animate-pulse space-y-4 p-6 sm:p-8">
          <div className="h-5 w-32 rounded bg-paper-3" />
          <div className="h-8 w-4/5 rounded bg-paper-3" />
          <div className="space-y-2 pt-4">
            <div className="h-4 w-full rounded bg-paper-3" />
            <div className="h-4 w-full rounded bg-paper-3" />
            <div className="h-4 w-5/6 rounded bg-paper-3" />
          </div>
        </Card>
      ) : error ? (
        <Card className="space-y-4 p-8 text-center">
          <Alert tone="danger">{error}</Alert>
          <Link to="/articles" className="inline-flex min-h-10 items-center gap-2 rounded-md bg-accent-strong px-4 py-2 text-sm font-semibold text-white">
            Xem danh sách bài viết
          </Link>
        </Card>
      ) : article ? (
        <Card className="space-y-5 p-6 sm:p-8">
          <header className="space-y-3 border-b border-rule-2 pb-5">
            <div className="flex flex-wrap items-center gap-2">
              {article.category && (
                <span className="rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-strong">
                  {article.category.name}
                </span>
              )}
              <span className="inline-flex items-center gap-1.5 rounded-full bg-paper-2 px-3 py-1 text-xs font-semibold text-ink-2 shadow-hairline">
                <Building2 size={13} className="text-accent-strong" />
                Nguồn: {article.display_source || article.source_name || 'Chưa rõ nguồn'}
              </span>
              {article.approved_at && (
                <span className="inline-flex items-center gap-1 text-xs text-muted">
                  <CalendarDays size={13} />
                  Duyệt ngày {formatApprovedDate(article.approved_at)}
                </span>
              )}
            </div>
            <h1 className="font-display text-2xl font-bold leading-snug text-ink sm:text-3xl">
              {article.title}
            </h1>
          </header>

          <div className="prose-sm sm:prose-base max-w-none leading-relaxed text-ink">
            <MarkdownText text={article.content || ''} />
          </div>
        </Card>
      ) : null}
    </div>
  );
}

export default function Articles() {
  const { id: articleId } = useParams();
  if (articleId) {
    return <ArticleReader articleId={articleId} />;
  }
  return <ArticleLibrary />;
}

function ArticleLibrary() {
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
      setError(e.message || 'Không tải được kho bài viết.');
    } finally {
      setLoading(false);
      setFirstLoad(false);
    }
  }

  useEffect(() => {
    const currentCat = searchParams.get('category_id') || '';
    const currentQ = searchParams.get('q') || '';
    if (currentQ) setQInput(currentQ);
    const nextFilters = { q: (currentQ || qInput).trim(), category_id: currentCat };
    setFilters(nextFilters);
    load(1, nextFilters);
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  function submitSearch(e) {
    e.preventDefault();
    const next = { ...filters, q: qInput.trim() };
    setFilters(next);
    load(1, next);
  }

  function changeCategory(categoryId) {
    const next = { ...filters, category_id: categoryId };
    setFilters(next);
    if (categoryId) {
      setSearchParams({ category_id: categoryId });
    } else {
      setSearchParams({});
    }
  }

  function clearFilters() {
    setQInput('');
    setFilters(EMPTY_FILTERS);
    setSearchParams({});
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
      setUpdateMsg('Đã cập nhật danh mục bài viết.');
      setTimeout(() => setUpdateMsg(null), 3000);
    } catch (e) {
      setError(`Không thể cập nhật danh mục: ${e.message}`);
    }
  }

  const pageCount = Math.max(1, Math.ceil(result.total / result.page_size));
  const hasActiveFilters = Boolean(filters.q || filters.category_id);

  return (
    <div className="space-y-5">
      <header>
        <h1 className="font-display text-2xl font-bold text-ink">Kho bài viết dinh dưỡng</h1>
        <p className="mt-1 text-sm text-ink-2">
          Kiến thức dinh dưỡng đã được chuyên gia kiểm duyệt và phê duyệt. Bấm vào bài viết để đọc toàn văn trực tiếp.
        </p>
      </header>

      {/* Hàng công cụ: tìm kiếm (Enter/nút) + lọc danh mục + xóa lọc */}
      <form onSubmit={submitSearch} className="flex flex-wrap items-center gap-3">
        <Field
          type="search"
          placeholder="Tìm theo tiêu đề hoặc nguồn…"
          value={qInput}
          onChange={(e) => setQInput(e.target.value)}
          disabled={loading}
          className="w-full flex-1 sm:w-auto sm:min-w-64"
          aria-label="Tìm kiếm bài viết"
        />
        <Select
          value={filters.category_id}
          onChange={(e) => changeCategory(e.target.value)}
          disabled={loading}
          className="w-full sm:w-60"
          aria-label="Lọc theo danh mục"
        >
          <option value="">Tất cả danh mục</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{c.name} ({c.article_count})</option>
          ))}
        </Select>
        <Btn type="submit" variant="primary" disabled={loading}>
          <Search size={15} />
          {loading ? 'Đang tìm…' : 'Tìm kiếm'}
        </Btn>
        {hasActiveFilters && (
          <Btn type="button" variant="ghost" onClick={clearFilters} disabled={loading}>
            <X size={15} />
            Xóa bộ lọc
          </Btn>
        )}
      </form>

      {updateMsg && <Alert tone="success">{updateMsg}</Alert>}

      {error && (
        <div className="space-y-2">
          <Alert tone="danger">{error}</Alert>
          <Btn variant="subtle" onClick={() => load(page)}>Thử lại</Btn>
        </div>
      )}

      {!error && !firstLoad && (
        <p className="text-sm text-muted">{result.total} bài viết phù hợp · Trang {page}/{pageCount}</p>
      )}

      {/* Lưới card: 1 cột mobile, 2 cột tablet, 3 cột desktop */}
      {firstLoad && loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      ) : !error && result.items.length === 0 && !loading ? (
        <Card className="space-y-3 p-10 text-center">
          <p className="text-base text-muted">
            {hasActiveFilters ? 'Không tìm thấy bài viết phù hợp với bộ lọc hiện tại.' : 'Chưa có bài viết nào được phê duyệt.'}
          </p>
          {hasActiveFilters && (
            <Btn variant="subtle" onClick={clearFilters}><X size={15} />Xóa bộ lọc</Btn>
          )}
        </Card>
      ) : (
        <div className={`grid gap-4 sm:grid-cols-2 lg:grid-cols-3 ${loading ? 'opacity-60' : ''}`}>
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
          <span>{result.total} bài viết · Trang {page}/{pageCount}</span>
          <div className="flex gap-2">
            <Btn size="sm" onClick={() => load(page - 1)} disabled={loading || page <= 1}>Trang trước</Btn>
            <Btn size="sm" onClick={() => load(page + 1)} disabled={loading || page >= pageCount}>Trang sau</Btn>
          </div>
        </div>
      )}
    </div>
  );
}

