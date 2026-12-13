import GoogleAuthButton from '../components/GoogleAuthButton.jsx';
import { useEffect, useState } from 'react';
import { useNavigate, Link, useSearchParams, useLocation } from 'react-router-dom';

import { api } from '../lib/api.js';
import PasswordInput from '../components/PasswordInput.jsx';
import { Btn, Field as TextInput, Alert } from '../components/ui.jsx';
import AuthLayout from '../components/AuthLayout.jsx';
import { LogoMark } from '../components/Logo.jsx';
import { usePageTranslation } from '../lib/pageTranslations.js';

const isEmail = (s) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test((s || '').trim());

// PasswordInput nhận className từ ngoài - dùng chung bộ style token với TextInput
export const inputCls =
  'min-h-11 w-full rounded-sm bg-paper-2 px-3 py-2 text-sm text-ink shadow-hairline placeholder:text-muted transition-[background-color,box-shadow] duration-short ease-out hover:bg-paper-3 focus:bg-paper-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-focus disabled:cursor-not-allowed disabled:opacity-60';

export default function Login() {
  const { lang, tr } = usePageTranslation();
  const location = useLocation();
  const [email, setEmail] = useState(location.state?.email || '');
  const [password, setPassword] = useState('');
  const [err, setErr] = useState(null);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const [demoLoading, setDemoLoading] = useState(false);
  const [params] = useSearchParams();
  // api.js đá về đây kèm ?expired=1 khi token hết hạn giữa chừng
  const expired = params.get('expired') === '1';
  // Đọc lý do một lần khi khởi tạo (StrictMode chạy effect 2 lần nên không đọc trong effect)
  const [notice] = useState(() => {
    try { return sessionStorage.getItem('auth_notice'); } catch { return null; }
  });
  const [failCount, setFailCount] = useState(0);

  useEffect(() => {
    try { sessionStorage.removeItem('auth_notice'); } catch { /* sessionStorage có thể bị chặn */ }
  }, []);

  async function tryDemo() {
    setErr(null);
    setDemoLoading(true);
    try {
      // seed sẽ tạo/reset tài khoản demo và trả token luôn
      const res = await api.seedDemo();
      localStorage.setItem('access_token', res.access_token);
      const me = await api.me();
      localStorage.setItem('role', me.role);
      window.location.href = '/';
    } catch (e) {
      setErr(
        e.status === undefined
          ? 'Không kết nối được máy chủ - backend đã chạy chưa?'
          : 'Không tạo được tài khoản demo, thử lại sau.'
      );
      setDemoLoading(false);
    }
  }
  async function submit(e) {
    e.preventDefault();
    setErr(null);
    setLoading(true);
    try {
      const res = await api.login(email.trim().toLowerCase(), password);
      localStorage.setItem('access_token', res.access_token);
      const me = await api.me();
      localStorage.setItem('role', me.role);
      navigate('/');
    } catch (e) {
      if (e.status === 401) {
        setErr('Email hoặc mật khẩu không đúng.');
        setFailCount((n) => n + 1);
      }
      else if (e.status === 422) setErr('Email chưa đúng định dạng.');
      else if (e.status === undefined) setErr('Không kết nối được máy chủ. Backend đã chạy chưa?');
      else setErr(typeof e.detail === 'string' ? e.detail : 'Đăng nhập thất bại, thử lại sau.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthLayout>
      <form onSubmit={submit} className="mx-auto w-full max-w-lg rounded-md bg-paper-2 p-6 shadow-card sm:p-8">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <LogoMark size={44} />
          <div>
            <h1 className="font-display text-xl font-bold tracking-tight text-ink">
              {tr("Healthy")}<span className="text-accent-strong">{tr("Route")}</span>
            </h1>
            <p className="text-sm text-muted">{tr("Chào mừng trở lại")}</p>
          </div>
        </div>

        <GoogleAuthButton mode="login" disabled={loading} onSuccess={async (res) => {
          if (res.registration_token) {
            navigate('/register', { state: { googleRegistration: res } });
            return;
          }
          localStorage.setItem('access_token', res.access_token);
          try { const me = await api.me(); localStorage.setItem('role', me.role); navigate('/'); }
          catch (e) { localStorage.removeItem('access_token'); localStorage.removeItem('role'); throw e; }
        }} />

        {expired && !err && (
          <div className="mb-4">
            <Alert tone="warning">
              {notice && notice.includes('thiết bị khác')
                ? tr('Tài khoản của bạn vừa được đăng nhập trên thiết bị khác nên phiên này đã kết thúc. Nếu không phải bạn, hãy đăng nhập lại và đổi mật khẩu.')
                : tr('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.')}
            </Alert>
          </div>
        )}
        {params.get('registered') === '1' && <div className="mb-4"><Alert tone="success">{tr('Đăng ký và xác thực thành công. Vui lòng đăng nhập để tiếp tục.')}</Alert></div>}
        {location.state?.notice && <div className="mb-4"><Alert tone="info">{tr(location.state.notice)}</Alert></div>}

        <label htmlFor="login-email" className="mb-1 block text-sm font-medium text-ink-2">{tr("Email")}</label>
        <TextInput
          id="login-email"
          type="email" required value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full"
        />
        <p className="mb-3 mt-1 h-4 text-xs text-warning-strong" aria-live="polite">
          {email && !isEmail(email) ? tr('Email chưa đúng định dạng') : ''}
        </p>

        <label htmlFor="login-password" className="mb-1 block text-sm font-medium text-ink-2">{tr("Mật khẩu")}</label>
        <PasswordInput
          id="login-password"
          required value={password}
          onChange={(e) => setPassword(e.target.value)}
          className={`mb-4 ${inputCls}`}
        />

        {err && <div className="mb-4"><Alert tone="danger">{tr(err)}</Alert></div>}
        <Link to="/forgot-password" className="mb-4 block text-right text-sm font-semibold text-accent-strong underline">
          {lang === 'en' ? 'Forgot password?' : lang === 'zh' ? '忘记密码？' : 'Quên mật khẩu?'}
        </Link>
        {err && failCount > 0 && (
          <p className="-mt-2 mb-4 text-xs text-muted">
            {tr("Mẹo: bấm biểu tượng con mắt để xem lại mật khẩu vừa gõ. Nếu đang bật bộ gõ tiếng Việt (Unikey, EVKey), hãy chuyển sang chế độ gõ tiếng Anh vì bộ gõ có thể tự đổi ký tự (vd: \"aa\" thành \"â\"). Kiểm tra cả phím Caps Lock.")}
          </p>
        )}

        <Btn type="submit" variant="primary" disabled={loading} className="w-full">
          {tr(loading ? 'Đang đăng nhập…' : 'Đăng nhập')}
        </Btn>

        {/* Nút dùng thử Demo - tạm ẩn để giao diện chuyên nghiệp khi nộp bài & bảo vệ đồ án */}
        {/*
        <Btn type="button" variant="subtle" onClick={tryDemo} disabled={demoLoading} className="mt-3 w-full">
          {demoLoading ? 'Đang chuẩn bị dữ liệu…' : 'Dùng thử ngay (Demo)'}
        </Btn>
        */}

        <p className="mt-5 text-center text-sm text-muted">
          {tr("Chưa có tài khoản?")}{' '}
          <Link
            to="/register"
            className="rounded-sm font-medium text-accent-strong underline decoration-accent/40 underline-offset-2 transition-colors duration-micro ease-out hover:decoration-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            {tr("Đăng ký")}
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
