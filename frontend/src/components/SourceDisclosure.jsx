import { useState } from 'react';
import { ChevronDown, BookOpenCheck } from 'lucide-react';
import { usePageTranslation } from '../lib/pageTranslations.js';

// Chỉ dựng các nút nguồn khi mở để danh sách dài không chiếm trang.
export default function SourceDisclosure({ children, title = 'Tài liệu tham khảo' }) {
  const [open, setOpen] = useState(false);
  const { tr } = usePageTranslation();
  return <details className="rounded-md border border-rule-2 bg-paper-2 p-3 text-sm" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="flex cursor-pointer list-none items-center gap-2 font-semibold text-accent-strong [&::-webkit-details-marker]:hidden">
      <BookOpenCheck size={15} aria-hidden="true" />{tr(title)}<ChevronDown size={16} aria-hidden="true" className={`ml-auto transition-transform ${open ? 'rotate-180' : ''}`} />
    </summary>
    {open && <div className="mt-3 space-y-3">{children}</div>}
  </details>;
}
