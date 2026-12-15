import { Link } from 'react-router-dom';
import SourceButton from './SourceButton.jsx';

export default function DiaryTraining({data,error,normalExercise,date,today}) {
  const state=data?.training;
  const session=state?.session;
  return <section className="space-y-3 rounded-lg bg-paper-2 p-4 shadow-card" aria-label="Bài tập trong ngày">
    <div className="flex flex-wrap justify-between gap-2"><h2 className="font-bold">Bài tập trong ngày · {date}</h2><Link className="font-semibold text-accent-strong underline" to="/training">{today?'Mở luyện tập':'Xem lịch luyện tập'}</Link></div>
    {error?<p role="status" className="text-warning-strong">Chưa tải được chi tiết bài tập. Hãy thử tải lại trang.</p>:data===null?<p>Đang tải bài tập…</p>:state?<>
      <p className="text-sm text-ink-2">{state.replacement_notice}</p>
      <p className="font-semibold">{state.label} · {state.sets_done}/{state.sets_total} hiệp</p>
      {session?<><p className="text-sm">{session.focus} · Dự kiến {session.minutes} phút · ~{Math.round(session.kcal)} kcal</p>
        <ul className="divide-y divide-rule-2">{session.exercises.map(move=><li key={move.id} className="flex justify-between gap-3 py-2 text-sm"><span><strong>{move.name}</strong><span className="block text-muted">{move.sets.map(s=>s.reps).join(' / ')}</span></span><span>{move.sets_done}/{move.sets.length} hiệp</span></li>)}</ul>
      </>:<p>Ngày nghỉ theo lịch nâng cao.</p>}
      <p className="text-xs text-muted">{state.logged?'Buổi tập đã ghi vào Nhật ký.':'Chưa chốt buổi tập vào Nhật ký.'} Kcal thực tế lấy từ danh sách vận động bên dưới; không cộng thêm kcal dự kiến.</p>
      <details><summary className="cursor-pointer text-sm">Nguồn vận động</summary><div className="mt-2 flex flex-wrap gap-2">{state.sources.map(id=><SourceButton key={id} sourceId={id} />)}</div></details>
    </>:normalExercise?<p className="text-sm">Vận động thường: {typeof normalExercise==='string'?normalExercise:normalExercise.name} {typeof normalExercise==='object'&&<>· {normalExercise.duration_min || 0} phút · ~{Math.round(normalExercise.calories_kcal || 0)} kcal dự kiến</>}.</p>:<p className="text-sm text-muted">Chưa có lịch bài tập cho ngày này. Bạn có thể ghi hoạt động thực tế bên dưới.</p>}
  </section>;
}
