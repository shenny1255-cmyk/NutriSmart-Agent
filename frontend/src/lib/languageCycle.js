export const LANGUAGES = [
  {value:'vi', code:'VN', name:'Tiếng Việt'},
  {value:'en', code:'EN', name:'English'},
  {value:'zh', code:'中文', name:'简体中文'},
];

export const normalizeLanguage = value => LANGUAGES.some(item=>item.value===value) ? value : 'vi';
export function nextLanguage(value) {
  const index=LANGUAGES.findIndex(item=>item.value===normalizeLanguage(value));
  return LANGUAGES[(index+1)%LANGUAGES.length].value;
}
