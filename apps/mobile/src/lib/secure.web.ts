/** Yalnız geliştirme önizlemesi: sekme kapanınca silinir. Dağıtılan uygulama `secure.ts`'i kullanır. */
const KEY = "pf_session";
export const secureToken = {
  read: (): string | null => window.sessionStorage.getItem(KEY),
  write: (token: string): void => window.sessionStorage.setItem(KEY, token),
  clear: async (): Promise<void> => window.sessionStorage.removeItem(KEY),
};
