import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout.jsx';
import PasswordInput from '../components/PasswordInput.jsx';
import { Alert, Btn, Field } from '../components/ui.jsx';
import { api } from '../lib/api.js';
import { isStrongPassword } from '../lib/password.js';
import { usePreferences } from '../lib/preferences.jsx';

const copy = {
  vi: {
    title: 'Quên mật khẩu', intro: 'Nhận mã PIN qua email để đặt lại mật khẩu.',
    email: 'Email đã đăng ký', invalidEmail: 'Email chưa đúng định dạng.', send: 'Gửi mã PIN', pin: 'Mã PIN 6 chữ số', password: 'Mật khẩu mới',
    confirm: 'Nhập lại mật khẩu', reset: 'Đặt lại mật khẩu', resend: 'Gửi lại mã', change: 'Đổi email',
    sent: 'Nếu email có tài khoản, mã PIN đã được gửi. Mã có hiệu lực 10 phút. Hãy kiểm tra cả thư rác.',
    done: 'Đã đặt lại mật khẩu. Hãy đăng nhập bằng mật khẩu mới.', login: 'Về đăng nhập',
    rules: 'Mật khẩu gồm 8–64 ký tự, có chữ hoa, chữ thường, số và ký tự đặc biệt, không có khoảng trắng.',
    mismatch: 'Hai mật khẩu chưa khớp.', busy: 'Đang xử lý…', failed: 'Chưa xử lý được yêu cầu. Vui lòng thử lại.',
    RESET_WAIT: 'Vui lòng đợi 60 giây trước khi gửi lại mã.',
    RESET_RATE_LIMIT: 'Bạn đã yêu cầu quá nhiều mã. Vui lòng thử lại sau.',
    RESET_PIN_EXPIRED: 'Mã PIN hết hạn hoặc chưa được yêu cầu. Hãy gửi lại mã.',
    RESET_PIN_INVALID: 'Mã PIN không đúng.', RESET_PIN_LOCKED: 'Đã nhập sai 5 lần. Hãy gửi mã mới.',
    RESET_EMAIL_UNAVAILABLE: 'Chưa gửi được email. Vui lòng thử lại sau.',
  },
  en: {
    title: 'Forgot password', intro: 'Receive an email PIN to reset your password.',
    email: 'Registered email', invalidEmail: 'Enter a valid email address.', send: 'Send PIN', pin: '6-digit PIN', password: 'New password',
    confirm: 'Confirm password', reset: 'Reset password', resend: 'Resend PIN', change: 'Change email',
    sent: 'If an account exists, a PIN has been sent. It expires in 10 minutes. Check your spam folder too.',
    done: 'Password reset. Sign in with your new password.', login: 'Back to sign in',
    rules: 'Use 8–64 characters with uppercase and lowercase letters, a number and a special character, without spaces.',
    mismatch: 'Passwords do not match.', busy: 'Processing…', failed: 'Unable to process your request. Please retry.',
    RESET_WAIT: 'Wait 60 seconds before requesting another PIN.',
    RESET_RATE_LIMIT: 'Too many requests. Please try again later.',
    RESET_PIN_EXPIRED: 'PIN expired or not requested. Request another PIN.',
    RESET_PIN_INVALID: 'Incorrect PIN.', RESET_PIN_LOCKED: 'Five failed attempts. Request a new PIN.',
    RESET_EMAIL_UNAVAILABLE: 'Email could not be sent. Try again later.',
  },
  zh: {
    title: '忘记密码', intro: '通过邮箱接收验证码以重设密码。',
    email: '注册邮箱', invalidEmail: '请输入有效的邮箱地址。', send: '发送验证码', pin: '6 位验证码', password: '新密码',
    confirm: '确认密码', reset: '重设密码', resend: '重新发送', change: '更换邮箱',
    sent: '如果此邮箱有账户，验证码已发送，10 分钟内有效。请同时检查垃圾邮件。',
    done: '密码已重设。请使用新密码登录。', login: '返回登录',
    rules: '使用 8–64 个字符，包含大小写字母、数字和特殊字符，且不含空格。',
    mismatch: '两次密码不一致。', busy: '处理中…', failed: '暂时无法处理请求，请重试。',
    RESET_WAIT: '请等待 60 秒后再发送验证码。', RESET_RATE_LIMIT: '请求过多，请稍后重试。',
    RESET_PIN_EXPIRED: '验证码已过期或尚未请求，请重新发送。',
    RESET_PIN_INVALID: '验证码错误。', RESET_PIN_LOCKED: '已输错 5 次，请请求新验证码。',
    RESET_EMAIL_UNAVAILABLE: '邮件发送失败，请稍后重试。',
  },
};

export default function ForgotPassword() {
  const { lang } = usePreferences();
  const t = copy[lang] || copy.vi;
  const [email, setEmail] = useState('');
  const [pin, setPin] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [sent, setSent] = useState(false);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [cooldown, setCooldown] = useState(0);
  useEffect(() => {
    if (!cooldown) return;
    const timer = window.setTimeout(() => setCooldown((n) => Math.max(0, n - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);
  async function send() {
    if (busy || cooldown) return;
    setBusy(true); setError('');
    try {
      await api.requestPasswordReset(email.trim().toLowerCase());
      setSent(true); setPin(''); setCooldown(60);
    } catch (failure) {
      setError(failure.status === 422 ? 'invalidEmail' : failure.detail || 'failed');
      if (failure.status === 429) setCooldown(60);
    } finally { setBusy(false); }
  }
  const validPassword = isStrongPassword(password) && new TextEncoder().encode(password).length <= 72;
  async function submit(event) {
    event.preventDefault();
    if (!sent) { await send(); return; }
    if (!validPassword || password !== confirm) return;
    setBusy(true); setError('');
    try {
      await api.confirmPasswordReset({ email: email.trim().toLowerCase(), pin, password });
      setPassword(''); setConfirm(''); setPin(''); setDone(true);
    } catch (failure) {
      setError(failure.status === 422 ? 'rules' : failure.detail || 'failed');
    } finally { setBusy(false); }
  }
  return (
    <AuthLayout>
      <form onSubmit={submit} className="mx-auto w-full max-w-lg space-y-4 rounded-md bg-paper-2 p-6 shadow-card sm:p-8">
        <h1 className="font-display text-2xl font-bold">{t.title}</h1>
        {done ? <Alert tone="success">{t.done}</Alert> : (
          <>
            <p className="text-sm text-ink-2">{t.intro}</p>
            <label className="block text-sm font-medium">{t.email}
              <Field type="email" autoComplete="email" required maxLength={254} readOnly={sent} disabled={busy}
                value={email} onChange={(event) => setEmail(event.target.value)} className="mt-1 w-full border border-rule-2" />
            </label>
            {sent && (
              <>
                <Alert tone="success">{t.sent}</Alert>
                <label className="block text-sm font-medium">{t.pin}
                  <Field required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6}
                    disabled={busy} value={pin} onChange={(event) => setPin(event.target.value.replace(/[^0-9]/g, ''))} className="mt-1 w-full border border-rule-2" />
                </label>
                <label className="block text-sm font-medium">{t.password}
                  <PasswordInput required autoComplete="new-password" maxLength={64} disabled={busy}
                    value={password} onChange={(event) => setPassword(event.target.value)}
                    className="mt-1 min-h-11 w-full rounded-md border border-rule-2 bg-paper px-3" />
                </label>
                <p className="text-xs text-ink-2">{t.rules}</p>
                <label className="block text-sm font-medium">{t.confirm}
                  <PasswordInput required autoComplete="new-password" maxLength={64} disabled={busy}
                    value={confirm} onChange={(event) => setConfirm(event.target.value)}
                    className="mt-1 min-h-11 w-full rounded-md border border-rule-2 bg-paper px-3" />
                </label>
                {confirm && confirm !== password && <p className="text-xs text-danger">{t.mismatch}</p>}
              </>
            )}
            {error && <Alert tone="danger">{t[error] || t.failed}</Alert>}
            <Btn type="submit" variant="primary" className="w-full"
              disabled={busy || (!sent && cooldown > 0) || (sent && (pin.length !== 6 || !validPassword || password !== confirm))}>
              {busy ? t.busy : sent ? t.reset : t.send}
            </Btn>
            {sent && (
              <div className="flex flex-wrap justify-between gap-3 text-sm">
                <button type="button" disabled={busy || cooldown > 0} onClick={send} className="text-accent-strong disabled:opacity-50">
                  {t.resend}{cooldown ? ` (${cooldown}s)` : ''}
                </button>
                <button type="button" disabled={busy} onClick={() => { setSent(false); setError(''); setPin(''); }} className="text-accent-strong">{t.change}</button>
              </div>
            )}
          </>
        )}
        <Link to="/login" className="block text-center text-sm font-semibold text-accent-strong underline">{t.login}</Link>
      </form>
    </AuthLayout>
  );
}
