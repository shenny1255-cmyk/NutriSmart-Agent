import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, Settings } from 'lucide-react';
import { useAdminTranslation } from '../lib/adminTranslations.js';

const ITEM = 'flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-medium text-ink hover:bg-paper-3';

export default function AccountMenu({ name, roleLabel, avatar, onLogout, compact = false }) {
  const { trAdmin: t } = useAdminTranslation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const root = useRef(null);

  useEffect(() => {
    if (!open) return;
    const close = (event) => {
      if (event.type === 'keydown' ? event.key === 'Escape' : !root.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
    };
  }, [open]);

  const picture = (
    <span className="nutri-avatar" aria-hidden="true">
      {avatar ? <img src={avatar} alt="" /> : (name.trim().charAt(0) || 'U').toUpperCase()}
    </span>
  );

  return (
    <div ref={root} className="relative">
      <button type="button" onClick={() => setOpen((value) => !value)} aria-haspopup="true" aria-expanded={open}
        aria-label={t('Tài khoản')} className="nutri-account flex min-h-11 min-w-0 items-center gap-2.5 rounded-xl px-2 py-1.5 text-left hover:bg-paper-3">
        {picture}
        {!compact && (
          <span className="min-w-0">
            <span className="block max-w-[180px] truncate text-sm font-bold text-ink">{name || t('Tài khoản')}</span>
            <span className="block text-xs text-muted">{roleLabel}</span>
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-full z-overlay mt-2 w-60 space-y-1 rounded-xl border border-rule-2 bg-paper-2 p-2 shadow-card">
          <p className="truncate border-b border-paper-3 px-3 pb-2 pt-1 text-sm font-bold text-ink">{name || t('Tài khoản')}</p>
          <button type="button" className={ITEM} onClick={() => { setOpen(false); navigate('/profile'); }}>
            <Settings size={18} />{t('Cài đặt')}
          </button>
          <button type="button" className={ITEM} onClick={() => { setOpen(false); onLogout(); }}>
            <LogOut size={18} />{t('Đăng xuất')}
          </button>
        </div>
      )}
    </div>
  );
}
