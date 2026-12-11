export function mixWeights(forms, current = {}) {
  if (forms.length === 1) return { [forms[0]]: 100 };
  if (forms.length !== 2) return {};
  if (forms.every(form => Number(current?.[form]) > 0) && forms.reduce((sum, form) => sum + Number(current[form]), 0) === 100) {
    return Object.fromEntries(forms.map(form => [form, Number(current[form])]));
  }
  return { [forms[0]]: 50, [forms[1]]: 50 };
}

export function changeMix(forms, selected, value) {
  if (forms.length !== 2) return mixWeights(forms);
  const first = Math.max(1, Math.min(99, Math.round(Number(value) || 1)));
  return { [selected]:first, [forms.find(form => form !== selected)]:100-first };
}
