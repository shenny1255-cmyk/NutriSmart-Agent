import { useEffect, useState } from 'react';
import { Save, User } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';
import { isValidFullName } from '../lib/validation.js';
import { Btn, Field as TextInput, Alert, useToast, Toast } from '../components/ui.jsx';

const ROLE_LABELS = { ADMIN: 'Quản trị viên', EXPERT: 'Chuyên gia' };

// Hồ sơ cá nhân của Chuyên gia / Quản trị viên: chỉ có thông tin tài khoản, không có hồ sơ sức khỏe.
export default function StaffAccount() {
  const { tr } = usePageTranslation();
  const { toast, show } = useToast();
  const [me, setMe] = useState(null);
  const [fullName, setFullName] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    api.me()
      .then((data) => { setMe(data); setFullName(data.full_name || ''); })
      .catch(() => setErr('Không tải được thông tin tài khoản.'))
      .finally(() => setLoading(false));
  }, []);

  // Backend không cho ADMIN gọi PUT /auth/me nên trang của Quản trị viên chỉ để xem
  const canEdit = me?.role === 'EXPERT';
  const nameValid = isValidFullName(fullName);
  const dirty = canEdit && fullName !== (me.full_name || '');
  const staff = me?.staff_profile;

  async function handleSave(event) {
    event.preventDefault();
    if (!dirty || !nameValid) return;
    setSaving(true);
    setErr('');
    try {
      const updated = await api.updateProfile({ full_name: fullName });
      setMe(updated);
      setFullName(updated.full_name || '');
      show(tr('Đã lưu thông tin thành công!'), 'success');
    } catch (e) {
      setErr(typeof e.detail === 'string' ? e.detail : 'Lưu thất bại, thử lại sau.');
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center">
        <p className="text-base font-medium text-ink-2">{tr('Đang tải thông tin…')}</p>
      </div>
    );
  }
  if (!me) return <Alert tone="danger">{tr(err)}</Alert>;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="font-display text-2xl font-bold tracking-tight">{tr('Thông tin cá nhân')}</h1>

      <form onSubmit={handleSave} className="space-y-6">
        <section className="rounded-md bg-paper-2 p-5 shadow-hairline sm:p-6">
          <div className="mb-4 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
              <User size={20} />
            </span>
            <h2 className="font-display text-lg font-bold">{tr('Tài khoản')}</h2>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Row label={tr('Họ và tên')}>
              <TextInput
                aria-label={tr('Họ và tên')}
                maxLength={100}
                value={fullName}
                disabled={!canEdit}
                onChange={(e) => setFullName(e.target.value)}
                aria-invalid={dirty && !nameValid}
                className={`w-full ${dirty && !nameValid ? 'outline outline-2 outline-danger' : ''}`}
              />
              {dirty && !nameValid && (
                <p className="mt-1 text-xs font-medium text-danger">{tr('Nhập 2-100 ký tự; không dùng emoji hoặc ký tự đặc biệt.')}</p>
              )}
            </Row>
            <Row label="Email" hint={tr('Không thể thay đổi')}>
              <TextInput aria-label="Email" value={me.email} disabled className="w-full" />
            </Row>
            <Row label={tr('Vai trò')}>
              <TextInput aria-label={tr('Vai trò')} value={tr(ROLE_LABELS[me.role] || me.role)} disabled className="w-full" />
            </Row>
          </div>
        </section>

        {staff && (
          <section className="rounded-md bg-paper-2 p-5 shadow-hairline sm:p-6">
            <h2 className="mb-4 font-display text-lg font-bold">{tr('Thông tin công việc')}</h2>
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {[['Mã nhân viên', staff.staff_code], ['Chuyên môn', staff.specialization], ['Bằng cấp', staff.qualification]].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-sm text-ink-2">{tr(label)}</dt>
                  <dd className="text-base font-semibold text-ink">{value || '—'}</dd>
                </div>
              ))}
            </dl>
          </section>
        )}

        {err && <Alert tone="danger">{tr(err)}</Alert>}

        {canEdit && (
          <div className="flex justify-end">
            <Btn type="submit" variant="primary" className="text-base" disabled={saving || !dirty || !nameValid}>
              <Save size={16} />
              {saving ? tr('Đang lưu…') : tr('Lưu thay đổi')}
            </Btn>
          </div>
        )}
      </form>
      <Toast toast={toast} position="top" />
    </div>
  );
}

function Row({ label, hint, children }) {
  return (
    <div>
      <span className="mb-1 block text-base font-semibold text-ink">{label}</span>
      {children}
      {hint && <p className="mt-1 text-sm font-medium text-ink-2">{hint}</p>}
    </div>
  );
}
