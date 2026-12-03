import { useEffect, useState } from 'react';
import { api } from './api.js';
import { usePageTranslation } from './pageTranslations.js';

const cache = new Map();
const pending = new Map();
let tail = Promise.resolve();
function getTranslation(article, lang, part) {
  const key = JSON.stringify([article.id, article.approved_at, article.title, article.summary, lang, part]);
  if (cache.has(key)) return Promise.resolve(cache.get(key));
  if (pending.has(key)) return pending.get(key);
  const job = tail.catch(() => {}).then(() => part === 'staff-title' ? api.pendingTitleTranslation(article.id, lang) : api.articleTranslation(article.id, lang, part));
  tail = job.catch(() => {});
  pending.set(key, job);
  job.then(value => { cache.set(key, value); if (cache.size > 100) cache.delete(cache.keys().next().value); }, () => {}).finally(() => pending.delete(key));
  return job;
}
export function useArticleTranslation(article, part = 'preview') {
  const { lang, tr } = usePageTranslation();
  const [result, setResult] = useState(null);
  const id = article?.id;
  const revision = article?.approved_at;
  useEffect(() => {
    let alive = true;
    if (!id || !['en','zh'].includes(lang)) return;
    getTranslation(article, lang, part).then(
      data => { if (alive) setResult({ id, lang, part, revision, data }); },
      () => { if (alive) setResult({ id, lang, part, revision, error: true }); }
    );
    return () => { alive = false; };
  }, [id, revision, lang, part]);
  const wanted = Boolean(id && ['en','zh'].includes(lang));
  const current = wanted && result?.id === id && result?.lang === lang && result?.part === part && result?.revision === revision ? result : null;
  const data = current?.data?.machine_translated ? current.data : null;
  return { data, lang, note: !wanted ? '' : data ? tr('Bản dịch tự động — chưa được chuyên gia kiểm tra.') : current?.error ? tr('Chưa dịch được. Đang hiển thị bản gốc.') : tr('Đang dịch bài viết; đang hiển thị bản gốc.') };
}
