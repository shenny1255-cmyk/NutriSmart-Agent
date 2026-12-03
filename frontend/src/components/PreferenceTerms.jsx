import { usePageTranslation } from '../lib/pageTranslations.js';
import { useState } from 'react';
import { customHealthTermError } from '../lib/validation.js';
export default function PreferenceTerms({label, values, onChange}) {
  const { tr, lang, locale, trf } = usePageTranslation();
 const [input,setInput]=useState('');
 const term=input.trim().replace(/\s+/g,' ');
 const error=term && (customHealthTermError(term) || (values.some(v=>v.toLocaleLowerCase('vi')===term.toLocaleLowerCase('vi')) ? 'Đã có trong danh sách' : ''));
 const add=()=>{if(term && !error && values.length<10){onChange([...values,term]);setInput('');}};
 return <div className="mt-3 space-y-2"><label className="block text-sm font-semibold">{label}<input className="w-full rounded border border-rule-2 bg-paper-2 p-2" value={input} maxLength={80} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();add();}}} /></label><button type="button" disabled={!term || !!error || values.length>=10} onClick={add} className="text-accent-strong disabled:opacity-50">{tr("+ Thêm")}</button>{error && <p className="text-danger text-xs">{tr(error)}</p>}<div className="flex flex-wrap gap-2">{values.map(v=><button type="button" key={v} onClick={()=>onChange(values.filter(x=>x!==v))} className="rounded bg-paper-3 px-2 py-1">{v} ×</button>)}</div></div>;
}
