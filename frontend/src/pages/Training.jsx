import TrainingTotals from '../components/TrainingTotals.jsx';
import SourceButton from '../components/SourceButton.jsx';
import SourceDisclosure from '../components/SourceDisclosure.jsx';
import { mixWeights, changeMix } from '../lib/trainingMix.js';
import TrainingEnergy from '../components/TrainingEnergy.jsx';
import { PlanExerciseSummary } from '../components/PlanExercise.jsx';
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
  const [form, setForm] = useState(() => { const initial = data.settings || DEFAULTS; return { ...initial, form_weights: mixWeights(initial.forms, initial.form_weights) }; });
  const set = (key, value) => setForm((old) => ({ ...old, [key]: value }));
  const toggle = (key, value, max) => set(key, form[key].includes(value) ? form[key].filter((v) => v !== value) : [...form[key], value].slice(-max));
  const chooseForms = value => setForm(old => {
    const forms = old.forms.includes(value) ? old.forms.filter(v => v !== value) : [...old.forms,value].slice(-2);
    return { ...old, forms, form_weights: mixWeights(forms, old.form_weights) };
  });
  const suggestion = data.recommendations?.[form.equipment] || data.recommendation;
  const label = key => FORMS.find(([value]) => value === key)?.[1] || key;
  const days = Math.min(form.days_per_week, data.max_days);
  return (
    <form className={`${card} space-y-5`} onSubmit={(e) => { e.preventDefault(); onSave({ ...form, days_per_week: days }); }}>
      <p className="text-sm text-ink-2"><strong>{tr('Mục tiêu từ hồ sơ')}:</strong> {tr(GOALS[data.goal] || data.goal)}</p>
      {suggestion && <section className="space-y-2 rounded-lg border border-rule-2 bg-accent-soft p-3">
        <h2 className="font-semibold text-ink">{tr('Đề xuất theo mục tiêu và dụng cụ')}</h2>
        <p className="text-sm font-semibold text-accent-strong">{suggestion.forms.map(key => `${tr(label(key))} ${suggestion.form_weights[key]}%`).join(' · ')}</p>
        <p className="text-sm text-ink-2">{tr(suggestion.reason)}</p>
        <p className="text-xs text-muted">{tr(suggestion.note)}</p>
        <Btn disabled={busy} onClick={() => setForm(old => ({...old, forms:suggestion.forms, form_weights:suggestion.form_weights}))}>{tr('Áp dụng gợi ý')}</Btn>
        <SourceDisclosure><SourceButton sourceId="pa-who" label="Nguồn WHO" /><SourceButton sourceId="pa-strength" label="Nguồn sức mạnh" /></SourceDisclosure>
      </section>}
      <Chips title="Hình thức tập (chọn 1–2)" options={FORMS} selected={form.forms} onPick={chooseForms} tr={tr} />
      {form.forms.length === 2 && <fieldset className="space-y-3 rounded-md bg-paper-3 p-3">
        <legend className="text-sm font-semibold text-ink">{tr('Tỷ lệ thời lượng bài chính')}</legend>
        {form.forms.map(key => <label key={key} className="flex items-center justify-between gap-3 text-sm text-ink-2">{tr(label(key))}<span className="flex items-center gap-2"><input type="number" min="1" max="99" step="1" aria-label={tr(`Tỷ lệ ${label(key)} (%)`)} value={form.form_weights[key]} className="w-20 rounded-md border border-rule-2 bg-paper-2 p-2 text-ink" onChange={e => set('form_weights',changeMix(form.forms,key,e.target.value))} />%</span></label>)}
        <input type="range" min="1" max="99" aria-label={tr('Điều chỉnh tỷ lệ hai hình thức')} value={form.form_weights[form.forms[0]]} className="w-full accent-accent-strong" onChange={e => set('form_weights',changeMix(form.forms,form.forms[0],e.target.value))} />
        <p className="text-xs text-muted">{tr('Tổng 100%. Tính theo thời lượng bài chính dự kiến, không gồm khởi động. Lịch thực tế có thể lệch nhẹ vì số hiệp và bài an toàn.')}</p>
      </fieldset>}
      {form.equipment === 'none' && form.forms.includes('weight') && <p className="text-sm text-danger">{tr('Tập với tạ, máy cần dụng cụ; chọn tạ tại nhà/phòng gym hoặc đổi sang tự trọng.')}</p>}
      <Chips title="Nhóm cơ ưu tiên (không bắt buộc)" options={GROUPS} selected={form.priority_groups} onPick={(v) => toggle('priority_groups', v, 7)} tr={tr} />
      <Chips title="Trình độ" options={LEVELS} selected={[form.level]} onPick={(v) => set('level', v)} tr={tr} />
      <Chips title="Số buổi mỗi tuần" options={[3, 4, 5, 6, 7].filter((n) => n <= data.max_days).map((n) => [n, String(n)])} selected={[days]} onPick={(v) => set('days_per_week', v)} tr={tr} />
      <Chips title="Dụng cụ" options={EQUIPMENT} selected={[form.equipment]} onPick={(v) => set('equipment', v)} tr={tr} />
      {data.conditions.length > 0 && (
        <p className="rounded-md bg-warning-soft p-3 text-sm text-warning-strong">
          {trf('Hồ sơ của bạn có bệnh nền: app bỏ bài rủi ro, không tập đến kiệt sức và tối đa {0} buổi mỗi tuần. Hãy hỏi bác sĩ trước khi tập.', data.max_days)}
        </p>
      )}
      <p className="rounded-md bg-info-soft p-3 text-sm text-info">{tr("Khi tham gia, lịch này thay thế vận động thường của Lộ trình. Cần tập đủ từng hiệp của mọi bài và ghi buổi vào Nhật ký để đạt phần luyện tập trong ngày.")}</p>
      <div className="flex flex-wrap justify-end gap-2">
        {onCancel && <Btn variant="ghost" onClick={onCancel}>{tr('Hủy')}</Btn>}
        <button type="submit" disabled={busy || !form.forms.length || (form.equipment === 'none' && form.forms.includes('weight'))} className="min-h-11 rounded-sm bg-accent-strong px-5 text-sm font-bold text-paper disabled:opacity-45">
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
      if (!e.planBlocked) setError(e.message || 'Không lưu được. Thử lại sau.');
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
        <TrainingEnergy energy={data.energy} />
        <Setup data={data} busy={busy} tr={tr} trf={trf} onCancel={editing ? () => setEditing(false) : null}
          onSave={async (settings) => { if (await run(() => api.saveTraining(settings))) { setEditing(false); setDay(null); } }} />
      </div>
    );
  }

  const shown = data.week.find((d) => d.weekday === (day ?? data.today_weekday)) || data.week[0];
  const isToday = shown.weekday === data.today_weekday;
  const doneOf = (move) => (isToday ? Math.min(data.done[move.id] || 0, move.sets.length) : 0);
  const totalSets = shown.exercises.reduce((sum, move) => sum + move.sets.length, 0);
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
      <p className="rounded-md bg-accent-soft p-3 text-sm text-ink-2">{data.training_status?.replacement_notice} <strong>{data.training_status?.label}</strong></p>
      <TrainingEnergy energy={data.energy} />
      <TrainingTotals totals={data.exercise_totals} />
      <PlanExerciseSummary meta={data.exercise_meta} />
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
                  <ExerciseFigure compact exerciseId={move.catalog_id || move.id} pose={move.pose} weighted={move.form === 'weight'} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold text-ink">{tr(move.name)}</span>
                    <span className="block text-xs text-muted">{tr(move.role === 'WARMUP' ? 'Khởi động · không tính vào tỷ lệ' : FORMS.find(([v]) => v === move.form)[1])}</span>
                  </span>
                  {isToday && <span className={`text-xs font-bold ${done === move.sets.length ? 'text-accent-strong' : 'text-muted'}`}>{done}/{move.sets.length}</span>}
                </button>
                {open && (
                  <div className="space-y-3 pb-4">
                    <ExerciseFigure exerciseId={move.catalog_id || move.id} pose={move.pose} weighted={move.form === 'weight'} alt={tr(move.name)} labels={[tr('Tư thế đầu'), tr('Tư thế cuối')]} />
                    <p className="text-sm text-ink-2">{tr(move.cue)}</p>
                    <ol className="space-y-1">
                      {move.sets.map((set, i) => (
                        <li key={i} className="flex flex-wrap items-center justify-between gap-2 rounded-sm bg-paper-3 px-3 py-2 text-sm">
                          <span className="font-semibold text-ink">{trf('Hiệp {0}', i + 1)} · {tr(set.reps)}</span>
                          <span className="text-ink-2">{set.rir === 0 ? tr('Tập đến kiệt sức (failure)') : set.rir ? trf('Dừng khi còn làm được {0} lần', set.rir) : tr('Nhịp vừa sức')}</span>
                          {isToday && !data.completed_today && (
                            <button type="button" disabled={busy || i > done} aria-pressed={i < done}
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
              {tr(totalDone === totalSets ? 'Hoàn thành buổi tập và ghi vào Nhật ký' : 'Ghi buổi tập một phần vào Nhật ký')}
            </button>)}
      </section>
      <p className="text-xs text-muted">{tr('Danh mục và quy tắc xếp lịch do HealthyRoute biên soạn. Ảnh có ghi nguồn/giấy phép dưới từng bài. Số calo là ước tính theo MET và cân nặng.')}</p>
    </div>
  );
}
