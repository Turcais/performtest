/** Yalnız geliştirme önizlemesi (tarayıcı). Dağıtılan uygulama `storage.ts`'i kullanır. */
export const kv = {
  get: (key: string): string | null => window.localStorage.getItem(key),
  set: (key: string, value: string): void => window.localStorage.setItem(key, value),
  remove: (key: string): void => window.localStorage.removeItem(key),
  keys: (): string[] => Object.keys(window.localStorage),
};
