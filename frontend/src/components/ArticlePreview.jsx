// Xem trước bài đúng như người đọc thấy (cùng bộ dựng bài với trang đọc), không hiện chữ thô hay đoạn kỹ thuật.
import { mediaUrl } from '../lib/api.js';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import ArticleBody, { CategoryCover, isSystemImage, parseArticle } from './ArticleBody.jsx';

export default function ArticlePreview({ article, categoryName }) {
  const { trAdmin } = useAdminTranslation();
  const parsed = parseArticle(article.content || '');
  const cover = isSystemImage(article.cover_image_url) ? article.cover_image_url : null;
  // Mã kho nguồn nội bộ không có nghĩa với người đọc.
  const source = article.source_organization
    || (/^Kho nguồn nội bộ/.test(article.source_name || '') ? 'HealthyRoute' : article.source_name);

  return (
    <article className="space-y-4 [overflow-wrap:anywhere]">
      <p className="text-sm font-bold uppercase tracking-wider text-accent-strong">{trAdmin(categoryName || 'Kiến thức chung')}</p>
      <h2 className="font-display text-2xl font-bold tracking-tight text-ink">{article.title}</h2>
      {article.summary && <p className="text-lg leading-relaxed text-ink-2">{article.summary}</p>}
      <p className="border-y border-rule-2 py-3 text-sm text-ink-2">
        {trAdmin('Tác giả:')} <strong>{article.author_name || trAdmin('Chưa rõ')}</strong>
        {' · '}{trAdmin('Nguồn:')} <strong>{source || trAdmin('Chưa rõ')}</strong>
      </p>
      <figure className="space-y-2">
        {cover
          ? <img src={mediaUrl(cover)} alt="" className="w-full rounded-lg bg-paper-3" />
          : <CategoryCover name={categoryName} className="aspect-[2/1] w-full rounded-lg" />}
        {cover && article.image_credit && <figcaption className="text-sm text-ink-2">{article.image_credit}</figcaption>}
      </figure>
      <div className="nutri-article-body space-y-5 leading-[1.8] text-ink-2">
        <ArticleBody blocks={parsed.blocks} credit={article.image_credit} coverSrc={cover} />
      </div>
    </article>
  );
}
