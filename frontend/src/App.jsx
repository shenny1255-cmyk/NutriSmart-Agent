import { useEffect, useState } from 'react';
import { Routes, Route, Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom';
import { LayoutDashboard, CalendarCheck, Camera, MessageSquare, LogOut, Menu, X, NotebookPen, Dumbbell } from 'lucide-react';
import Dashboard from './pages/dashboard.jsx';
import Plan from './pages/Plan.jsx';
import Training from './pages/Training.jsx';
import PlanHistory from './pages/PlanHistory.jsx';
import Diary from './pages/Diary.jsx';
import MealScan from './pages/mealscan.jsx';
import Chat from './pages/Chat.jsx';
import Login from './pages/login.jsx';
import ForgotPassword from './pages/ForgotPassword.jsx';
import Register from './pages/register.jsx';
import { Shield, FileCheck, BookOpen, ClipboardCheck, Stethoscope, UtensilsCrossed, UserCircle } from 'lucide-react';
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
import PlanBlockedModal from './components/PlanBlockedModal.jsx';
import { Logo, LogoMark } from './components/Logo.jsx';
import AccountMenu from './components/AccountMenu.jsx';
import VerifyBanner from './components/VerifyBanner.jsx';
import { api } from './lib/api.js';
import { PreferenceControls } from './lib/preferences.jsx';
import { useAdminTranslation } from './lib/adminTranslations.js';

const baseNav = [

  { to: '/', label: 'Tổng quan', icon: LayoutDashboard, roles: ['USER'] },
  { to: '/medical-documents', label: 'Hồ sơ y tế', icon: Stethoscope, roles: ['USER'] },
  { to: '/plan', label: 'Lộ trình', icon: CalendarCheck, roles: ['USER'] },
  { to: '/training', label: 'Luyện tập', icon: Dumbbell, roles: ['USER'] },
  { to: '/diary', label: 'Nhật ký', icon: NotebookPen, roles: ['USER'] },
  { to: '/scan', label: 'Phân tích món ăn', icon: Camera, roles: ['USER'] },
  { to: '/chat', label: 'Hỏi Trợ lý AI', icon: MessageSquare, roles: ['USER'], badge: 'AI' },
  { to: '/articles', label: 'Bài viết đã được công bố', icon: BookOpen, roles: ['USER'] },
  { to: '/expert/plan-reviews', label: 'Duyệt lộ trình AI', icon: UtensilsCrossed, roles: ['EXPERT'] },
  { to: '/expert/medical-reviews', label: 'Duyệt hồ sơ y tế', icon: Stethoscope, roles: ['EXPERT'] },
  { to: '/expert/review', label: 'Tạo tài liệu', icon: FileCheck, roles: ['EXPERT'] },
  { to: '/expert/library', label: 'Kho tài liệu', icon: BookOpen, roles: ['EXPERT'] },
  { to: '/expert/chat-flags', label: 'Duyệt phản hồi AI', icon: ClipboardCheck, roles: ['EXPERT'] },
  { to: '/articles', label: 'Bài viết đã được công bố', icon: BookOpen, roles: ['EXPERT'] },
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
  const pageLabel = nav.find(item => item.to === pathname)?.label || (pathname.startsWith('/articles/') ? 'Bài viết đã được công bố' : pathname === '/profile' ? 'Cài đặt' : pathname === '/plan/history' ? 'Lộ trình' : 'HealthyRoute');
  useEffect(() => { localStorage.setItem('nutri_sidebar_collapsed', String(collapsed)); }, [collapsed]);
  // Người dùng vào một mục riêng thì ẩn menu cho rộng chỗ; nút trên thanh đầu trang mở lại tạm thời
  const isUser = role === 'USER';
  const focused = isUser && pathname !== '/';
  const [peekAt, setPeekAt] = useState(null); // trang đang được mở tạm menu
  useEffect(() => { setPeekAt(null); }, [pathname]); // đổi trang thì đóng menu mở tạm
  const hidden = focused && peekAt !== pathname;
  const narrow = collapsed && !focused;
  const toggleSidebar = () => (focused ? setPeekAt(hidden ? pathname : null) : setCollapsed((value) => !value));
  // Người dùng bấm logo hoặc chữ HealthyRoute là về Tổng quan
  const homeLink = (children) => (isUser ? <Link to="/" aria-label={t('Về Tổng quan')} onClick={() => setMobileOpen(false)}>{children}</Link> : children);
  useEffect(() => {
    if (!mobileOpen) return;
    const closeOnEscape = (event) => { if (event.key === 'Escape') setMobileOpen(false); };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [mobileOpen]);
  const [emailVerified, setEmailVerified] = useState(true);   // mặc định true → tránh nháy banner
  const [userName, setUserName] = useState('');                // tên người dùng hiện tại
  const [avatar, setAvatar] = useState(null);
  useEffect(() => {
    const onChange = (event) => setAvatar(event.detail);
    window.addEventListener('avatar-changed', onChange);
    return () => window.removeEventListener('avatar-changed', onChange);
  }, []);

  useEffect(() => {
    api.me().then((me) => {
      setEmailVerified(me.is_verified);
      setUserName(me.full_name || me.email || '');
      setAvatar(me.avatar || null);
    }).catch(() => {});
  }, []);

  const [confirmLogout, setConfirmLogout] = useState(false);
  function logout() {
    localStorage.removeItem('access_token');
    window.location.href = '/login';
  }

  const brand = (
    <div className="mb-8 px-2">
      {homeLink(<Logo size={36} subtitle="Nhóm E18" dark />)}
    </div>
  );

  const accountMenu = (compact = false) => (
    <AccountMenu compact={compact} name={userName} avatar={avatar} onLogout={() => setConfirmLogout(true)}
      roleLabel={t(role === 'ADMIN' ? 'Quản trị viên' : role === 'EXPERT' ? 'Chuyên gia' : 'Thành viên')} />
  );

  const expertPaths = ['/expert/review', '/expert/library', '/expert/chat-flags', '/expert/medical-reviews', '/expert/plan-reviews', '/expert/duration-requests', '/articles', '/profile'];
  if (role === 'EXPERT' && !expertPaths.some((path) => location.pathname === path || location.pathname.startsWith(`${path}/`))) return <Navigate to="/expert/plan-reviews" replace />;
  if (role === 'ADMIN' && !['/admin/audit', '/admin/users', '/admin/pending-articles', '/admin/flagged-ai', '/profile'].includes(location.pathname)) return <Navigate to="/admin/audit" replace />;
  return (
    <div className="nutri-shell min-h-screen font-body text-ink">
      {/* Mobile top bar - 320-767px */}
      <header className="nutri-mobile-header glass-panel flex items-center justify-between gap-2 border-b px-4 py-3 md:hidden">
        {homeLink(
          <div className="flex min-w-0 items-center gap-2.5">
            <LogoMark size={28} />
            <h1 className="font-display text-base font-bold text-ink">
              Healthy<span className="text-accent-strong">Route</span>
            </h1>
          </div>
        )}
        <div className="flex shrink-0 items-center gap-2">
          <PreferenceControls />
          {accountMenu(true)}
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
          </aside>
        </div>
      )}

      <div className="nutri-workspace flex">
        {/* Desktop sidebar: giữ nguyên phân quyền, hỗ trợ thu gọn */}
        <aside id="desktop-sidebar" className={`nutri-sidebar dark-sidebar sticky top-0 hidden h-screen shrink-0 flex-col border-r ${hidden ? '' : 'md:flex'} ${narrow ? 'is-collapsed' : ''}`}>
          <div className="nutri-brand flex shrink-0 items-center">
            {homeLink(narrow ? <LogoMark size={36} /> : <Logo size={36} subtitle="Nhóm E18" dark />)}
          </div>
          {!narrow && <p className="nutri-nav-caption">{t('Menu')}</p>}
          <NavList nav={nav} collapsed={narrow} id="desktop-navigation" />
        </aside>

        <main className="nutri-main min-w-0 flex-1">
          <div className="nutri-topbar sticky top-0 z-nav hidden items-center justify-between gap-3 border-b px-5 md:flex">
            <div className="flex min-w-0 items-center gap-3">
              <button type="button" onClick={toggleSidebar} aria-controls="desktop-sidebar" aria-expanded={!hidden && !narrow} aria-label={hidden || narrow ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'} title={hidden || narrow ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'} className="nutri-sidebar-toggle">
                <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" />
                  {hidden || narrow ? <path d="m13 9 3 3-3 3" /> : <path d="m16 9-3 3 3 3" />}
                </svg>
              </button>
              {hidden && homeLink(<Logo size={32} />)}
              <div className="min-w-0"><p className="text-xs text-muted">{t('Không gian sức khỏe')}</p><p className="truncate text-sm font-bold text-ink">{t(pageLabel)}</p></div>
            </div>
            <div className="nutri-header-actions">

  <PreferenceControls />

  <div className="nutri-header-divider" />

  {accountMenu()}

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
      <PlanBlockedModal />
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
          <Route element={<RequireRole roles={['USER']} />}><Route path="/training" element={<Training />} /></Route>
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
