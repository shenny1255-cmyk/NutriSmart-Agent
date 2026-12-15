import { useEffect,useState } from 'react';
import { api } from '../lib/api.js';
import SourceButton from './SourceButton.jsx';

export default function MealSkipWarning({refreshKey,onChange}) {
  const [state,setState]=useState(null);
  const [error,setError]=useState(false);
  useEffect(()=>{
    let live=true;
    api.mealSkipSafety().then(s=>{if(live){setState(s);setError(false);onChange?.(s);}}).catch(()=>{if(live)setError(true);});
    return ()=>{live=false;};
  },[refreshKey,onChange]);
  if(error) return <p role="status" className="text-sm text-warning-strong">Chưa tải được cảnh báo bỏ bữa. Vui lòng tải lại trang; máy chủ vẫn kiểm tra giới hạn khi thao tác.</p>;
  if(!state || state.level==='NONE') return null;
  return <section role="alert" aria-label="Cảnh báo bỏ bữa" className={`space-y-2 rounded-lg border p-4 text-sm ${state.level==='RED'?'border-danger bg-danger-soft text-danger':'border-warning-strong bg-warning-soft text-warning-strong'}`}>
    <h3 className="font-bold">{state.level==='RED'?'Cảnh báo đỏ · Tạm khóa bỏ thêm bữa':'Cảnh báo cam · Bỏ bữa liên tiếp'}</h3>
    <p>{state.message}</p>
    <p>Bạn vẫn có thể ghi món đã ăn hoặc sửa dấu bỏ bữa ghi nhầm. Không đánh dấu đã ăn chỉ để mở khóa.</p>
    <details><summary className="cursor-pointer font-semibold">Vì sao có cảnh báo? · Xem nguồn</summary>
      <div className="mt-2 space-y-2"><p>{state.medical_note}</p><p>{state.policy_note}</p>{state.source_ids.map(id=><SourceButton key={id} sourceId={id} />)}<a className="block font-semibold underline" href="https://www.niddk.nih.gov/health-information/diabetes/overview/preventing-problems/low-blood-glucose-hypoglycemia" target="_blank" rel="noreferrer">NIDDK · Đọc tài liệu gốc</a></div>
    </details>
  </section>;
}
