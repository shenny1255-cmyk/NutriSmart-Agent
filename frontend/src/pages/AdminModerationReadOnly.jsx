import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { Alert, Btn, Card, Modal } from '../components/ui.jsx';

// Trang quản trị chỉ gọi GET; mọi quyết định chuyên môn vẫn nằm trong khu vực EXPERT.
export default function AdminModerationReadOnly({kind}) {
  const {lang, tr} = usePageTranslation();
  const t = (vi,en,zh) => ({vi,en,zh})[lang] || vi;
  const [rows,setRows] = useState([]);
  const [error,setError] = useState('');
  const [loading,setLoading] = useState(true);
  const [preview,setPreview] = useState(null);
  const [opening,setOpening] = useState(null);
  const articles = kind === 'articles';
  useEffect(() => {
    let active = true;
    setLoading(true); setError(''); setRows([]); setPreview(null);
    (articles ? api.pendingDocs() : api.expertChatFlags('PENDING'))
      .then(data => {if(active) setRows(data || []);})
      .catch(err => {if(active) setError(err.message);})
      .finally(() => {if(active) setLoading(false);});
    return () => {active=false;};
  },[articles]);
  async function openDocument(id) {
    setOpening(id); setError('');
    try {setPreview(await api.previewDoc(id));} catch(err) {setError(err.message);} finally {setOpening(null);}
  }
  return <main className="mx-auto max-w-5xl space-y-4">
    <h1 className="text-2xl font-bold">{articles ? t('Bài viết chờ duyệt','Articles awaiting review','待审核文章') : t('AI bị báo cáo','Flagged AI responses','被举报的AI回答')}</h1>
    <p className="rounded-md bg-accent-soft p-4 text-sm">{t('Chế độ chỉ đọc. Chỉ chuyên viên được duyệt bài viết hoặc xử lý báo cáo AI.','Read-only. Only experts can approve articles or resolve AI reports.','只读模式。仅专家可批准文章或处理AI举报。')}</p>
    {error && <Alert tone="danger">{error}</Alert>}
    {loading && <p>{t('Đang tải…','Loading…','正在加载…')}</p>}
    {!loading && !rows.length && <Card className="p-6">{t('Không có nội dung đang chờ xử lý.','No content awaiting review.','暂无待处理内容。')}</Card>}
    {rows.map(row => <Card key={row.id} className="space-y-3 p-5">
      {articles ? <>
        <h2 className="font-bold">{row.title}</h2>
        <p className="text-sm text-muted">{row.source_name}</p>
        <Btn disabled={opening !== null} onClick={() => openDocument(row.id)}>{t('Xem nội dung','Read content','查看内容')}</Btn>
      </> : <>
        <p className="text-xs text-muted">{row.reason}</p>
        <h2 className="font-semibold">{t('Câu hỏi','Question','问题')}</h2>
        <p className="whitespace-pre-wrap break-words">{row.user_question || '—'}</p>
        <h2 className="font-semibold">{t('Câu trả lời AI','AI response','AI回答')}</h2>
        <p className="whitespace-pre-wrap break-words">{row.ai_answer}</p>
        {row.user_note && <p className="whitespace-pre-wrap rounded-md bg-paper-3 p-3">{row.user_note}</p>}
      </>}
    </Card>)}
    <Modal open={Boolean(preview)} onClose={() => setPreview(null)} title={preview?.title || ''} motion closeLabel={tr('Đóng')} panelClassName="sm:max-w-3xl"
      footer={<Btn onClick={() => setPreview(null)}>{tr('Đóng')}</Btn>}>
      <p className="whitespace-pre-wrap break-words">{preview?.raw_text}</p>
    </Modal>
  </main>;
}
