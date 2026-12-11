// Luyện tập nâng cao: thiết lập, lịch tuần, bài hôm nay, từng bài có hình minh họa và số hiệp.
import { useEffect, useState } from 'react';
import { Check } from 'lucide-react';
import { api } from '../lib/api.js';
import { Alert, Btn } from '../components/ui.jsx';
import ExerciseFigure from '../components/ExerciseFigure.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';

const FORMS = [['weight', 'Tập với tạ, máy'], ['calisthenics', 'Tự trọng (calisthenics)'], ['cardio', 'Cardio (tim mạch)']];
const GROUPS = [['chest', 'Ngực'], ['back', 'Lưng'], ['shoulders', 'Vai'], ['arms', 'Tay'], ['legs', 'Chân'], ['glutes', 'Mông'], ['core', 'Cơ trung tâm']];
const LEVELS = [['beginner', 'Mới tập'], ['intermediate', 'Trung cấp'], ['advanced', 'Thành thạo']];
const EQUIPMENT = [['gym', 'Phòng gym'], ['home', 'Tạ tại nhà'], ['none', 'Không dụng cụ']];
const GOALS = { LOSE_WEIGHT: 'Giảm cân', MAINTAIN: 'Duy trì cân nặng', GAIN_MUSCLE: 'Tăng cơ', GAIN_WEIGHT: 'Tăng cân', MEDICAL: 'Theo bệnh lý' };
const WEEKDAYS = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ nhật'];
const DEFAULTS = { forms: ['weight'], priority_groups: [], level: 'beginner', days_per_week: 3, equipment: 'gym' };
const card = 'rounded-lg border border-rule-2 bg-paper-2 p-4';

function Chips({ title, options, selected, onPick, tr }) {
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-bold text-ink">{tr(title)}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map(([value, label]) => {
          const on = selected.includes(value);
          return (
            <button key={value} type="button" aria-pressed={on} onClick={() => onPick(value)}
              className={`min-h-11 rounded-full border px-4 text-sm font-semibold ${on ? 'border-accent-strong bg-accent-strong text-paper' : 'border-rule-2 text-ink-2 hover:bg-paper-3'}`}>
              {tr(label)}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

function Setup({ data, onSave, onCancel, busy, tr, trf }) {
  const [form, setForm] = useState(data.settings || DEFAULTS);
  const set = (key, value) => setForm((old) => ({ ...old, [key]: value }));
  const toggle = (key, value, max) => set(key, form[key].includes(value) ? form[key].filter((v) => v !== value) : [...form[key], value].slice(-max));
  const days = Math.min(form.days_per_week, data.max_days);
  return (
    <form className={`${card} space-y-5`} onSubmit={(e) => { e.preventDefault(); onSave({ ...form, days_per_week: days }); }}>
      <p className="text-sm text-ink-2"><strong>{tr('Mục tiêu từ hồ sơ')}:</strong> {tr(GOALS[data.goal] || data.goal)}</p>
      <Chips title="Hình thức tập (chọn 1–2)" options={FORMS} selected={form.forms} onPick={(v) => toggle('forms', v, 2)} tr={tr} />
      <Chips title="Nhóm cơ ưu tiên (không bắt buộc)" options={GROUPS} selected={form.priority_groups} onPick={(v) => toggle('priority_groups', v, 7)} tr={tr} />
      <Chips title="Trình độ" options={LEVELS} selected={[form.level]} onPick={(v) => set('level', v)} tr={tr} />
      <Chips title="Số buổi mỗi tuần" options={[3, 4, 5, 6, 7].filter((n) => n <= data.max_days).map((n) => [n, String(n)])} selected={[days]} onPick={(v) => set('days_per_week', v)} tr={tr} />
      <Chips title="Dụng cụ" options={EQUIPMENT} selected={[form.equipment]} onPick={(v) => set('equipment', v)} tr={tr} />
      {data.conditions.length > 0 && (
        <p className="rounded-md bg-warning-soft p-3 text-sm text-warning-strong">
          {trf('Hồ sơ của bạn có bệnh nền: app bỏ bài rủi ro, không tập đến kiệt sức và tối đa {0} buổi mỗi tuần. Hãy hỏi bác sĩ trước khi tập.', data.max_days)}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        {onCancel && <Btn variant="ghost" onClick={onCancel}>{tr('Hủy')}</Btn>}
        <button type="submit" disabled={busy || !form.forms.length} className="min-h-11 rounded-sm bg-accent-strong px-5 text-sm font-bold text-paper disabled:opacity-45">
          {tr(data.active ? 'Cập nhật lộ trình' : 'Tạo lộ trình')}
        </button>
      </div>
    </form>
  );
}

export default function Training() {
  const { tr, trf } = usePageTranslation();
  const [data, setData] = useState(null);
  const [editing, setEditing] = useState(false);
  const [day, setDay] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.training().then(setData).catch((e) => setError(e.message || 'Không tải được lịch tập.'));
  }, []);

  async function run(action) {
    setBusy(true);
    setError('');
    try {
      const next = await action();
      setData(next || await api.training());
      return true;
    } catch (e) {
      setError(e.message || 'Không lưu được. Thử lại sau.');
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (!data) return error ? <Alert>{tr(error)}</Alert> : <p className="text-sm text-muted">{tr('Đang tải…')}</p>;

  const heading = (
    <div>
      <h1 className="font-display text-2xl font-bold text-ink">{tr('Luyện tập nâng cao')}</h1>
      <p className="text-sm text-ink-2">{tr('Tùy chọn. Gợi ý chung, không thay thế tư vấn y tế.')}</p>
    </div>
  );

  if (!data.active || editing) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        {heading}
        {error && <Alert>{tr(error)}</Alert>}
        <Setup data={data} busy={busy} tr={tr} trf={trf} onCancel={editing ? () => setEditing(false) : null}
          onSave={async (settings) => { if (await run(() => api.saveTraining(settings))) { setEditing(false); setDay(null); } }} />
      </div>
    );
  }

  const shown = data.week.find((d) => d.weekday === (day ?? data.today_weekday)) || data.week[0];
  const isToday = shown.weekday === data.today_weekday;
  const doneOf = (move) => (isToday ? Math.min(data.done[move.id] || 0, move.sets.length) : 0);
  const totalDone = shown.exercises.reduce((sum, move) => sum + doneOf(move), 0);

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        {heading}
        <div className="flex gap-2">
          <Btn variant="ghost" onClick={() => setEditing(true)}>{tr('Chỉnh lịch')}</Btn>
          <Btn variant="ghost" disabled={busy} onClick={() => {
            if (window.confirm(tr('Tắt luyện tập nâng cao? Các buổi đã ghi trong Nhật ký vẫn được giữ.'))) {
              run(async () => { await api.stopTraining(); return null; });
            }
          }}>{tr('Tắt luyện tập')}</Btn>
        </div>
      </div>
      {error && <Alert>{tr(error)}</Alert>}

      <div className="grid grid-cols-2 gap-3">
        <div className={card}><p className="text-xs text-muted">{tr('Buổi tuần này')}</p><p className="text-2xl font-bold text-ink">{data.done_weekdays.length}/{data.week.length}</p></div>
        <div className={card}><p className="text-xs text-muted">{tr('Calo đã đốt tuần này')}</p><p className="text-2xl font-bold text-ink">{data.week_kcal} <span className="text-sm">kcal</span></p></div>
      </div>

      <div className="flex gap-2 overflow-x-auto pb-1">
        {data.week.map((d) => (
          <button key={d.weekday} type="button" aria-pressed={d.weekday === shown.weekday} onClick={() => { setDay(d.weekday); setOpenId(null); }}
            className={`min-h-16 min-w-32 shrink-0 rounded-md border p-2 text-left ${d.weekday === shown.weekday ? 'border-accent-strong bg-accent-soft' : 'border-rule-2 bg-paper-2'}`}>
            <span className="flex items-center gap-1 text-xs font-bold text-accent-strong">
              {tr(WEEKDAYS[d.weekday])}{d.weekday === data.today_weekday && ` · ${tr('Hôm nay')}`}{data.done_weekdays.includes(d.weekday) && <Check size={13} />}
            </span>
            <span className="block text-sm font-semibold text-ink">{tr(d.focus)}</span>
          </button>
        ))}
      </div>

      {!data.today && day === null && <p className={`${card} text-sm text-ink-2`}>{tr('Hôm nay là ngày nghỉ. Bạn có thể xem trước buổi khác.')}</p>}

      <section className={`${card} space-y-3`}>
        <div>
          <h2 className="font-display text-lg font-bold text-ink">{tr(WEEKDAYS[shown.weekday])} · {tr(shown.focus)}</h2>
          <p className="text-sm text-muted">{trf('{0} bài · khoảng {1} phút · ~{2} kcal', shown.exercises.length, shown.minutes, shown.kcal)}</p>
        </div>
        <ul className="divide-y divide-rule-2">
          {shown.exercises.map((move, index) => {
            const key = `${index}-${move.id}`;
            const open = openId === key;
            const done = doneOf(move);
            return (
              <li key={key}>
                <button type="button" aria-expanded={open} onClick={() => setOpenId(open ? null : key)} className="flex w-full items-center gap-3 py-2 text-left">
                  <ExerciseFigure compact pose={move.pose} weighted={move.form === 'weight'} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-ink">{tr(move.name)}</span>
                    <span className="block text-xs text-muted">{tr(FORMS.find(([v]) => v === move.form)[1])}</span>
                  </span>
                  {isToday && <span className={`text-xs font-bold ${done === move.sets.length ? 'text-accent-strong' : 'text-muted'}`}>{done}/{move.sets.length}</span>}
                </button>
                {open && (
                  <div className="space-y-3 pb-4">
                    <ExerciseFigure pose={move.pose} weighted={move.form === 'weight'} alt={tr(move.name)} labels={[tr('Tư thế đầu'), tr('Tư thế cuối')]} />
                    <p className="text-sm text-ink-2">{tr(move.cue)}</p>
                    <ol className="space-y-1">
                      {move.sets.map((set, i) => (
                        <li key={i} className="flex flex-wrap items-center justify-between gap-2 rounded-sm bg-paper-3 px-3 py-2 text-sm">
                          <span className="font-semibold text-ink">{trf('Hiệp {0}', i + 1)} · {tr(set.reps)}</span>
                          <span className="text-ink-2">{set.rir === 0 ? tr('Tập đến kiệt sức (failure)') : set.rir ? trf('Dừng khi còn làm được {0} lần', set.rir) : tr('Nhịp vừa sức')}</span>
                          {isToday && !data.completed_today && (
                            <button type="button" disabled={busy} aria-pressed={i < done}
                              onClick={() => run(() => api.trainingProgress(move.id, i < done ? i : i + 1))}
                              className={`min-h-9 rounded-sm px-3 text-xs font-bold ${i < done ? 'bg-accent-strong text-paper' : 'border border-rule-2 text-ink-2'}`}>
                              {i < done ? tr('Đã xong') : tr('Xong hiệp')}
                            </button>
                          )}
                        </li>
                      ))}
                    </ol>
                    {move.form !== 'cardio' && <p className="text-xs text-muted">{trf('Nghỉ {0} giây giữa các hiệp.', move.rest_seconds)}</p>}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        <p className="text-xs text-muted">{tr('Kiệt sức (failure) là lúc không thể làm thêm một lần đúng kỹ thuật. Đau nhói, chóng mặt hay khó thở thì dừng ngay.')}</p>
        {isToday && (data.completed_today
          ? <p className="rounded-md bg-accent-soft p-3 text-sm font-semibold text-accent-strong">{tr('Buổi hôm nay đã ghi vào Nhật ký.')}</p>
          : <button type="button" disabled={busy || !totalDone} onClick={() => run(api.completeTraining)} className="min-h-11 w-full rounded-sm bg-accent-strong text-sm font-bold text-paper disabled:opacity-45">
              {tr('Hoàn thành buổi tập và ghi vào Nhật ký')}
            </button>)}
      </section>
      <p className="text-xs text-muted">{tr('Danh mục bài tập và hình minh họa do HealthyRoute tự soạn. Số calo là ước tính theo MET và cân nặng.')}</p>
    </div>
  );
}
