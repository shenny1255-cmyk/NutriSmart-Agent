import { usePageTranslation } from '../lib/pageTranslations.js';
import {useState,useEffect} from 'react';
import {Footprints,Loader2,RefreshCw,CheckCircle2,AlertCircle} from 'lucide-react';
import {api} from '../lib/api.js';
export default function StepEntry({onSaved}) {
  const { tr } = usePageTranslation();
  const [stepInput, setStepInput] = useState('');
  const [stepSaving, setStepSaving] = useState(false);
  const [stepFeedback, setStepFeedback] = useState(null);
  const [stepFeedbackType, setStepFeedbackType] = useState(null);

  useEffect(()=>{api.todayActivity().then(r=>setStepInput(String(r.steps || 0))).catch(()=>{});},[]);
  const handleUpdateSteps = async (e) => {
    e.preventDefault();
    const val = Number(stepInput);
    if (!stepInput.trim() || !Number.isInteger(val) || val < 0 || val > 100000) {
      setStepFeedback(tr("Vui lòng nhập số bước hợp lệ từ 0 đến 100.000."));
      setStepFeedbackType('error');
      return;
    }
    setStepSaving(true);
    setStepFeedback(null);
    try {
      const res = await api.syncActivity({ steps: val, replace: true });
      onSaved();
      const ex = res?.plan_exercise;
      if (ex?.reason === 'AUTO_CHECKED') {
        setStepFeedback(`Đã đạt ${Math.round(ex.actual_kcal)} kcal và tự hoàn thành mục vận động trong Lộ trình.`);
        setStepFeedbackType('success');
      } else if (ex?.checked) {
        setStepFeedback(`Đã lưu ${Math.round(res.calories_burned)} kcal. Mục vận động trong Lộ trình đã hoàn thành.`);
        setStepFeedbackType('success');
      } else if (ex?.reason === 'BELOW_TARGET') {
        setStepFeedback(`Đã lưu ${Math.round(res.calories_burned)} kcal. Còn thiếu ${Math.ceil(ex.remaining_kcal)} kcal để tự hoàn thành mục vận động.`);
        setStepFeedbackType('info');
      } else if (ex?.reason === 'CHECKIN_CLOSED' || ex?.reason === 'PROGRAM_INACTIVE') {
        setStepFeedback(`Đã lưu ${Math.round(res.calories_burned)} kcal; đợt lộ trình hiện không nhận thay đổi.`);
        setStepFeedbackType('info');
      } else {
        setStepFeedback(`Đã cập nhật ${val.toLocaleString()} bước (${Math.round(res.calories_burned)} kcal tiêu hao).`);
        setStepFeedbackType('success');
      }
    } catch (err) {
      setStepFeedback(typeof err.detail === 'string' ? err.detail : tr("Không thể cập nhật bước chân. Vui lòng thử lại."));
      setStepFeedbackType('error');
    } finally {
      setStepSaving(false);
    }
  };

return (
      <section className="glass-card rounded-xl p-4 sm:p-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-orange-500/15 text-orange-500">
              <Footprints size={20} />
            </span>
            <div>
              <h2 className="font-display text-base font-semibold text-ink">{tr("Ghi nhận bước chân hôm nay")}</h2>
              <p className="text-xs text-ink-2 mt-0.5">{tr("Xem số bước trên điện thoại (Apple Health, Samsung Health, Google Fit) rồi nhập vào đây để tự tính calo tiêu hao và cập nhật Lộ trình.")}{' '}</p>
            </div>
          </div>

          <form onSubmit={handleUpdateSteps} className="flex flex-wrap items-center gap-2 sm:shrink-0">
            <div className="relative">
              <input
                type="number"
                min="0"
                max="100000"
                inputMode="numeric"
                value={stepInput}
                onChange={(e) => setStepInput(e.target.value)}
                placeholder={tr("Số bước (VD: 7500)")} aria-label={tr("Bước chân")}
                className="min-h-10 w-52 pr-14 rounded-md border border-rule-2 bg-paper-2 pl-3 py-1.5 text-sm font-medium text-ink placeholder:text-muted focus:border-accent-strong focus:outline-none focus:ring-1 focus:ring-accent-strong"
              />
              <span className="pointer-events-none absolute right-3 top-2.5 text-xs text-muted">{tr("bước")}</span>
            </div>
            <button
              type="submit"
              disabled={stepSaving}
              className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-md bg-accent-strong px-4 py-1.5 text-sm font-semibold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
            >
              {stepSaving ? (
                <>
                  <Loader2 size={15} className="animate-spin" />
                  <span>{tr("Đang lưu...")}</span>
                </>
              ) : (
                <>
                  <RefreshCw size={15} />
                  <span>{tr("Cập nhật")}</span>
                </>
              )}
            </button>
          </form>
        </div>

        {stepFeedback && (
          <div
            className={`mt-3 flex items-start gap-2 rounded-md px-3 py-2 text-xs font-medium ${
              stepFeedbackType === 'success'
                ? 'bg-accent-soft text-accent-strong'
                : stepFeedbackType === 'info'
                ? 'bg-info-soft text-info'
                : 'bg-danger-soft text-danger'
            }`}
          >
            {stepFeedbackType === 'success' ? (
              <CheckCircle2 size={15} className="mt-0.5 shrink-0" />
            ) : (
              <AlertCircle size={15} className="mt-0.5 shrink-0" />
            )}
            <span>{stepFeedback}</span>
          </div>
        )}
      </section>

);
}
