import SourceButton from './SourceButton.jsx';
import SourceDisclosure from './SourceDisclosure.jsx';

export function TrainingSources({ ids = ['pa-moh-vn', 'pa-who', 'pa-strength'] }) {
  const names = { 'pa-moh-vn': 'Bộ Y tế Việt Nam', 'pa-who': 'WHO: hoạt động thể lực', 'pa-strength': 'ACSM: tập sức mạnh' };
  return <SourceDisclosure title="Nguồn y tế liên quan">
    <div className="flex flex-wrap gap-3">{ids.map(id => <SourceButton key={id} sourceId={id} label={names[id] || 'Xem nguồn'} />)}</div>
    <p className="text-xs text-muted">Nguồn cung cấp nguyên tắc vận động; hình minh họa, cách chia lịch và chỉ tiêu từng hiệp do ứng dụng biên soạn.</p>
  </SourceDisclosure>;
}

export default function TrainingProgressSummary({ summary }) {
  if (!summary) return null;
  return <div className="space-y-2 rounded-lg border border-rule-2 bg-paper-2 p-4 text-sm text-ink-2">
    <h3 className="font-semibold text-ink">Luyện tập trong đợt</h3>
    <p>{summary.completed_days}/{summary.planned_days} buổi hoàn thành · {summary.sets_done}/{summary.sets_total} hiệp · {summary.completion_pct}% chỉ tiêu</p>
    <p>Một phần: {summary.counts?.PARTIAL || 0} · Thiếu chỉ tiêu: {summary.counts?.BELOW_TARGET || 0} · Chưa làm: {summary.counts?.NOT_STARTED || 0}</p>
    <p className="text-xs">{summary.assessment}</p>
    <p className="text-xs">Khi đã tham gia, chưa đạt luyện tập sẽ không được coi là tuân thủ cao để tự điều chỉnh khẩu phần.</p>
    <TrainingSources ids={summary.sources} />
  </div>;
}
