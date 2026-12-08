import { useEffect, useState } from 'react';
import { Routes, Route, NavLink, Navigate, Outlet, useNavigate, useLocation } from 'react-router-dom';
import { LayoutDashboard, CalendarCheck, Camera, MessageSquare, LogOut, Menu, X, NotebookPen, UserCircle } from 'lucide-react';
import Dashboard from './pages/dashboard.jsx';
import Plan from './pages/Plan.jsx';
import PlanHistory from './pages/PlanHistory.jsx';
import Diary from './pages/Diary.jsx';
import MealScan from './pages/mealscan.jsx';
import Chat from './pages/Chat.jsx';
import Login from './pages/login.jsx';
import ForgotPassword from './pages/ForgotPassword.jsx';
import Register from './pages/register.jsx';
import { Shield, FileCheck, BookOpen, ClipboardCheck, Stethoscope, UtensilsCrossed } from 'lucide-react';
import AdminAudit from './pages/AdminAudit.jsx';
import AdminUsers from './pages/AdminUsers.jsx';
import ExpertReview from './pages/ExpertReview.jsx';
import DocumentCompose from './pages/DocumentCompose.jsx';
import ExpertChatFlags from './pages/ExpertChatFlags.jsx';
import MedicalDocuments from './pages/MedicalDocuments.jsx';
import ExpertMedicalReviews from './pages/ExpertMedicalReviews.jsx';
import ExpertPlanReviews from './pages/ExpertPlanReviews.jsx';
import Articles from './pages/Articles.jsx';
import ArticleDetail from './pages/ArticleDetail.jsx';
import Profile from './pages/Profile.jsx';
import StaffAccount from './pages/StaffAccount.jsx';
import Verify from './pages/Verify.jsx';
import Privacy from './pages/Privacy.jsx';
import { Modal, Btn } from './components/ui.jsx';
import { Logo, LogoMark } from './components/Logo.jsx';
import VerifyBanner from './components/VerifyBanner.jsx';
import { api } from './lib/api.js';
import { PreferenceControls } from './lib/preferences.jsx';
import { useAdminTranslation } from './lib/adminTranslations.js';

const baseNav = [

  { to: '/', label: 'Tổng quan', icon: LayoutDashboard, roles: ['USER'] },
  { to: '/medical-documents', label: 'Hồ sơ y tế', icon: Stethoscope, roles: ['USER'] },
  { to: '/plan', label: 'Lộ trình', icon: CalendarCheck, roles: ['USER'] },
  { to: '/diary', label: 'Nhật ký', icon: NotebookPen, roles: ['USER'] },
  { to: '/scan', label: 'Phân tích món ăn', icon: Camera, roles: ['USER'] },
  { to: '/chat', label: 'Hỏi Trợ lý AI', icon: MessageSquare, roles: ['USER'], badge: 'AI' },
  { to: '/articles', label: 'Kho bài viết', icon: BookOpen, roles: ['USER', 'EXPERT'] },
  { to: '/expert/review', label: 'Tạo tài liệu', icon: FileCheck, roles: ['EXPERT'] },
  { to: '/expert/library', label: 'Kho tài liệu', icon: BookOpen, roles: ['EXPERT'] },
  { to: '/expert/chat-flags', label: 'Duyệt phản hồi AI', icon: ClipboardCheck, roles: ['EXPERT'] },
  { to: '/expert/medical-reviews', label: 'Duyệt hồ sơ y tế', icon: Stethoscope, roles: ['EXPERT'] },
  { to: '/expert/plan-reviews', label: 'Duyệt lộ trình AI', icon: UtensilsCrossed, roles: ['EXPERT'] },
  { to: '/admin/users', label: 'Người dùng', icon: UserCircle, roles: ['ADMIN'] },
  { to: '/admin/pending-articles', label: 'Bài viết chờ duyệt', icon: BookOpen, roles: ['ADMIN'] },
  { to: '/admin/flagged-ai', label: 'AI bị báo cáo', icon: ClipboardCheck, roles: ['ADMIN'] },
  { to: '/admin/audit', label: 'Nhật ký hệ thống', icon: Shield, roles: ['ADMIN'] },
];

// Chặn truy cập nếu chưa đăng nhập
function RequireAuth() {
  const token = localStorage.getItem('access_token');
  if (!token) return <Navigate to="/login" replace />;
  return <Outlet />;
}

// Đã đăng nhập rồi thì không xem lại trang đăng nhập/đăng ký nữa
function RedirectIfAuthed() {
  const token = localStorage.getItem('access_token');
  if (token) return <Navigate to="/" replace />;
  return <Outlet />;
}

// Chỉ cho phép vai trò phù hợp truy cập route chuyên gia/quản trị
function RequireRole({ roles }) {
  const role = localStorage.getItem('role') || 'USER';
  if (!roles.includes(role)) return <Navigate to="/" replace />;
  return <Outlet />;
}

// Hồ sơ sức khỏe chỉ dành cho người dùng; Chuyên gia và Quản trị viên chỉ có thông tin tài khoản
function ProfileRoute() {
  const role = localStorage.getItem('role') || 'USER';
  return role === 'USER' ? <Profile /> : <StaffAccount />;
}

function NavList({ nav, onNavigate, collapsed = false, id }) {
  return (
    <nav id={id} aria-label="Điều hướng chính" className="nutri-nav flex-1 min-h-0 space-y-1 overflow-y-auto overflow-x-hidden">
      {nav.map(({ to, label, icon: Icon, badge }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          onClick={onNavigate}
          title={collapsed ? label : undefined}
          aria-label={label}
          className={({ isActive }) =>
            [
              'group flex min-h-11 items-center rounded-lg py-2.5 text-sm font-medium',
              collapsed ? 'justify-center px-2' : 'gap-3 px-3',
              'transition-[background-color,color,transform] duration-short ease-out',
              'hover:translate-x-0.5 active:translate-x-0 active:duration-micro',
              isActive
                ? 'nutri-nav-active text-white font-semibold'
                : 'text-[#dcefe6] hover:bg-white/10 hover:text-white',
            ].join(' ')
          }
        >
          {({ isActive }) => (
            <>
              <Icon
                size={18}
                strokeWidth={isActive ? 2.4 : 2}
                className="shrink-0 transition-transform duration-short ease-out group-hover:scale-110"
              />
              {!collapsed && <span className="truncate">{label}</span>}
              {!collapsed && badge && (
                <span className={`ml-auto shrink-0 rounded-full px-2 py-0.5 text-[11px] font-bold tracking-wide ${
                  isActive ? 'bg-white text-accent-strong' : 'bg-accent-strong text-white'
                }`}>
                  {badge}
                </span>
              )}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

function Shell() {
  const location = useLocation();
  const {trAdmin: t} = useAdminTranslation();
  const role = localStorage.getItem('role') || 'USER';
  const nav = baseNav.filter((item) => item.roles.includes(role)).map(item=>({...item,label:t(item.label)}));
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('nutri_sidebar_collapsed') === 'true');
  const { pathname } = useLocation();
  const pageLabel = nav.find(item => item.to === pathname)?.label || (pathname.startsWith('/articles/') ? 'Kho bài viết' : pathname === '/profile' ? 'Hồ sơ cá nhân' : pathname === '/plan/history' ? 'Lộ trình' : 'HealthyRoute');
  useEffect(() => { localStorage.setItem('nutri_sidebar_collapsed', String(collapsed)); }, [collapsed]);
  useEffect(() => {
    if (!mobileOpen) return;
    const closeOnEscape = (event) => { if (event.key === 'Escape') setMobileOpen(false); };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [mobileOpen]);
  const [emailVerified, setEmailVerified] = useState(true);   // mặc định true → tránh nháy banner
  const [userName, setUserName] = useState('');                // tên người dùng hiện tại
  const navigate = useNavigate();

  useEffect(() => {
    api.me().then((me) => {
      setEmailVerified(me.is_verified);
      setUserName(me.full_name || me.email || '');
    }).catch(() => {});
  }, []);

  const [confirmLogout, setConfirmLogout] = useState(false);
  function logout() {
    localStorage.removeItem('access_token');
    window.location.href = '/login';
  }

  const brand = (
    <div className="mb-8 px-2">
      <Logo size={36} subtitle="Nhóm E15" dark />
    </div>
  );

  const logoutButton = (compact = false) => (
    <button
      onClick={() => setConfirmLogout(true)}
      aria-label={t('Đăng xuất')}
      title={compact ? t('Đăng xuất') : undefined}
      className={`flex min-h-11 shrink-0 items-center rounded-lg py-2.5 text-sm font-medium text-[#dcefe6] transition-colors duration-short hover:bg-white/10 hover:text-white ${compact ? 'justify-center px-2' : 'gap-3 px-3'}`}
    >
      <LogOut size={18} className="shrink-0" />
      {!compact && <span>{t('Đăng xuất')}</span>}
    </button>
  );

  const expertPaths = ['/expert/review', '/expert/library', '/expert/chat-flags', '/expert/medical-reviews', '/expert/plan-reviews', '/expert/duration-requests', '/articles', '/profile'];
  if (role === 'EXPERT' && !expertPaths.some((path) => location.pathname === path || location.pathname.startsWith(`${path}/`))) return <Navigate to="/expert/review" replace />;
  if (role === 'ADMIN' && !['/admin/audit', '/admin/users', '/admin/pending-articles', '/admin/flagged-ai', '/profile'].includes(location.pathname)) return <Navigate to="/admin/audit" replace />;
  return (
    <div className="nutri-shell min-h-screen font-body text-ink">
      {/* Mobile top bar - 320-767px */}
      <header className="nutri-mobile-header glass-panel flex items-center justify-between gap-2 border-b px-4 py-3 md:hidden">
        <div className="flex min-w-0 items-center gap-2.5">
          <LogoMark size={28} />
          <h1 className="font-display text-base font-bold text-ink">
            Healthy<span className="text-accent-strong">Route</span>
          </h1>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <PreferenceControls />
          {/* Lời chào người dùng - mobile */}
          {userName && (
            <button
              onClick={() => navigate('/profile')}
              className="flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm text-ink-2 transition-colors duration-short ease-out hover:bg-paper-3 hover:text-accent-strong"
            >
              <UserCircle size={18} />
              <span className="nutri-mobile-name max-w-[100px] truncate">{userName.split(' ').pop()}</span>
            </button>
          )}
          <button
            onClick={() => setMobileOpen(true)}
            aria-label="Mở menu điều hướng"
            className="flex h-11 w-11 items-center justify-center rounded-md text-ink-2 transition-colors duration-short ease-out hover:bg-paper-3 focus-visible:bg-paper-3"
          >
            <Menu size={22} />
          </button>
        </div>
      </header>

      {/* Mobile off-canvas drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-overlay md:hidden">
          <div
            className="absolute inset-0 bg-ink/40 transition-opacity duration-short ease-out"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col dark-sidebar p-4 shadow-card">
            <div className="mb-4 flex items-center justify-between">
              {brand}
              <button
                onClick={() => setMobileOpen(false)}
                aria-label="Đóng menu"
                className="flex h-11 w-11 items-center justify-center rounded-md text-[#dcefe6] hover:bg-white/10 hover:text-white"
              >
                <X size={20} />
              </button>
            </div>
            <NavList nav={nav} onNavigate={() => setMobileOpen(false)} />
            {logoutButton()}
          </aside>
        </div>
      )}

      <div className="nutri-workspace flex">
        {/* Desktop sidebar: giữ nguyên phân quyền, hỗ trợ thu gọn */}
        <aside id="desktop-sidebar" className={`nutri-sidebar dark-sidebar sticky top-0 hidden h-screen shrink-0 flex-col border-r md:flex ${collapsed ? 'is-collapsed' : ''}`}>
          <div className="nutri-brand flex shrink-0 items-center">
            {collapsed ? <LogoMark size={36} /> : <Logo size={36} subtitle="Nhóm E15" dark />}
          </div>
          {!collapsed && <p className="nutri-nav-caption">{t('Menu')}</p>}
          <NavList nav={nav} collapsed={collapsed} id="desktop-navigation" />
          <div className="nutri-sidebar-footer">
            <NavLink to="/profile" title={collapsed ? 'Hồ sơ cá nhân' : undefined} aria-label="Hồ sơ cá nhân" className={`flex min-h-11 items-center rounded-lg py-2.5 text-sm font-medium text-[#dcefe6] hover:bg-white/10 hover:text-white ${collapsed ? 'justify-center px-2' : 'gap-3 px-3'}`}>
              <UserCircle size={19} className="shrink-0" />{!collapsed && <span>{t('Hồ sơ cá nhân')}</span>}
            </NavLink>
            {logoutButton(collapsed)}
          </div>
        </aside>

        <main className="nutri-main min-w-0 flex-1">
          <div className="nutri-topbar sticky top-0 z-nav hidden items-center justify-between gap-3 border-b px-5 md:flex">
            <div className="flex min-w-0 items-center gap-3">
              <button type="button" onClick={() => setCollapsed(value => !value)} aria-controls="desktop-sidebar" aria-expanded={!collapsed} aria-label={collapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'} title={collapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'} className="nutri-sidebar-toggle">
                <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" />
                  {collapsed ? <path d="m13 9 3 3-3 3" /> : <path d="m16 9-3 3 3 3" />}
                </svg>
              </button>
              <div className="min-w-0"><p className="text-xs text-muted">{t('Không gian sức khỏe')}</p><p className="truncate text-sm font-bold text-ink">{t(pageLabel)}</p></div>
            </div>
            <div className="nutri-header-actions">

  <PreferenceControls />

  <div className="nutri-header-divider" />

  <button
    type="button"
    onClick={() => navigate('/profile')}
    className="nutri-account flex min-w-0 items-center gap-2.5 rounded-xl px-2 py-1.5 text-left hover:bg-paper-3"
    aria-label={t('Hồ sơ cá nhân')}
  >
    <span className="nutri-avatar" aria-hidden="true">
      {(userName.trim().charAt(0) || 'U').toUpperCase()}
    </span>

    <span className="min-w-0">
      <span className="block max-w-[180px] truncate text-sm font-bold text-ink">
        {userName || t('Tài khoản')}
      </span>

      <span className="block text-xs text-muted">
        {t(
          role === 'ADMIN'
            ? 'Quản trị viên'
            : role === 'EXPERT'
              ? 'Chuyên gia'
              : 'Thành viên'
        )}
      </span>
    </span>

  </button>

</div>
          </div>
          {/* Tạm ẩn banner xác minh tài khoản theo yêu cầu */}
          {/* {!emailVerified && (
            <div className="mb-4">
              <VerifyBanner />
            </div>
          )} */}
          <div className="nutri-content">
            <Outlet />
          </div>
        </main>
      </div>
      <Modal open={confirmLogout} onClose={() => setConfirmLogout(false)} icon={<LogOut size={22} />} tone="danger"
        title={t('Đăng xuất')}
        footer={<>
          <Btn variant="ghost" size="md" onClick={() => setConfirmLogout(false)}>{t('Ở lại')}</Btn>
          <Btn variant="danger" size="md" onClick={logout}>{t('Đăng xuất')}</Btn>
        </>}>
        <p className="text-sm text-ink-2">{t('Bạn có chắc chắn muốn đăng xuất không?')}</p>
      </Modal>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<RedirectIfAuthed />}>
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/register" element={<Register />} />
      </Route>

      {/* Công khai: bấm link trong email để xác minh (kể cả khi chưa/đã đăng nhập) */}
      <Route path="/verify" element={<Verify />} />
      {/* Công khai: chính sách quyền riêng tư (mở từ bước đồng ý khi đăng ký và từ Hồ sơ) */}
      <Route path="/privacy" element={<Privacy />} />

      <Route element={<RequireAuth />}>
        <Route element={<Shell />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/plan" element={<Plan />} />
          <Route path="/plan/history" element={<PlanHistory />} />
          <Route path="/diary" element={<Diary />} />
          <Route path="/scan" element={<MealScan />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/articles" element={<Articles />} />
          <Route path="/articles/:id" element={<ArticleDetail />} />
          <Route path="/profile" element={<ProfileRoute />} />
          <Route element={<RequireRole roles={['USER']} />}><Route path="/medical-documents" element={<MedicalDocuments />} /></Route>
          <Route element={<RequireRole roles={['EXPERT']} />}>
          <Route path="/expert/review" element={<DocumentCompose />} />
          <Route path="/expert/library" element={<ExpertReview />} />
          <Route path="/expert/chat-flags" element={<ExpertChatFlags />} />
            <Route path="/expert/medical-reviews" element={<ExpertMedicalReviews />} />
            <Route path="/expert/plan-reviews" element={<ExpertPlanReviews />} />
            <Route path="/expert/duration-requests" element={<Navigate to="/expert/plan-reviews?tab=duration" replace />} />
          </Route>
          <Route path="/expert/corrections" element={<Navigate to="/expert/chat-flags" replace />} />


          <Route element={<RequireRole roles={['ADMIN']} />}><Route path="/admin/audit" element={<AdminAudit />} /><Route path="/admin/users" element={<AdminUsers />} /><Route path="/admin/pending-articles" element={<ExpertReview />} /><Route path="/admin/flagged-ai" element={<ExpertChatFlags />} /></Route>
        </Route>
      </Route>
    </Routes>
  );
}