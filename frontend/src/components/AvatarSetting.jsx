import { useEffect, useRef, useState } from 'react';
import { Camera, Trash2 } from 'lucide-react';
import { api } from '../lib/api.js';
import { useAdminTranslation } from '../lib/adminTranslations.js';
import { Btn, Modal } from './ui.jsx';

const SIZE = 256; // khung xem trước cũng chính là ảnh sẽ lưu

// Cho kéo ảnh kể cả khi chưa phóng to (phần trống tô trắng), nhưng ảnh không được trôi khỏi khung quá 1/4
function clampView(image, view) {
  const scale = Math.max(SIZE / image.width, SIZE / image.height) * view.zoom;
  const limit = (side) => Math.max(0, (side * scale - SIZE) / 2) + SIZE / 4;
  const clamp = (value, max) => Math.min(max, Math.max(-max, value));
  return { zoom: view.zoom, x: clamp(view.x, limit(image.width)), y: clamp(view.y, limit(image.height)), scale };
}

// Đổi ảnh đại diện trong Thông tin cá nhân: chọn ảnh, chỉnh khung, bấm xác nhận mới lưu.
export default function AvatarSetting() {
  const { trAdmin: t } = useAdminTranslation();
  const [avatar, setAvatar] = useState(null);
  const [image, setImage] = useState(null); // ảnh đang chỉnh
  const [view, setView] = useState({ zoom: 1, x: 0, y: 0 });
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [preview, setPreview] = useState('');
  const canvas = useRef(null);
  const input = useRef(null);
  const drag = useRef(null);

  useEffect(() => {
    api.me().then((me) => setAvatar(me.avatar || null)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!image || !canvas.current) return;
    const { scale, x, y } = clampView(image, view);
    const context = canvas.current.getContext('2d');
    context.fillStyle = '#fff'; // nền trắng cho ảnh PNG trong suốt và phần trống khi kéo lệch
    context.fillRect(0, 0, SIZE, SIZE);
    context.drawImage(image, (SIZE - image.width * scale) / 2 + x, (SIZE - image.height * scale) / 2 + y,
      image.width * scale, image.height * scale);
    setPreview(canvas.current.toDataURL('image/jpeg', 0.85));
  }, [image, view]);

  const move = (next) => setView((current) => {
    const { zoom, x, y } = clampView(image, { ...current, ...next(current) });
    return { zoom, x, y };
  });

  async function pick(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setError('');
    try {
      const bitmap = await createImageBitmap(file);
      setView({ zoom: 1, x: 0, y: 0 });
      setImage(bitmap);
    } catch {
      setError('Không đọc được ảnh này. Hãy chọn ảnh JPG, PNG hoặc WEBP.');
    }
  }

  async function save(next) {
    setBusy(true);
    setError('');
    try {
      await api.updateAvatar(next);
      setAvatar(next);
      setImage(null);
      setRemoving(false);
      window.dispatchEvent(new CustomEvent('avatar-changed', { detail: next })); // cập nhật ảnh trên thanh đầu trang
    } catch (e) {
      setError(e.message || 'Không đổi được ảnh đại diện.');
    } finally {
      setBusy(false);
    }
  }

  const close = () => { setImage(null); setRemoving(false); setError(''); };
  const message = error && <p role="alert" className="mt-2 text-sm text-danger">{t(error)}</p>;

  return (
    <section className="flex flex-wrap items-center gap-4 rounded-md bg-paper-2 p-5 shadow-hairline sm:p-6">
      <span className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-full bg-accent-soft text-accent-strong">
        {avatar ? <img src={avatar} alt={t('Ảnh đại diện')} className="h-full w-full object-cover" /> : <Camera size={26} aria-hidden="true" />}
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="font-display text-lg font-bold">{t('Ảnh đại diện')}</h2>
        <div className="mt-2 flex flex-wrap gap-2">
          <Btn type="button" variant="subtle" size="md" onClick={() => input.current.click()}>
            <Camera size={15} />{t('Đổi ảnh đại diện')}
          </Btn>
          {avatar && (
            <Btn type="button" variant="danger-subtle" size="md" onClick={() => setRemoving(true)}>
              <Trash2 size={15} />{t('Gỡ ảnh đại diện')}
            </Btn>
          )}
        </div>
        {!image && !removing && message}
      </div>
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={pick} />

      <Modal open={Boolean(image)} onClose={close} icon={<Camera size={22} />} title={t('Chỉnh ảnh đại diện')}
        footer={<>
          <Btn type="button" variant="ghost" size="md" onClick={close}>{t('Hủy')}</Btn>
          <Btn type="button" variant="primary" size="md" disabled={busy} onClick={() => save(canvas.current.toDataURL('image/jpeg', 0.85))}>
            {t(busy ? 'Đang tải ảnh…' : 'Xác nhận đổi ảnh')}
          </Btn>
        </>}>
        <div className="mb-3 flex items-end justify-center gap-5">
          <figure className="text-center">
            {preview && <img src={preview} alt={t('Ảnh đại diện mới')} className="mx-auto h-28 w-28 rounded-full border-4 border-paper-3 object-cover" />}
            <figcaption className="mt-1 text-xs text-muted">{t('Trong Cài đặt')}</figcaption>
          </figure>
          <figure className="text-center">
            {preview && <img src={preview} alt="" className="mx-auto h-9 w-9 rounded-full object-cover" />}
            <figcaption className="mt-1 text-xs text-muted">{t('Trên thanh đầu trang')}</figcaption>
          </figure>
        </div>
        <p className="text-center text-sm text-ink-2">{t('Kéo ảnh để chọn vị trí, dùng thanh trượt để phóng to.')}</p>
        <div className="relative mx-auto mt-3 aspect-square w-52 max-w-full overflow-hidden rounded-md">
          <canvas
            ref={(node) => { canvas.current = node; }} width={SIZE} height={SIZE}
            className="h-full w-full cursor-move touch-none"
            onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); drag.current = { x: e.clientX, y: e.clientY }; }}
            onPointerMove={(e) => {
              if (!drag.current) return;
              const ratio = SIZE / e.currentTarget.getBoundingClientRect().width;
              const dx = (e.clientX - drag.current.x) * ratio;
              const dy = (e.clientY - drag.current.y) * ratio;
              drag.current = { x: e.clientX, y: e.clientY };
              move((current) => ({ x: current.x + dx, y: current.y + dy }));
            }}
            onPointerUp={() => { drag.current = null; }}
            onPointerCancel={() => { drag.current = null; }}
          />
          {/* Vòng tròn cho biết phần sẽ hiện trong ảnh đại diện */}
          <span aria-hidden="true" className="pointer-events-none absolute inset-0 rounded-full shadow-[0_0_0_999px_rgba(0,0,0,0.45)]" />
        </div>
        <label className="mt-3 flex items-center gap-3 text-sm text-ink">{t('Phóng to')}
          <input type="range" min="1" max="3" step="0.01" value={view.zoom} className="flex-1 accent-accent-strong"
            onChange={(e) => { const zoom = Number(e.target.value); move(() => ({ zoom })); }} />
        </label>
        {message}
      </Modal>

      <Modal open={removing} onClose={close} icon={<Trash2 size={22} />} tone="danger" title={t('Gỡ ảnh đại diện')}
        footer={<>
          <Btn type="button" variant="ghost" size="md" onClick={close}>{t('Hủy')}</Btn>
          <Btn type="button" variant="danger" size="md" disabled={busy} onClick={() => save(null)}>{t('Xác nhận gỡ')}</Btn>
        </>}>
        <p className="text-sm text-ink-2">{t('Bạn có chắc muốn gỡ ảnh đại diện không?')}</p>
        {message}
      </Modal>
    </section>
  );
}
