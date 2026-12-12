import { NavLink } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';

// Hai tab của mục Lộ trình: đang chạy và lịch sử
export default function PlanTabs() {
  const { tr } = usePageTranslation();
  const [hasHistory,setHasHistory]=useState(false);
  useEffect(() => {
    let alive=true;
    const refresh=() => api.planHistory().then(items => alive && setHasHistory(items.length>0)).catch(() => {});
    refresh(); window.addEventListener('focus',refresh);
    window.addEventListener('plan-history-changed',refresh);
    return () => {alive=false;window.removeEventListener('focus',refresh);window.removeEventListener('plan-history-changed',refresh);};
  },[]);
  const look = ({ isActive }) => `inline-flex min-h-10 items-center rounded-md px-4 text-sm font-semibold ${
    isActive ? 'bg-accent-strong text-accent-ink' : 'text-ink-2 hover:bg-accent-soft'}`;
  return (
    <nav aria-label={tr('Lộ trình')} className="mb-4 flex flex-wrap gap-2">
      <NavLink to="/plan" end className={look}>{tr('Lộ trình hiện tại')}</NavLink>
      {hasHistory && <NavLink to="/plan/history" className={look}>{tr('Lịch sử lộ trình')}</NavLink>}
    </nav>
  );
}
