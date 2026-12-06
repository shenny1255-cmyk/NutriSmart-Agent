import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { Alert, Btn, Card } from '../components/ui.jsx';

const GOALS = { LOSE_WEIGHT: 'Giảm cân', GAIN_WEIGHT: 'Tăng cân', GAIN_MUSCLE: 'Tăng cơ' };
const LEVELS = { GREEN: 'Xanh', YELLOW: 'Vàng', RED: 'Đỏ' };

// Expert duyệt lại yêu cầu đổi thời gian lộ trình (người dùng vẫn chạy lộ trình cũ trong lúc chờ).
export default function ExpertDurationRequests() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const [notes, setNotes] = useState({});

  const load = () => api.durationRequests().then(setRows).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function act(id, approve) {
    setError('');
    try {
      if (approve) await api.approveDuration(id, notes[id] || '');
      else await api.rejectDuration(id, notes[id] || '');
      load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="space-y-4">
      <header>
        <h1 className="font-display text-2xl font-bold text-ink sm:text-3xl">Duyệt đổi thời gian lộ trình</h1>
        <p className="mt-1 text-base text-ink-2">Người dùng giữ nguyên mục tiêu, chỉ đổi thời gian. Từ chối cần nhập lý do.</p>
      </header>
      {error && <Alert tone="danger">{error}</Alert>}
      {rows && rows.length === 0 && <p className="rounded-md bg-paper-2 p-4 text-sm text-ink-2">Không có yêu cầu nào đang chờ.</p>}
      {(rows || []).map((row) => (
        <Card key={row.series_id} className="space-y-3 p-4 text-sm">
          <p className="font-semibold text-ink">
            {GOALS[row.goal] || row.goal}: {row.start_weight_kg} → {row.target_weight_kg} kg · hiện tại {row.current_weight_kg} kg
          </p>
          <p className="text-ink-2">
            Thời gian cũ: {row.old_goal_weeks ?? '?'} tuần · Còn lại theo yêu cầu: <b>{row.requested_remaining_weeks} tuần</b> · Mức cảnh báo: {LEVELS[row.risk_level] || row.risk_level}
          </p>
          <textarea rows={2} value={notes[row.series_id] || ''} maxLength={1000} placeholder="Ghi chú / lý do (bắt buộc khi từ chối)"
            onChange={(e) => setNotes((n) => ({ ...n, [row.series_id]: e.target.value }))}
            className="w-full rounded-md border border-rule-2 bg-paper p-2" />
          <div className="flex justify-end gap-2">
            <Btn variant="danger-subtle" disabled={!(notes[row.series_id] || '').trim()} onClick={() => act(row.series_id, false)}>Từ chối</Btn>
            <Btn variant="primary" onClick={() => act(row.series_id, true)}>Duyệt</Btn>
          </div>
        </Card>
      ))}
    </div>
  );
}
