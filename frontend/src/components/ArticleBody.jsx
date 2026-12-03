import { usePageTranslation } from '../lib/pageTranslations.js';
// Thân bài viết kiểu báo: ## tiêu đề mục, ### tiêu đề phụ, đoạn văn, danh sách, bảng, > trích dẫn,
// ![chú thích](ảnh). Dựng phần tử React trực tiếp, không dùng dangerouslySetInnerHTML.
// Các dòng liền nhau trong một đoạn được nối bằng dấu cách, nên chữ từ PDF cũ (xuống dòng
// giữa câu) vẫn đọc liền mạch. Chỉ hiện ảnh do hệ thống lưu, không tải ảnh từ link ngoài.
import { HeartPulse, Leaf, Baby, Dumbbell, Droplet, Scale, BookOpen } from 'lucide-react';
import { mediaUrl } from '../lib/api.js';

const MEDIA_PREFIX = '/api/v1/media/';
const INLINE = /(\*\*[^*\n]+?\*\*|__[^_\n]+?__|`[^`\n]+`|\*[^*\s\n][^*\n]*?\*)/g;
const IMAGE = /^!\[([^\]]*)\]\(([^)\s]+)\)$/;
const BULLET = /^(\s*)[-*+•]\s+(.*)$/;
const NUMBER = /^(\s*)(\d+)[.)]\s+(.*)$/;

// "| a | b |" → ['a', 'b']; \| là dấu | nằm trong ô
function tableCells(line) {
  const cells = line.replace(/\\\|/g, '\uE000').split('|').map((c) => c.replace(/\uE000/g, '|').trim());
  if (line.startsWith('|')) cells.shift();
  if (/[^\\]\|$/.test(line)) cells.pop();
  return cells;
}

// Dòng kẻ dưới hàng tiêu đề: | --- | :---: | → căn lề từng cột, không phải dòng kẻ thì trả null
function tableAligns(line) {
  if (!line || !line.includes('|')) return null;
  const cells = tableCells(line);
  if (!cells.length || !cells.every((c) => /^:?-+:?$/.test(c))) return null;
  return cells.map((c) => {
    if (c.endsWith(':')) return c.startsWith(':') ? 'text-center' : 'text-right';
    return 'text-left';
  });
}

export function isSystemImage(src) {
  return typeof src === 'string' && src.startsWith(MEDIA_PREFIX);
}

function slugify(text, used) {
  const base = text
    .normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'muc';
  let slug = base;
  let n = 2;
  while (used.has(slug)) slug = `${base}-${n++}`;
  used.add(slug);
  return slug;
}

function plain(text) {
  return text.replace(/\*\*|__|`/g, '').replace(/(^|\s)\*(\S)/g, '$1$2').replace(/(\S)\*(\s|$)/g, '$1$2');
}

// Văn bản Markdown → danh sách khối + mục lục
export function parseArticle(text = '') {
  const blocks = [];
  const toc = [];
  const used = new Set();
  let para = null;
  let list = null;
  const flush = () => {
    if (para) blocks.push({ type: 'p', text: para.join(' ') });
    if (list) blocks.push(list);
    para = null;
    list = null;
  };

  const lines = String(text ?? '').replace(/\r/g, '').split('\n');
  for (let n = 0; n < lines.length; n += 1) {
    const raw = lines[n];
    const line = raw.trim();
    let m;
    if (!line) { flush(); continue; }
    if (/^(?:https?:\/\/|\/api\/v1\/media\/)[^\s]+$/i.test(line) && (isSystemImage(line) || /\.(?:png|jpe?g|webp|gif|svg|avif)(?:[?#].*)?$/i.test(line))) { flush(); continue; }
    const aligns = line.includes('|') ? tableAligns(lines[n + 1]?.trim()) : null;
    const head = aligns && tableCells(line);
    if (head && head.length === aligns.length) {
      flush();
      const rows = [];
      n += 2;
      while (n < lines.length && lines[n].trim().includes('|')) {
        const cells = tableCells(lines[n].trim());
        // Hàng thiếu ô thì thêm ô trống; hàng thừa ô thì dồn vào ô cuối để không mất số liệu
        rows.push(head.map((_, c) => (
          c === head.length - 1 ? cells.slice(c).join(' | ') : cells[c] ?? ''
        )));
        n += 1;
      }
      n -= 1;
      blocks.push({ type: 'table', head, aligns, rows });
      continue;
    }
    if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      flush();
      const level = m[1].length <= 2 ? 2 : 3;
      const label = plain(m[2]);
      const id = slugify(label, used);
      blocks.push({ type: level === 2 ? 'h2' : 'h3', text: m[2], id });
      if (level === 2) toc.push({ id, label });
      continue;
    }
    if ((m = line.match(IMAGE))) {
      flush();
      if (isSystemImage(m[2])) blocks.push({ type: 'img', alt: m[1], src: m[2] });
      continue;
    }
    if (line.startsWith('>')) {
      flush();
      const last = blocks[blocks.length - 1];
      const body = line.replace(/^>\s?/, '');
      if (last?.type === 'quote') last.text += ` ${body}`;
      else blocks.push({ type: 'quote', text: body });
      continue;
    }
    if ((m = raw.match(BULLET)) || (m = raw.match(NUMBER))) {
      const ordered = m.length === 4;
      if (para) { blocks.push({ type: 'p', text: para.join(' ') }); para = null; }
      if (!list || list.ordered !== ordered) {
        if (list) blocks.push(list);
        list = { type: 'list', ordered, start: ordered ? Number(m[2]) : undefined, items: [] };
      }
      list.items.push({ text: ordered ? m[3] : m[2], indent: m[1].length >= 2 });
      continue;
    }
    if (list && /^\s{2,}/.test(raw)) {
      list.items[list.items.length - 1].text += ` ${line}`;
      continue;
    }
    if (list) { blocks.push(list); list = null; }
    para = para ? [...para, line] : [line];
  }
  flush();
  return { blocks, toc };
}

function inline(text, key) {
  text = text.replace(/!?\[([^\]]*)\]\((?:https?:\/\/[^)\s]+\.(?:png|jpe?g|webp|gif|svg|avif)(?:[?#][^)\s]*)?|\/api\/v1\/media\/[^)\s]+)\)/gi, '$1')
    .replace(/(?:https?:\/\/[^\s<>()[\]]+\.(?:png|jpe?g|webp|gif|svg|avif)(?:[?#][^\s<>()[\]]*)?|\/api\/v1\/media\/[^\s<>()[\]]+)/gi, '');
  const out = [];
  let last = 0;
  let i = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const k = `${key}-${i++}`;
    if (tok.startsWith('**') || tok.startsWith('__')) out.push(<strong key={k} className="font-semibold text-ink">{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith('`')) out.push(<code key={k} className="rounded bg-paper-3 px-1 py-0.5 font-mono text-[0.85em]">{tok.slice(1, -1)}</code>);
    else out.push(<em key={k}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export default function ArticleBody({ text, blocks: given, credit, coverSrc }) {
  // Ảnh đã dùng làm ảnh bìa thì không lặp lại trong thân bài
  const cleanCredit = credit && !/https?:|\/api\/v1\/media\//i.test(credit) ? credit : '';
  const blocks = (given || parseArticle(text).blocks).filter((b) => !(b.type === 'img' && coverSrc && b.src === coverSrc));
  let firstPara = true;
  return (
    <>
      {blocks.map((b, i) => {
        if (b.type === 'h2') {
          return <h2 key={i} id={b.id} className="mt-4 scroll-mt-28 font-display text-2xl font-bold leading-tight text-ink sm:text-[28px]">{inline(b.text, `h${i}`)}</h2>;
        }
        if (b.type === 'h3') {
          return <h3 key={i} id={b.id} className="mt-2 scroll-mt-28 font-body text-lg font-bold leading-snug text-ink sm:text-xl">{inline(b.text, `h${i}`)}</h3>;
        }
        if (b.type === 'quote') {
          return (
            <blockquote key={i} className="my-2 border-y border-rule-2 border-t-[3px] border-t-ink py-4 font-display text-xl font-bold leading-snug text-ink sm:text-2xl">
              {inline(b.text, `q${i}`)}
            </blockquote>
          );
        }
        if (b.type === 'img') {
          return (
            <figure key={i} className="my-2 space-y-2">
              <img src={mediaUrl(b.src)} alt={b.alt || ''} loading="lazy" className="w-full max-w-full rounded-md bg-paper-3 object-contain" />
              {(b.alt || cleanCredit) && (
                <figcaption className="font-body text-sm leading-snug text-ink-2">
                  {b.alt && !/https?:|\/api\/v1\/media\//i.test(b.alt) ? b.alt : ''}{b.alt && cleanCredit ? ' ' : ''}{cleanCredit && <span className="text-muted">{cleanCredit}</span>}
                </figcaption>
              )}
            </figure>
          );
        }
        if (b.type === 'table') {
          return (
            <div key={i} role="region" aria-label="Bảng số liệu, cuộn ngang để xem hết" tabIndex={0} className="my-2 max-w-full overflow-x-auto rounded-md shadow-hairline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus">
              <table className="w-full border-collapse font-body text-sm leading-snug">
                <thead className="bg-paper-3 text-ink">
                  <tr>
                    {b.head.map((cell, c) => (
                      <th key={c} scope="col" className={`min-w-24 px-3 py-2.5 font-bold ${b.aligns[c]}`}>{inline(cell, `t${i}-h${c}`)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {b.rows.map((row, r) => (
                    <tr key={r} className="border-t border-rule-2">
                      {row.map((cell, c) => (
                        <td key={c} className={`min-w-24 px-3 py-2.5 align-top ${b.aligns[c]}`}>{inline(cell, `t${i}-${r}-${c}`)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (b.type === 'list') {
          const Tag = b.ordered ? 'ol' : 'ul';
          return (
            <Tag key={i} start={b.ordered ? b.start : undefined} className={`space-y-1.5 pl-6 ${b.ordered ? 'list-decimal' : 'list-disc'} marker:text-accent-strong`}>
              {b.items.map((it, j) => (
                <li key={j} className={it.indent ? 'ml-5' : ''}>{inline(it.text, `l${i}-${j}`)}</li>
              ))}
            </Tag>
          );
        }
        const isFirst = firstPara;
        firstPara = false;
        if (isFirst && b.text.length > 120 && /^\p{L}/u.test(b.text)) {
          // Chữ cái đầu bài lớn kiểu báo (chỉ áp dụng khi mở đầu bằng chữ cái, tránh cắt nhầm ký hiệu ** hoặc ")
          return (
            <p key={i} className="flow-root">
              <span className="float-left mr-2.5 mt-1.5 font-display text-6xl font-extrabold leading-[0.8] text-accent-strong" aria-hidden="true">{b.text[0]}</span>
              <span className="sr-only">{b.text[0]}</span>
              {inline(b.text.slice(1), `p${i}`)}
            </p>
          );
        }
        return <p key={i}>{inline(b.text, `p${i}`)}</p>;
      })}
    </>
  );
}

// Ảnh bìa mặc định theo danh mục khi bài không có ảnh: nền màu + biểu tượng + tên danh mục
const COVER_THEMES = [
  { match: /tim|huyết áp|mạch/i, icon: HeartPulse, bg: 'bg-accent-strong', fg: 'text-accent-ink' },
  { match: /tiểu đường|đường huyết/i, icon: Droplet, bg: 'bg-info', fg: 'text-white' },
  { match: /giảm cân|cân nặng|béo/i, icon: Scale, bg: 'bg-warning-strong', fg: 'text-white' },
  { match: /thể thao|tập|vận động/i, icon: Dumbbell, bg: 'bg-ink', fg: 'text-paper' },
  { match: /mẹ|bé|thai|trẻ/i, icon: Baby, bg: 'bg-danger', fg: 'text-white' },
  { match: /rau|thực phẩm|dinh dưỡng/i, icon: Leaf, bg: 'bg-accent-strong', fg: 'text-accent-ink' },
];

export function CategoryCover({ name, compact = false, className = '' }) {
  const { tr, lang, locale, trf } = usePageTranslation();
  const theme = COVER_THEMES.find((t) => t.match.test(name || '')) || { icon: BookOpen, bg: 'bg-accent-strong', fg: 'text-accent-ink' };
  const Icon = theme.icon;
  return (
    <div
      role="img"
      aria-label={trf('Ảnh bìa mặc định chủ đề {0}', tr(name || 'kiến thức chung'))}
      className={`flex flex-col justify-end ${compact ? 'gap-1 p-4' : 'gap-3 p-6 sm:p-10'} ${theme.bg} ${theme.fg} ${className}`}
    >
      <Icon size={compact ? 32 : 64} strokeWidth={1.6} aria-hidden="true" className="opacity-80" />
      <span className={`font-display font-extrabold ${compact ? 'text-base' : 'text-2xl sm:text-3xl'}`}>{tr(name || 'Kiến thức dinh dưỡng')}</span>
    </div>
  );
}
