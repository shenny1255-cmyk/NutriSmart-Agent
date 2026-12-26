import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CalendarPlus } from 'lucide-react';
import { Modal, Btn } from './ui.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';

const CONTENT = {
  PLAN_REQUIRED: {
    title: 'Tạo lộ trình để lưu kcal',
    text: 'Bạn chưa có lộ trình đang hoạt động nên kcal này chưa được lưu. Hãy tạo lộ trình để biết mỗi ngày nên nạp bao nhiêu và theo dõi từng bữa ăn, buổi tập theo mục tiêu của riêng bạn.',
    note: 'Lộ trình mới cần được chuyên gia duyệt trước khi bắt đầu.',
    action: 'Tạo lộ trình',
  },
  PLAN_PENDING_REVIEW: {
    title: 'Lộ trình đang chờ duyệt',
    text: 'Kcal này chưa được lưu. Ngay khi lộ trình được duyệt, bạn có thể ghi bữa ăn và vận động.',
    action: 'Xem lộ trình',
  },
  PLAN_LOCKED: {
    title: 'Lộ trình đang tạm khóa',
    text: 'Kcal này chưa được lưu. Hãy mở Lộ trình để xem việc cần làm để mở khóa.',
    action: 'Xem lộ trình',
  },
};

// Lắng nghe sự kiện do lib/api.js phát ra khi API từ chối lưu kcal.
export default function PlanBlockedModal() {
  const [block, setBlock] = useState(null);
  const navigate = useNavigate();
  const { tr } = usePageTranslation();

  useEffect(() => {
    const onBlocked = (event) => setBlock(event.detail);
    window.addEventListener('plan-blocked', onBlocked);
    return () => window.removeEventListener('plan-blocked', onBlocked);
  }, []);

  const content = CONTENT[block?.code] || CONTENT.PLAN_REQUIRED;
  const close = () => setBlock(null);
  return (
    <Modal open={Boolean(block)} onClose={close} icon={<CalendarPlus size={22} />} title={tr(content.title)}
      footer={<>
        <Btn variant="ghost" size="md" onClick={close}>{tr('Để sau')}</Btn>
        <Btn size="md" onClick={() => { close(); navigate('/plan'); }}>{tr(content.action)}</Btn>
      </>}>
      <p className="text-sm text-ink-2">{tr(content.text)}</p>
      {block?.reason && <p className="mt-2 text-sm font-semibold text-ink">{block.reason}</p>}
      {content.note && <p className="mt-2 text-xs text-muted">{tr(content.note)}</p>}
    </Modal>
  );
}
