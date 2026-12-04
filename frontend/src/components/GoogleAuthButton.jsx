import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { usePreferences } from '../lib/preferences.jsx';

const messages = {
  vi: { ACCOUNT_ALREADY_EXISTS: 'Tài khoản đã tồn tại. Vui lòng đăng nhập bằng phương thức đã đăng ký.', GOOGLE_REGISTER_FIRST: 'Chưa có tài khoản. Vui lòng đăng ký bằng Google.', GOOGLE_SESSION_EXPIRED: 'Phiên Google đã hết hạn. Vui lòng thử lại.', GOOGLE_EMAIL_NOT_SUPPORTED: 'Email Google này không được hỗ trợ đăng ký nhanh.', GOOGLE_NOT_CONFIGURED: 'Google Sign-In chưa được cấu hình.', GOOGLE_LOGIN_USER_ONLY: 'Vui lòng dùng phương thức đăng nhập hiện tại.', GOOGLE_PROFILE_INVALID: 'Thông tin hồ sơ chưa hợp lệ.', GOOGLE_INVALID_CREDENTIAL: 'Không xác thực được tài khoản Google.', unavailable: 'Không thể kết nối Google. Vui lòng thử lại hoặc dùng email.', busy: 'Đang xác thực Google…', or: 'Hoặc', retry: 'Thử lại Google' },
  en: { ACCOUNT_ALREADY_EXISTS: 'Account already exists. Please sign in using your existing method.', GOOGLE_REGISTER_FIRST: 'No account yet. Please sign up with Google.', GOOGLE_SESSION_EXPIRED: 'Google session expired. Please try again.', GOOGLE_EMAIL_NOT_SUPPORTED: 'This Google email is not supported for quick registration.', GOOGLE_NOT_CONFIGURED: 'Google Sign-In is not configured.', GOOGLE_LOGIN_USER_ONLY: 'Please use your existing sign-in method.', GOOGLE_PROFILE_INVALID: 'Invalid profile information.', GOOGLE_INVALID_CREDENTIAL: 'Could not verify your Google account.', unavailable: 'Google is unavailable. Retry or use email.', busy: 'Verifying Google…', or: 'Or', retry: 'Retry Google' },
  zh: { ACCOUNT_ALREADY_EXISTS: '账户已存在，请使用原有登录方式。', GOOGLE_REGISTER_FIRST: '尚无账户，请使用 Google 注册。', GOOGLE_SESSION_EXPIRED: 'Google 会话已过期，请重试。', GOOGLE_EMAIL_NOT_SUPPORTED: '此 Google 邮箱不支持快速注册。', GOOGLE_NOT_CONFIGURED: '尚未配置 Google 登录。', GOOGLE_LOGIN_USER_ONLY: '请使用原有登录方式。', GOOGLE_PROFILE_INVALID: '个人资料无效。', GOOGLE_INVALID_CREDENTIAL: '无法验证 Google 账户。', unavailable: '无法连接 Google，请重试或使用邮箱。', busy: '正在验证 Google…', or: '或', retry: '重试 Google' },
};
export function googleError(error, lang = 'vi') {
  const t = messages[lang] || messages.vi;
  return t[error?.detail] || (error?.status === 409 ? t.ACCOUNT_ALREADY_EXISTS : t.unavailable);
}
let sdk;
function loadSdk() {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!sdk) sdk = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client'; script.async = true;
    script.onload = resolve;
    script.onerror = () => { script.remove(); sdk = null; reject(new Error('Google SDK')); };
    document.head.appendChild(script);
  });
  return sdk;
}
export default function GoogleAuthButton({ mode, onSuccess, disabled = false }) {
  const { lang } = usePageTranslation();
  const { mode: themeMode } = usePreferences();
  const t = messages[lang] || messages.vi;
  const mount = useRef(null), callback = useRef(onSuccess), blocked = useRef(disabled);
  callback.current = onSuccess; blocked.current = disabled;
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [retry, setRetry] = useState(0);
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
  useEffect(() => {
    if (!clientId || !mount.current) return;
    let live = true, processing = false;
    const node = mount.current;
    node.replaceChildren(); setError(''); setBusy(false);
    Promise.all([loadSdk(), api.googleChallenge()]).then(([, c]) => {
      if (!live) return;
      const google = window.google.accounts.id;
      google.initialize({client_id: clientId, nonce: c.nonce, auto_select: false, ux_mode: 'popup',
        callback: async response => {
          if (!live || processing || blocked.current) return;
          processing = true; setBusy(true); setError('');
          try {
            const result = await api.googleStart(response.credential, c.challenge, mode);
            if (live) await callback.current(result);
          } catch (e) { if (live) setError(googleError(e, lang)); }
          finally { if (live) setBusy(false); }
        }});
      google.renderButton(node, {type: 'standard', size: 'large', shape: 'rectangular',
        theme: document.documentElement.dataset.theme === 'dark' ? 'filled_black' : 'outline',
        text: mode === 'register' ? 'signup_with' : 'signin_with', logo_alignment: 'center',
        locale: lang === 'zh' ? 'zh-CN' : lang === 'en' ? 'en' : 'vi', width: Math.min(400, Math.floor(node.clientWidth || 300))});
    }).catch(e => { if (live) setError(googleError(e, lang)); });
    return () => { live = false; node.replaceChildren(); };
  }, [clientId, mode, lang, themeMode, retry]);
  if (!clientId) return null;
  return <div className="mb-5 space-y-3">
    <div className={(busy || disabled || error) ? 'pointer-events-none opacity-60' : ''} inert={busy || disabled || !!error ? true : undefined}>
      <div ref={mount} className="flex w-full justify-center" />
    </div>
    {busy && <p role="status" className="text-center text-sm text-muted">{t.busy}</p>}
    {error && <div role="alert" className="space-y-1 text-center text-sm text-danger">{error}<br/><button type="button" className="underline" onClick={() => setRetry(n => n + 1)}>{t.retry}</button></div>}
    <div className="flex items-center gap-3 text-sm text-muted"><span className="h-px flex-1 bg-rule-2"/>{t.or}<span className="h-px flex-1 bg-rule-2"/></div>
  </div>;
}
