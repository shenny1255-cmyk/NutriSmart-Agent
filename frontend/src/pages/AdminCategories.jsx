import { useAdminTranslation } from '../lib/adminTranslations.js';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Pencil, Trash2, FolderTree, Pill, Check, X } from 'lucide-react';
import { api } from '../lib/api.js';
import { categoryNameError } from '../lib/validation.js';
import { TableShell, THead, Tr, Td, Btn, Field, EmptyRow, Card, Modal, Toast, useToast } from '../components/ui.jsx';

export default function AdminCategories() {
  const { trAdmin } = useAdminTranslation();
    const { toast, show } = useToast();
    return (
        <div className="space-y-8">
            <h1 className="font-display text-2xl font-bold tracking-tight">{trAdmin("Danh mục")}</h1>

            <BangDanhMuc
                icon={FolderTree}
                tieuDe={trAdmin("Danh mục tài liệu")}
                moTa={trAdmin("Dùng để phân loại tài liệu tri thức trước khi đưa vào RAG.")}
                cot={trAdmin("Số tài liệu")}
                demKey="so_tai_lieu"
                coSlug
                tai={api.docCategories}
                them={api.createDocCategory}
                sua={api.updateDocCategory}
                xoa={api.deleteDocCategory}
                show={show}
            />

            <Toast toast={toast} position="top" />
        </div>
    );
}

function BangDanhMuc({ icon: Icon, tieuDe, moTa, cot, demKey, coSlug, tai, them, sua, xoa, show }) {
  const { trAdmin } = useAdminTranslation();
    const [items, setItems] = useState([]);
    const [ten, setTen] = useState('');
    const [daChamTen, setDaChamTen] = useState(false);
    const [dangSua, setDangSua] = useState(null);     // id đang sửa inline
    const [tenSua, setTenSua] = useState('');
    const [xoaTarget, setXoaTarget] = useState(null);
    const [busy, setBusy] = useState(false);
    const loiTen = categoryNameError(ten);
    const loiTenSua = categoryNameError(tenSua);

    const load = () => tai().then(setItems).catch(() => setItems([]));
    useEffect(() => { load(); }, []);

    async function themMoi() {
        const t = ten.trim();
        setDaChamTen(true);
        if (loiTen) return;
        setBusy(true);
        try {
            await them({ name: t });
            setTen('');
            setDaChamTen(false);
            show(trAdmin("Đã thêm \"{0}\".", t));
            load();
        } catch (e) {
            show(trAdmin("Không thêm được: {0}", e.message), 'danger');
        } finally {
            setBusy(false);
        }
    }

    async function luuSua(id) {
        const t = tenSua.trim();
        if (loiTenSua) return;
        setBusy(true);
        try {
            await sua(id, { name: t });
            setDangSua(null);
            show(trAdmin("Đã cập nhật tên danh mục."));
            load();
        } catch (e) {
            show(trAdmin("Không sửa được: {0}", e.message), 'danger');
        } finally {
            setBusy(false);
        }
    }

    async function xacNhanXoa() {
        setBusy(true);
        try {
            await xoa(xoaTarget.id);
            show(trAdmin("Đã xóa \"{0}\".", xoaTarget.name));
            setXoaTarget(null);
            load();
        } catch (e) {
            show(trAdmin("Không xóa được: {0}", e.message), 'danger');
        } finally {
            setBusy(false);
        }
    }

    const dangDung = (xoaTarget?.[demKey] ?? 0) > 0;

    return (
        <section className="space-y-3">
            <div className="flex items-center gap-2">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
                    <Icon size={17} strokeWidth={2.2} />
                </span>
                <div>
                    <h2 className="font-display font-semibold">{tieuDe}</h2>
                    <p className="text-sm text-muted">{moTa}</p>
                </div>
            </div>

            <Card className="flex flex-wrap items-start gap-2 p-4">
                <div className="min-w-0 flex-1">
                    <Field
                        value={ten} onChange={(e) => setTen(e.target.value)}
                        onBlur={() => setDaChamTen(true)}
                        onKeyDown={(e) => e.key === 'Enter' && themMoi()}
                        placeholder={trAdmin("Tên {0} mới", tieuDe.toLowerCase())}
                        maxLength={100}
                        disabled={busy}
                        aria-invalid={daChamTen && !!loiTen}
                        className={`w-full ${daChamTen && loiTen ? 'outline outline-2 outline-danger' : ''}`}
                    />
                    <p className={`mt-1 min-h-4 text-xs ${daChamTen && loiTen ? 'text-danger' : 'text-muted'}`}>
                        {daChamTen && loiTen ? trAdmin(loiTen) : trAdmin("Tên danh mục từ 2-100 ký tự và phải chứa chữ cái.")}
                    </p>
                </div>
                <Btn variant="primary" onClick={themMoi} disabled={!!loiTen || busy}>
                    <Plus size={15} />{trAdmin("Thêm")}</Btn>
            </Card>

            <TableShell>
                <THead cols={coSlug ? [trAdmin("Tên"), trAdmin("Đường dẫn (tự động)"), cot, ''] : [trAdmin("Tên"), cot, '']} />
                <tbody>
                    {items.length === 0 && (
                        <EmptyRow colSpan={coSlug ? 4 : 3}>{trAdmin("Chưa có danh mục nào.")}</EmptyRow>
                    )}
                    {items.map((c) => (
                        <Tr key={c.id}>
                            <Td className="font-medium text-ink">
                                {dangSua === c.id ? (
                                    <div>
                                      <div className="flex items-center gap-1">
                                        <Field
                                            value={tenSua} onChange={(e) => setTenSua(e.target.value)} maxLength={100}
                                            onKeyDown={(e) => {
                                                if (e.key === 'Enter') luuSua(c.id);
                                                if (e.key === 'Escape') setDangSua(null);
                                            }}
                                            autoFocus
                                            aria-invalid={!!loiTenSua}
                                            className={`w-48 ${loiTenSua ? 'outline outline-2 outline-danger' : ''}`}
                                        />
                                        <Btn variant="primary" size="sm" onClick={() => luuSua(c.id)} disabled={busy || !!loiTenSua} aria-label={trAdmin("Lưu")}>
                                            <Check size={13} />
                                        </Btn>
                                        <Btn variant="ghost" size="sm" onClick={() => setDangSua(null)} aria-label={trAdmin("Hủy")}>
                                            <X size={13} />
                                        </Btn>
                                      </div>
                                      {loiTenSua && <p className="mt-1 text-xs font-normal text-danger">{trAdmin(loiTenSua)}</p>}
                                    </div>
                                ) : trAdmin(c.name)}
                            </Td>
                            {coSlug && (
                                <Td className="font-mono text-xs text-muted [overflow-wrap:anywhere]">{c.slug}</Td>
                            )}
                            <Td className="text-ink-2 [font-variant-numeric:tabular-nums]">
                                {coSlug && (c[demKey] ?? 0) > 0 ? (
                                    <Link
                                        to={`/articles?category_id=${c.id}`}
                                        className="inline-flex items-center gap-1 font-semibold text-accent-strong underline decoration-accent/40 underline-offset-2 hover:decoration-accent"
                                        title={trAdmin("Xem {0} bài viết trong danh mục {1}", c[demKey], c.name)}
                                    >
                                        {c[demKey]}{" " + trAdmin("bài viết →")}</Link>
                                ) : (
                                    c[demKey] ?? 0
                                )}
                            </Td>
                            <Td className="text-right">
                                {dangSua !== c.id && (
                                    <div className="flex justify-end gap-1">
                                        <Btn
                                            variant="subtle" size="sm"
                                            disabled={busy}
                                            onClick={() => { setDangSua(c.id); setTenSua(c.name); }}
                                        >
                                            <Pencil size={13} />{trAdmin("Sửa")}</Btn>
                                        <Btn variant="danger-subtle" size="sm" disabled={busy} onClick={() => setXoaTarget(c)}>
                                            <Trash2 size={13} />{trAdmin("Xóa")}</Btn>
                                    </div>
                                )}
                            </Td>
                        </Tr>
                    ))}
                </tbody>
            </TableShell>

            <Modal
                open={!!xoaTarget}
                onClose={() => !busy && setXoaTarget(null)}
                icon={<Trash2 size={18} />}
                tone="danger"
                title={trAdmin("Xóa danh mục?")}
                footer={
                    <>
                        <Btn variant="ghost" onClick={() => setXoaTarget(null)} disabled={busy}>{trAdmin("Hủy bỏ")}</Btn>
                        <Btn variant="danger" onClick={xacNhanXoa} disabled={busy}>
                            {busy ? trAdmin("Đang xóa…") : trAdmin("Xóa")}
                        </Btn>
                    </>
                }
            >{"" + trAdmin("Danh mục") + " "}<b className="text-ink">{xoaTarget?.name}</b>{" " + trAdmin("sẽ bị xóa.")}{dangDung ? (
                    <> {xoaTarget[demKey]}{" " + trAdmin("mục đang thuộc danh mục này") + " "}<b>{trAdmin("vẫn được giữ nguyên")}</b>{trAdmin(", chỉ bị bỏ trống phần phân loại.")}</>
                ) : (
                    <>{" " + trAdmin("Danh mục này chưa có mục nào bên trong.")}</>
                )}
            </Modal>
        </section>
    );
}
