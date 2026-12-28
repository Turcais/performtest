import * as SecureStore from "expo-secure-store";

const KEY = "pf_session";
// Yedekten başka telefona taşınmaz; telefon açılışından sonra bir kez kilit açılmadan okunamaz.
const OPTIONS: SecureStore.SecureStoreOptions = { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY };

/** Oturum anahtarı: Android Keystore / iOS Keychain. */
export const secureToken = {
  read: (): string | null => {
    try {
      return SecureStore.getItem(KEY, OPTIONS);
    } catch {
      return null; // anahtar bozulduysa (ör. cihaz geri yüklendi) yeniden oturum açılır
    }
  },
  write: (token: string): void => SecureStore.setItem(KEY, token, OPTIONS),
  clear: (): Promise<void> => SecureStore.deleteItemAsync(KEY, OPTIONS),
};
