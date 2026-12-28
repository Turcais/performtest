import Storage from "expo-sqlite/kv-store";

/**
 * Cihazdaki eşzamanlı anahtar-değer deposu (SQLite). Uygulamanın özel alanında durur, telefon yedeğine girmez
 * (`allowBackup: false`). Parola ve oturum anahtarı BURAYA yazılmaz: `secure.ts`.
 */
export const kv = {
  get: (key: string): string | null => Storage.getItemSync(key),
  set: (key: string, value: string): void => Storage.setItemSync(key, value),
  remove: (key: string): void => void Storage.removeItemSync(key),
  keys: (): string[] => Storage.getAllKeysSync(),
};
