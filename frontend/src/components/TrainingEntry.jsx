// Lối vào "Nâng cao" ngay tại mục Vận động của lộ trình: hỏi trước khi tạo, không tự bật.
import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Dumbbell } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';

export default function TrainingEntry() {
  const { tr } = usePageTranslation();
  const navigate = useNavigate();
  const [active, setActive] = useState(null);
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    let alive = true;
    api.training().then((data) => alive && setActive(data.active)).catch(() => {});
    return () => { alive = false; };
  }, []);

  if (active === null) return null;
  return (
    <div className="mt-3 flex justify-end">
      {active ? (
        <Link to="/training" className="inline-flex min-h-11 items-center gap-2 rounded-full bg-accent-soft px-4 text-sm font-bold text-accent-strong">
          <Dumbbell size={15} />{tr('Xem buổi tập nâng cao hôm nay')}
        </Link>
      ) : (
        <button type="button" onClick={() => setAsking(true)}
          className="inline-flex min-h-11 items-center gap-2 rounded-full border border-accent-strong px-4 text-sm font-bold text-accent-strong hover:bg-accent-soft">
          <Dumbbell size={15} />{tr('Tập nâng cao')} ›
        </button>
      )}
      {asking && (
        <div role="dialog" aria-modal="true" aria-label={tr('Tạo lộ trình luyện tập nâng cao?')} className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4">
          <div className="w-full max-w-md space-y-3 rounded-lg bg-paper-2 p-5 shadow-lg">
            <h2 className="font-display text-lg font-bold text-ink">{tr('Tạo lộ trình luyện tập nâng cao?')}</h2>
            <p className="text-sm text-ink-2">{tr('Lịch tập được xếp theo mục tiêu trong hồ sơ của bạn. Ở bước sau bạn chọn nhóm cơ, hình thức tập và số buổi.')}</p>
            <p className="text-xs text-muted">{tr('Tham gia là tùy chọn. Khi bật, luyện tập nâng cao thay thế vận động thường và cần hoàn thành các bài để tính đạt ngày. Có thể tắt; buổi đã ghi vẫn giữ trong Nhật ký.')}</p>
            <div className="flex justify-end gap-2">
              <button type="button" className="min-h-11 rounded-sm px-4 text-sm font-semibold text-ink-2" onClick={() => setAsking(false)}>{tr('Để sau')}</button>
              <button type="button" className="min-h-11 rounded-sm bg-accent-strong px-4 text-sm font-bold text-paper" onClick={() => navigate('/training')}>{tr('Tạo lộ trình')}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
