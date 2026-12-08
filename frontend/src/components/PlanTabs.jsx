import { NavLink } from 'react-router-dom';
import { usePageTranslation } from '../lib/pageTranslations.js';

// Hai tab của mục Lộ trình: đang chạy và lịch sử
export default function PlanTabs() {
  const { tr } = usePageTranslation();
  const look = ({ isActive }) => `inline-flex min-h-10 items-center rounded-md px-4 text-sm font-semibold ${
    isActive ? 'bg-accent-strong text-accent-ink' : 'text-ink-2 hover:bg-accent-soft'}`;
  return (
    <nav aria-label={tr('Lộ trình')} className="mb-4 flex flex-wrap gap-2">
      <NavLink to="/plan" end className={look}>{tr('Lộ trình hiện tại')}</NavLink>
      <NavLink to="/plan/history" className={look}>{tr('Lịch sử lộ trình')}</NavLink>
    </nav>
  );
}
