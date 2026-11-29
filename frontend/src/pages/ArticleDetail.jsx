import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ExternalLink } from 'lucide-react';
import { api } from '../lib/api.js';
import { Alert, Card } from '../components/ui.jsx';
import MarkdownText from '../components/MarkdownText.jsx';

export default function ArticleDetail() {
  const { id } = useParams();
  const [article, setArticle] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setArticle(null);
    setError(null);
    api.article(id)
      .then(setArticle)
      .catch((e) => setError(e.status === 404
        ? 'Không tìm thấy bài viết, hoặc bài chưa được chuyên gia duyệt.'
        : e.message || 'Không tải được bài viết.'));
  }, [id]);

  const approved = article?.approved_at
    ? new Date(article.approved_at).toLocaleDateString('vi-VN')
    : null;

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Link
        to="/articles"
        className="inline-flex items-center gap-2 rounded-sm text-sm font-medium text-ink-2 hover:text-accent-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
      >
        <ArrowLeft size={16} />
        Quay lại kho bài viết
      </Link>

      {error && <Alert>{error}</Alert>}

      {!article && !error && (
        <Card className="animate-pulse space-y-3 p-6">
          <div className="h-6 w-3/4 rounded bg-paper-3" />
          <div className="h-3 w-full rounded bg-paper-3" />
          <div className="h-3 w-full rounded bg-paper-3" />
          <div className="h-3 w-2/3 rounded bg-paper-3" />
        </Card>
      )}

      {article && (
        <Card className="space-y-5 p-6 sm:p-8">
          <header className="space-y-3">
            {article.category && (
              <span className="inline-block rounded-full bg-accent-soft px-2.5 py-1 text-xs font-semibold text-accent-strong">
                {article.category.name}
              </span>
            )}
            <h1 className="font-display text-2xl font-bold leading-snug tracking-tight text-ink">{article.title}</h1>
            <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
              <span className="font-medium text-ink-2">{article.source_name || 'Không rõ nguồn'}</span>
              {approved && <><span>·</span><span>Chuyên gia duyệt ngày {approved}</span></>}
            </div>
          </header>

          {article.content ? (
            <article className="text-[15px] leading-relaxed text-ink-2">
              <MarkdownText text={article.content} />
            </article>
          ) : (
            <p className="text-sm italic text-muted">Bài viết này chưa có nội dung văn bản.</p>
          )}

          {article.source_url && (
            <a
              href={article.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-9 items-center gap-1.5 rounded-sm bg-paper-2 px-3 py-1.5 text-xs font-semibold text-accent-strong shadow-hairline hover:bg-accent-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
            >
              <ExternalLink size={14} />
              Xem bài gốc
            </a>
          )}

          <p className="border-t border-paper-3 pt-4 text-xs text-muted">
            NutriSmart chỉ hỗ trợ tham khảo, không thay thế chẩn đoán hay tư vấn của bác sĩ.
          </p>
        </Card>
      )}
    </div>
  );
}
