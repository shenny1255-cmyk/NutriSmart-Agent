import { MessageSquareWarning } from 'lucide-react';
import { Btn, Modal } from './ui.jsx';
import MarkdownText from './MarkdownText.jsx';

export const FLAG_REASON_LABELS = {
  INACCURATE: 'Thông tin chưa chính xác',
  UNSAFE_CONDITION: 'Chưa phù hợp bệnh nền / dị ứng',
  MISSING_CITATION: 'Thiếu nguồn trích dẫn tin cậy',
  OTHER: 'Lý do khác',
};

// Trạng thái báo cáo: [nhãn, lớp màu]
export const FLAG_STATUS = {
  PENDING: ['Mới', 'bg-warning-soft text-warning-strong'],
  DRAFT: ['Đang soạn', 'bg-info-soft text-info'],
  SUBMITTED: ['Chờ Admin duyệt', 'bg-info-soft text-info'],
  RETURNED: ['Bị trả lại', 'bg-danger-soft text-danger'],
  RESOLVED: ['Đã đính chính', 'bg-accent-soft text-accent-strong'],
  DISMISSED: ['Đã từ chối', 'bg-paper-3 text-ink-2'],
};

export function Badge({ className, children }) {
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${className}`}>{children}</span>;
}

// Popup "Hội thoại gốc": chỉ câu hỏi của người dùng và câu trả lời đầy đủ của AI.
export function OriginalChatModal({ flag, onClose, trAdmin }) {
  if (!flag) return null;
  return (
    <Modal open onClose={onClose} icon={<MessageSquareWarning size={22} />} title={trAdmin('Hội thoại gốc')}
      footer={<Btn variant="ghost" size="md" onClick={onClose}>{trAdmin('Đóng')}</Btn>}>
      <div className="max-h-[60vh] space-y-3 overflow-y-auto pr-1 text-sm">
        <div className="rounded-md bg-accent-soft/40 p-3">
          <p className="mb-1 text-xs font-bold text-accent-strong">{trAdmin('Câu hỏi của người dùng')}</p>
          <p className="whitespace-pre-wrap text-ink">{flag.user_question || trAdmin('(Không có câu hỏi liền trước)')}</p>
        </div>
        <div className="rounded-md bg-paper-2 p-3 leading-relaxed text-ink">
          <p className="mb-1 text-xs font-bold text-muted">{trAdmin('Câu trả lời đầy đủ của AI')}</p>
          <MarkdownText text={flag.ai_answer} />
        </div>
      </div>
    </Modal>
  );
}
