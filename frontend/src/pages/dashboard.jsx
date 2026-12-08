import { useEffect, useMemo, useState } from 'react';
import { LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer, Legend, ReferenceLine, Area, AreaChart } from 'recharts';
import { Target, Flame, Scale, Footprints, Bell, ChevronRight, Utensils } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { vnClock, nextPlannedMeal, hasRunningPlan } from '../lib/dailyOverview.js';

const MOCK = Array.from({ length: 7 }, (_, i) => ({
  day: ['T2','T3','T4','T5','T6','T7','CN'][i],
  kcal_intake: 1800 + Math.round(Math.random() * 500),
  kcal_burned: 300 + Math.round(Math.random() * 300),
}));

// Recharts vẽ SVG attribute nên không nhận var() trực tiếp - đọc token 1 lần từ :root,
// giữ đúng kỷ luật "màu chỉ khai báo ở tokens.css, component chỉ tham chiếu".
function useTokens(names) {
  const [colors,setColors]=useState(()=>Object.fromEntries(names.map(n=>[n,getComputedStyle(document.documentElement).getPropertyValue(n).trim()])));
  useEffect(()=>{const update=()=>{const cs=getComputedStyle(document.documentElement);setColors(Object.fromEntries(names.map(n=>[n,cs.getPropertyValue(n).trim()])));};const observer=new MutationObserver(update);observer.observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});update();return()=>observer.disconnect();},[]);
  return colors;
}

// Use the same UTC+7 day boundary as the tracking and plan APIs.
const getLocalDateString = () => vnClock().date;

export default function Dashboard() {
  const { tr: translate } = usePageTranslation();
  const [data, setData] = useState(MOCK);
  const [offline, setOffline] = useState(false);
  const [activity, setActivity] = useState({ steps: 0, calories_burned: 0 });
  const [showBell, setShowBell] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [currentDate, setCurrentDate] = useState(getLocalDateString());
  const [plan, setPlan] = useState(null);
  // null: chưa biết; false: không có lộ trình đang chạy (chưa tạo, đã hoàn thành hoặc dừng sớm). Không xóa khi làm mới để nút không nhấp nháy.
  const [hasPlan, setHasPlan] = useState(null);
  const planLabel = hasPlan === null ? 'Lộ trình' : hasPlan ? 'Xem lộ trình' : 'Tạo lộ trình';
  const [mealClock, setMealClock] = useState(() => vnClock());
  const nextMeal = nextPlannedMeal(plan, mealClock);

  // Refresh on entry, return to tab, and periodically; failures hide the recommendation.
  useEffect(() => {
    let alive = true, sequence = 0;
    const refresh = () => {
      const requestId = ++sequence;
      setMealClock(vnClock());
      setPlan(null); // Never keep an unverified recommendation while fetching access again.
      api.activePlan().then(result => {
        if (alive && requestId === sequence) { setPlan(result); setHasPlan(hasRunningPlan(result)); }
      }).catch((error) => {
        if (alive && requestId === sequence) { setPlan(null); if (error.status === 404) setHasPlan(false); }
      });
    };
    const onVisible = () => { if (!document.hidden) refresh(); };
    refresh();
    const timer = setInterval(onVisible, 60000);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      alive = false;
      clearInterval(timer);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);

  const fetchSummary = () => {
    api.dailySummary(7)
      .then((result) => {
        setData(result);
        setOffline(false);
      })
      .catch(() => setOffline(true));   // backend chưa chạy → giữ MOCK
  };

  useEffect(() => {
    fetchSummary();
  }, []);

  // Tự động kiểm tra sang ngày mới (0h đêm) hoặc khi chuyển lại tab web -> reset/cập nhật dữ liệu hôm nay
  useEffect(() => {
    const checkDateChange = () => {
      const newToday = getLocalDateString();
      if (newToday !== currentDate) {
        setCurrentDate(newToday);
        fetchSummary();
        api.todayActivity().then(setActivity).catch(() => {});
      }
    };

    const interval = setInterval(checkDateChange, 15000); // kiểm tra mỗi 15 giây
    window.addEventListener('focus', checkDateChange);
    return () => {
      clearInterval(interval);
      window.removeEventListener('focus', checkDateChange);
    };
  }, [currentDate]);

  // Lấy dữ liệu vận động hôm nay từ Mobile/Web (đã sync lên backend)
  useEffect(() => {
    api.todayActivity()
      .then((res) => {
        setActivity(res);

      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    api.notifications().then(setNotifications).catch(() => setNotifications([]));
  }, []);

  const t = useTokens([
    '--color-accent', '--color-warning', '--color-warning-strong', '--color-rule-2',
    '--color-muted', '--color-paper-2', '--color-rule', '--color-ink',
  ]);

  const todayStr = getLocalDateString();
  const todayRecord = data.find((d) => {
    const dayStr = typeof d.day === 'string' ? d.day : String(d.day ?? '');
    return dayStr === todayStr;
  });

  const today = todayRecord ?? {
    day: todayStr,
    daily_calorie_target: data.at(-1)?.daily_calorie_target ?? 2000,
    kcal_intake: 0,
    kcal_burned: 0,
  };
  const target = today.daily_calorie_target ?? 2000;
  // Summary đã cộng toàn bộ nguồn Mobile, nhập tay và lộ trình; activity chỉ làm fallback offline.
  const burnedKcal = Number(offline
    ? (activity.calories_burned || today.kcal_burned || 0)
    : (today.kcal_burned ?? 0));
  const intake = today.kcal_intake ?? 0;
  const remaining = target - intake + burnedKcal;
  const over = remaining < 0;

  // Phần trăm tiến độ nạp calo so với mục tiêu
  const intakePct = Math.min(100, target > 0 ? Math.round((intake / target) * 100) : 0);
  const remainingPct = Math.min(100, target > 0 ? Math.round((Math.abs(remaining) / target) * 100) : 0);

  return (
    <div className="nutri-dashboard space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="space-y-1">
          <p className="text-sm font-semibold text-accent-strong">
          {translate('Sức khỏe mỗi ngày')}
          </p>
          <h1 className="font-display text-3xl font-bold tracking-tight">{translate('Tổng quan')}</h1>
          <p className="text-sm text-muted">{translate('Theo dõi năng lượng, dinh dưỡng và vận động của bạn.')}.</p>
          {offline && (
            <p className="rounded-full bg-warning-soft px-3 py-1 text-xs font-medium text-warning-strong">
              {translate('Chưa kết nối backend - đang hiển thị dữ liệu mẫu')}
            </p>
          )}

        </div>

        {/* Nút chuông thông báo */}
        <div className="nutri-notifications relative">
          <button
            id="btn-notifications"
            onClick={() => setShowBell((v) => !v)}
            className="relative flex h-10 w-10 items-center justify-center rounded-full glass-card text-ink-2 transition-all duration-short ease-out hover:scale-105 hover:text-accent-strong"
            aria-label={translate('Thông báo')}
          >
            <Bell size={20} strokeWidth={2} />
            {notifications.some((item) => !item.is_read) && (
              <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-danger" />
            )}
          </button>
          {showBell && (
            <div className="nutri-notification-popup absolute right-0 top-12 z-dropdown w-72 glass-card rounded-xl p-4 shadow-card">
              <p className="mb-2 text-sm font-semibold uppercase tracking-wide text-ink-2">{translate('Thông báo')}</p>
              {notifications.length === 0 ? (
                <p className="text-sm font-medium text-ink-2">{translate('Chưa có thông báo mới.')}</p>
              ) : (
                <div className="max-h-72 space-y-1 overflow-y-auto">
                  {notifications.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={async () => {
                        if (!item.is_read) {
                          await api.markNotificationRead(item.id).catch(() => null);
                          setNotifications((rows) => rows.map((row) => row.id === item.id ? { ...row, is_read: true } : row));
                        }
                      }}
                      className={`w-full rounded-md p-2 text-left hover:bg-paper-3 ${item.is_read ? 'opacity-70' : 'bg-accent-soft/50'}`}
                    >
                      <span className="block text-sm font-medium text-ink">{item.title}</span>
                      {item.body && <span className="mt-0.5 block text-xs text-ink-2">{item.body}</span>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </header>

      {/* Stats - 1 cột mobile, 4 cột từ md */}
      <div className="nutri-stats grid gap-4">
        <Stat
          icon={Target} label={translate('Mục tiêu cần nạp')}
          value={target} unit="kcal"
          progress={intakePct} progressColor="accent"
        />
        <Stat
          icon={Flame} label={translate('Đã nạp')}
          value={intake} unit="kcal"
          progress={intakePct} progressColor="accent"
        />
        <Stat
          icon={Footprints}
          label={translate('Đã tiêu hao')}
          value={Math.round(burnedKcal)}
          unit="kcal"
          tone="burn"
          hint={
          activity.steps > 0
          ? `${activity.steps.toLocaleString()} ${translate('bước chân')}`
          : undefined
          }
          progress={Math.min(100, target > 0 ? Math.round((burnedKcal / target) * 100) : 0)}
          progressColor="burn"
        />
        <Stat
          icon={Scale}
          label={translate(over ? 'Dư thừa' : 'Còn lại')}
          value={Math.abs(Math.round(remaining))}
          unit="kcal"
          tone={over ? 'warn' : 'ok'}
          hint={over ? translate('Vượt mục tiêu hôm nay') : undefined}
          progress={remainingPct}
          progressColor={over ? 'warn' : 'accent'}
        />
      </div>

      {/* Biểu đồ + Widget gợi ý bữa ăn */}
      <div className="nutri-dashboard-grid grid gap-4">
        <section className="glass-card min-w-0 rounded-xl p-4 sm:p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-base font-semibold">
            {translate('Calo nạp vào / tiêu hao')}{' '}
            <span className="font-body font-medium text-ink-2">
          · {translate('7 ngày')}
          </span>
          </h2>
          </div>
          <ResponsiveContainer width="100%" height={260} minWidth={0}>
            <AreaChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="gradIntake" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={t['--color-accent']} stopOpacity={0.25} />
                  <stop offset="95%" stopColor={t['--color-accent']} stopOpacity={0.0} />
                </linearGradient>
                <linearGradient id="gradBurn" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={t['--color-warning']} stopOpacity={0.2} />
                  <stop offset="95%" stopColor={t['--color-warning']} stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={t['--color-rule-2']} strokeDasharray="4 6" vertical={false} />
              <XAxis
  dataKey="day"
  tickFormatter={(day) => translate(day)}
  fontSize={12}
  tick={{ fill: t['--color-muted'] }}
  tickLine={false}
  axisLine={{ stroke: t['--color-rule'] }}
/>
              <YAxis
                fontSize={12}
                tick={{ fill: t['--color-muted'] }}
                tickLine={false}
                axisLine={false}
                width={52}
              />
              <Tooltip
                labelFormatter={(day) => translate(day)}
                cursor={{ stroke: t['--color-rule'], strokeDasharray: '4 4' }}
                contentStyle={{
                  background: 'rgba(255,255,255,0.85)',
                  backdropFilter: 'blur(12px)',
                  border: `1px solid rgba(255,255,255,0.4)`,
                  borderRadius: '10px',
                  boxShadow: '0 8px 24px rgba(50,100,70,0.12)',
                  fontFamily: 'var(--font-body)',
                  fontSize: 13,
                  color: t['--color-ink'],
                }}
                labelStyle={{ color: t['--color-muted'], marginBottom: 4 }}
              />
              <Legend
                iconType="plainline"
                wrapperStyle={{ fontSize: 13, fontFamily: 'var(--font-body)' }}
              />
              {/* Đường mục tiêu - nhìn phát biết ngày nào Nạp vào vượt mục tiêu */}
              <ReferenceLine
                y={target}
                stroke={t['--color-warning-strong']}
                strokeDasharray="6 4"
                strokeWidth={1.5}
                label={{
                  value: `${translate('Mục tiêu')} ${target} kcal`,
                  position: 'insideTopRight',
                  fill: t['--color-warning-strong'],
                  fontSize: 11,
                  fontFamily: 'var(--font-body)',
                }}
              />
              <Area
                type="monotone"
                dataKey="kcal_intake"
                name={translate('Nạp vào')}
                stroke={t['--color-accent']}
                strokeWidth={2.5}
                fill="url(#gradIntake)"
                dot={false}
                activeDot={{ r: 5, strokeWidth: 2, stroke: '#fff' }}
              />
              <Area
                type="monotone"
                dataKey="kcal_burned"
                name={translate('Tiêu hao')}
                stroke={t['--color-warning']}
                strokeWidth={2.5}
                fill="url(#gradBurn)"
                dot={false}
                activeDot={{ r: 5, strokeWidth: 2, stroke: '#fff' }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </section>

        {/* Gợi ý bữa ăn: cột riêng, không che biểu đồ */}
        <div className="glass-card flex min-w-0 flex-col rounded-xl p-5">
          {nextMeal && (
            <>
              <p className="mb-4 text-sm font-semibold text-ink-2">
                {translate('Gợi ý bữa ăn tiếp theo')}
              </p>
              <div className="flex flex-col items-start gap-3">
                <span className="flex h-20 w-full shrink-0 items-center justify-center rounded-xl bg-accent-soft text-4xl">
                  {nextMeal.emoji}
                </span>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-ink-2">{translate(nextMeal.meal)}</p>
                  <p className="break-words text-base font-bold text-ink">{translate(nextMeal.suggestion)}</p>
                  {nextMeal.kcal != null && <p className="mt-1 text-xs text-muted">{Math.round(nextMeal.kcal)} kcal</p>}
                </div>
              </div>
            </>
          )}
          <Link
            to="/plan"
            className={`${nextMeal ? 'mt-5' : 'my-auto'} flex w-full items-center justify-between rounded-lg bg-accent-soft px-3 py-3 text-sm font-semibold text-accent-strong transition-colors hover:bg-accent/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus`}
            aria-label={translate(planLabel)}
          >
            <span>{translate(planLabel)}</span>
            <ChevronRight size={14} />
          </Link>
        </div>
      </div>
      <section className="glass-card flex flex-wrap items-center justify-between gap-4 rounded-xl p-5">
  <div>
    <h2 className="font-display text-base font-bold">
      {translate('Ghi lại hoạt động hôm nay')}
    </h2>

    <p className="mt-1 text-sm text-muted">
      {translate('Cập nhật bước chân và bữa ăn trong Nhật ký.')}
    </p>
  </div>

  <Link
    to="/diary"
    className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-accent-strong px-4 py-2 text-sm font-semibold text-white hover:opacity-90"
  >
    {translate('Mở Nhật ký')}
    <ChevronRight size={17} />
  </Link>
</section>
    </div>
  );
}

function Stat({ icon: Icon, label, value, unit, tone = 'neutral', hint, progress, progressColor = 'accent' }) {
  const warn = tone === 'warn';
  const burn = tone === 'burn';

  const progressBarColor = {
    accent: 'bg-accent-strong',
    burn: 'bg-orange-400',
    warn: 'bg-warning-strong',
  }[progressColor] || 'bg-accent-strong';

  return (
    <div
      className={[
        'group glass-card rounded-xl p-5 transition-[transform,box-shadow] duration-short ease-out',
        'hover:-translate-y-1 hover:shadow-card',
        warn ? 'border-warning/30' : '',
      ].join(' ')}
    >
      <div className="flex items-start justify-between gap-3">
        <p className={`text-sm font-semibold ${warn ? 'text-warning-strong' : burn ? 'text-orange-500' : 'text-ink-2'}`}>
          {label}
        </p>
        <span
          className={[
            'flex h-9 w-9 shrink-0 items-center justify-center rounded-full',
            'transition-transform duration-short ease-out group-hover:scale-110',
            warn ? 'bg-warning/20 text-warning-strong' : burn ? 'bg-orange-500/20 text-orange-400' : 'bg-accent-soft text-accent-strong',
          ].join(' ')}
        >
          <Icon size={18} strokeWidth={2.2} />
        </span>
      </div>
      <p
        className={`mt-2 font-display text-3xl font-bold [font-variant-numeric:tabular-nums] ${
          warn ? 'text-warning-strong' : burn ? 'text-orange-400' : 'text-ink'
        }`}
      >
        {value}
        <span className="ml-1 font-body text-base font-semibold text-ink-2">{unit}</span>
      </p>
      {hint && <p className={`mt-1 text-sm font-medium ${warn ? 'text-warning-strong' : burn ? 'text-orange-500' : 'text-ink-2'}`}>{hint}</p>}

      {/* Thanh tiến trình calo */}
      {progress !== undefined && (
        <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-paper-3">
          <div
            className={`h-full rounded-full transition-all duration-long ease-out ${progressBarColor}`}
            style={{ width: `${progress}%` }}
          />
        </div>
      )}
    </div>
  );
}
