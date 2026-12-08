// Tab "Tạo tài liệu": chỉ soạn / tải bài mới hoặc sửa bài đang mở. Danh sách nằm ở "Kho tài liệu".
import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { FileText, Upload } from 'lucide-react';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { Alert, Card } from '../components/ui.jsx';
import ArticleComposer from '../components/ArticleComposer.jsx';

export default function DocumentCompose() {
  const { trAdmin } = useAdminTranslation();
  const navigate = useNavigate();
  const editing = useLocation().state?.editing || null;
  const [activeTab, setActiveTab] = useState('compose'); // 'compose' | 'upload'
  const [err, setErr] = useState(null);

  function pick(tab) {
    setActiveTab(tab);
    setErr(null);
    if (editing) navigate('/expert/review', { replace: true, state: null });
  }

  const tabClass = (tab) => `inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold transition-all ${
    !editing && activeTab === tab ? 'rounded-md bg-accent-strong text-white shadow-sm' : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
  }`;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">{trAdmin('Tạo tài liệu')}</h1>
        <p className="mt-1 text-base text-ink-2">{trAdmin('Soạn hoặc tải tài liệu có nguồn rõ ràng, kiểm tra lại rồi bấm Gửi duyệt. Admin là người duyệt cuối.')}</p>
      </header>
      {err && <Alert tone="warning">{trAdmin(err)}</Alert>}
      <Card className="p-2 shadow-sm">
        <div className="flex flex-wrap items-center gap-2 border-b border-paper-3 pb-2 text-base font-semibold">
          <button type="button" onClick={() => pick('compose')} className={tabClass('compose')}>
            <FileText size={15} />{trAdmin('Tự viết bài')}</button>
          <button type="button" onClick={() => pick('upload')} className={tabClass('upload')}>
            <Upload size={15} />{trAdmin('Tải file PDF / Word / TXT / MD')}</button>
        </div>
        <div className="p-4">
          <ArticleComposer
            key={editing ? `edit-${editing.id}` : activeTab}
            mode={editing ? 'compose' : activeTab}
            editing={editing}
            onCancel={() => navigate('/expert/library')}
            onDone={(message, status) => navigate('/expert/library', { state: { message, status } })}
            onError={setErr}
          />
        </div>
      </Card>
    </div>
  );
}
