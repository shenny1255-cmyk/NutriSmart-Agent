import { useEffect, useState } from 'react';
import { Plus, X } from 'lucide-react';
import { api } from '../lib/api.js';
import { usePageTranslation } from '../lib/pageTranslations.js';

// Số liệu và tên mục lấy nguyên từ nguồn, kèm đường dẫn để người dùng tự kiểm tra
function SourceLine({ item, tr }) {
  return (
    <p className="rounded-sm bg-paper-3 px-2 py-1.5 text-xs text-ink-2">
      <a className="font-semibold text-accent-strong underline" href={item.source_url} target="_blank" rel="noopener noreferrer">{item.source_title}</a>
      {' '}· {item.source} · {item.kcal ?? '—'} kcal, {tr('đạm')} {item.protein_g ?? '—'} g /100 g
    </p>
  );
}

// Chọn món cụ thể từ Bảng thành phần thực phẩm Việt Nam; mỗi món giữ mã và số trang để tra lại nguồn.
export default function SpecificFoods({ addLabel, items, blockedItems, onChange, max, accentClass }) {
  const { tr, trf } = usePageTranslation();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState(null); // null = chưa tìm
  const [error, setError] = useState('');
  const [found, setFound] = useState(null); // { name, result } sau khi tra nguồn ngoài
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    const term = query.trim();
    setResults(null);
    setError('');
    setFound(null);
    if (!open || !term) return undefined;
    let cancelled = false;
    const timer = setTimeout(() => {
      api.foodComposition(term)
        .then((rows) => { if (!cancelled) setResults(rows || []); })
        .catch(() => { if (!cancelled) setError('Không tìm được món. Thử lại sau.'); });
    }, 250);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [open, query]);

  const taken = new Set([...items, ...blockedItems].map((i) => i.code));
  const full = items.length >= max;
  // Món không có trong bảng: cho tự nhập, máy chủ kiểm tra lại tên
  const name = query.trim().replace(/\s+/g, ' ');
  const custom = /^[\p{L}\p{M}\p{N}_ ,.()-]{2,80}$/u.test(name) ? { code: `custom:${name.toLowerCase()}`, name, book_page: null } : null;
  const add = (item) => { onChange([...items, item]); setQuery(''); setOpen(false); };
  async function lookUp() {
    setSearching(true);
    let result = null;
    try {
      result = (await api.foodLookup(custom.name)).result;
    } catch {
      setError('Không tra được nguồn. Bạn vẫn thêm được món này.');
    }
    setFound({ name: custom.name, result });
    setSearching(false);
  }

  return (
    <div className="space-y-2 border-t border-rule-2 pt-2">
      <div className="flex flex-wrap items-center gap-1.5">
        {items.map((item) => (
          <span key={item.code} className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium ${accentClass}`}>
            {item.name}<span className="opacity-70">· {item.book_page ? `${tr('tr.')} ${item.book_page}` : item.source_url ? 'USDA' : tr('tự thêm')}</span>
            <button type="button" aria-label={`${tr('Bỏ món')} ${item.name}`} onClick={() => onChange(items.filter((i) => i.code !== item.code))}><X size={12} /></button>
          </span>
        ))}
        <button type="button" disabled={full} onClick={() => setOpen((value) => !value)} aria-expanded={open}
          className="inline-flex items-center gap-1 rounded-full border border-dashed border-accent-strong px-3 py-1 text-xs font-semibold text-accent-strong hover:bg-accent-soft disabled:opacity-45">
          <Plus size={13} />{addLabel}
        </button>
        {full && <span className="text-xs text-muted">{trf('Tối đa {0} mục', max)}</span>}
      </div>
      {items.filter((i) => i.source_url).map((item) => <SourceLine key={item.code} item={item} tr={tr} />)}
      {open && !full && (
        <div className="space-y-1">
          <input type="search" autoFocus value={query} onChange={(e) => setQuery(e.target.value)} maxLength={80}
            onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault(); }}
            aria-label={addLabel} placeholder={tr('Gõ tên thực phẩm, ví dụ: rau muống, thịt bò')}
            className="w-full rounded-md border border-rule-2 bg-paper-2 px-3 py-2 text-sm text-ink" />
          {error && <p className="text-xs text-danger">{tr(error)}</p>}
          {results?.length === 0 && <p className="text-xs text-muted">{tr('Không có món này trong bảng.')}</p>}
          {results && custom && !taken.has(custom.code) && (
            <button type="button" disabled={searching} onClick={() => (found?.name === custom.name ? add({ ...custom, ...found.result }) : lookUp())}
              className="flex w-full items-center gap-2 rounded-md border border-dashed border-rule-2 px-3 py-2 text-left text-sm text-ink hover:bg-paper-3">
              <Plus size={14} className="shrink-0" />
              <span><strong>{custom.name}</strong><span className="block text-xs text-muted">{tr(searching ? 'Đang tra nguồn chính thống…'
                : found?.name !== custom.name ? 'Tra dinh dưỡng từ nguồn chính thống'
                  : found.result ? 'Bấm để thêm kèm nguồn bên dưới' : 'Không tìm thấy nguồn phù hợp. Bấm để thêm không kèm số liệu.')}</span></span>
            </button>
          )}
          {custom && found?.name === custom.name && found.result && <SourceLine item={found.result} tr={tr} />}
          {!!results?.length && (
            <ul className="max-h-60 divide-y divide-rule-2 overflow-y-auto rounded-md border border-rule-2 bg-paper-2">
              {results.map((row) => (
                <li key={row.code}>
                  <button type="button" disabled={taken.has(row.code)}
                    onClick={() => add({ code: row.code, name: row.name_vi, book_page: row.book_page })}
                    className="w-full px-3 py-2 text-left hover:bg-paper-3 disabled:opacity-45">
                    <span className="block text-sm font-semibold text-ink">{row.name_vi}</span>
                    <span className="block text-xs text-muted">
                      {row.food_group} · {row.energy_kcal} kcal · {tr('đạm')} {row.protein_g ?? '—'} g /100 g
                      {row.book_page ? ` · ${tr('tr.')} ${row.book_page}` : ''}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
