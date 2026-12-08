// Tên món người dùng tự nhập: gom lại, nhờ backend dịch bằng Gemini rồi báo giao diện vẽ lại.
import { useSyncExternalStore } from 'react';
import { api } from './api.js';
import { addMachineNames, onUnknownFoodName } from './planText.js';

const requested = new Set();
const queue = { en: [], zh: [] };
const listeners = new Set();
let version = 0;
let timer = null;

async function flush() {
  timer = null;
  for (const lang of Object.keys(queue)) {
    while (queue[lang].length) {
      const names = queue[lang].splice(0, 20);
      try {
        const { translations } = await api.translateFoodNames(lang, names);
        if (Object.keys(translations).length) {
          addMachineNames(lang, translations);
          version += 1;
          listeners.forEach((listener) => listener());
        }
      } catch {
        // Không dịch được thì giữ tên gốc
      }
    }
  }
}

onUnknownFoodName((name, lang) => {
  const key = `${lang}:${name}`;
  if (requested.has(key) || name.length > 100 || !localStorage.getItem('access_token')) return;
  requested.add(key);
  queue[lang].push(name);
  if (!timer) timer = setTimeout(flush, 250);
});

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export function useMachineNames() {
  return useSyncExternalStore(subscribe, () => version);
}
