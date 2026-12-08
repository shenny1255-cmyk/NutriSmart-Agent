import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { Alert, Btn, Card } from './ui.jsx';
import SourceButton from './SourceButton.jsx';

const GOALS = { LOSE_WEIGHT: 'Giảm cân', GAIN_WEIGHT: 'Tăng cân', GAIN_MUSCLE: 'Tăng cơ', MEDICAL: 'Theo chỉ định y tế', MAINTAIN: 'Duy trì cân nặng' };
const LEVELS = { GREEN: 'Xanh', YELLOW: 'Vàng', RED: 'Đỏ' };

// Tab trong "Duyệt lộ trình AI": người dùng vẫn chạy lịch cũ trong lúc chờ duyệt.
export default function DurationRequests() {
  const { trAdmin } = useAdminTranslation();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const [notes, setNotes] = useState({});
  const [busy, setBusy] = useState(null);

  const load = () => api.durationRequests().then(setRows).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function act(id, approve) {
    setError('');
    setBusy(id);
    try {
      if (approve) await api.approveDuration(id, notes[id] || '');
      else await api.rejectDuration(id, notes[id] || '');
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-2">
        {trAdmin('Người dùng giữ nguyên mục tiêu, chỉ đổi thời gian. Duyệt sẽ giữ các ngày đã qua và cập nhật phần còn lại của chính lộ trình đó. Từ chối cần nhập lý do.')}
      </p>
      {error && <Alert tone="danger">{trAdmin(error)}</Alert>}
      {rows === null && !error && <p className="text-sm text-muted">{trAdmin('Đang tải yêu cầu…')}</p>}
      {rows && rows.length === 0 && <p className="rounded-md bg-paper-2 p-4 text-sm text-ink-2">{trAdmin('Không có yêu cầu nào đang chờ.')}</p>}
      {(rows || []).map((row) => (
        <Card key={row.series_id} className="space-y-3 p-4 text-sm">
          <p className="font-semibold text-ink">
            {trAdmin('Mục tiêu:')} {trAdmin(GOALS[row.goal] || row.goal)} · {row.start_weight_kg} → {row.target_weight_kg} kg
          </p>
          <dl className="grid gap-x-4 gap-y-1 text-ink-2 sm:grid-cols-2">
            <div><dt className="inline">{trAdmin('Cân nặng hiện tại:')} </dt><dd className="inline font-semibold text-ink">{row.current_weight_kg} kg</dd></div>
            <div><dt className="inline">{trAdmin('Thời gian cũ:')} </dt><dd className="inline font-semibold text-ink">{row.old_goal_weeks ?? '?'} {trAdmin('tuần')}</dd></div>
            <div><dt className="inline">{trAdmin('Còn lại theo yêu cầu:')} </dt><dd className="inline font-semibold text-ink">{row.requested_remaining_weeks} {trAdmin('tuần')}</dd></div>
            <div><dt className="inline">{trAdmin('Calo mỗi ngày:')} </dt><dd className="inline font-semibold text-ink">{row.current_kcal_target ?? '—'} → {row.proposed_kcal_target ?? '—'} kcal</dd></div>
            <div><dt className="inline">{trAdmin('Mức cảnh báo:')} </dt><dd className="inline font-semibold text-ink">{trAdmin(LEVELS[row.risk_level] || row.risk_level)}</dd></div>
          </dl>
          <SourceButton sourceId="duration-change" />
          <textarea rows={2} value={notes[row.series_id] || ''} maxLength={1000} placeholder={trAdmin('Ghi chú / lý do (bắt buộc khi từ chối)')}
            onChange={(e) => setNotes((n) => ({ ...n, [row.series_id]: e.target.value }))}
            className="w-full rounded-md border border-rule-2 bg-paper p-2" />
          <div className="flex justify-end gap-2">
            <Btn variant="danger-subtle" disabled={busy === row.series_id || !(notes[row.series_id] || '').trim()} onClick={() => act(row.series_id, false)}>{trAdmin('Từ chối')}</Btn>
            <Btn variant="primary" disabled={busy === row.series_id} onClick={() => act(row.series_id, true)}>{trAdmin('Duyệt')}</Btn>
          </div>
        </Card>
      ))}
    </div>
  );
}
