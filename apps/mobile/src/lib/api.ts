import { createApiClient } from "@performetre/api-client";
import Constants from "expo-constants";
import { secureToken } from "./secure";

export const API_URL = String(Constants.expoConfig?.extra?.apiUrl ?? "");

let token: string | null = secureToken.read();
let expired: (() => void) | null = null;

export const hasToken = () => token !== null;
export function setToken(next: string | null): void {
  token = next;
  if (next) secureToken.write(next);
  else void secureToken.clear();
}
/** Oturum sunucuda sona erdiğinde (süre, parola değişimi, yönetici) çağrılacak işlev. */
export function onSessionExpired(fn: (() => void) | null): void {
  expired = fn;
}

const TIMEOUT_MS = 20_000;

/** Sahada bağlantı "var ama akmıyor" olabilir: yanıt gelmezse istek kesilir, çevrimdışı sayılır. */
const timedFetch: typeof fetch = async (input, init) => {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), TIMEOUT_MS);
  try {
    return await fetch(input, { ...init, signal: abort.signal });
  } finally {
    clearTimeout(timer);
  }
};

export const api = createApiClient({
  baseUrl: API_URL,
  auth: { kind: "bearer", getToken: () => token },
  fetch: timedFetch,
  onUnauthorized: () => {
    if (token) expired?.();
  },
});

/** Dosya indirmede başlık elle verilir (indirme bizim fetch'imizden geçmez). */
export const authHeader = (): Record<string, string> => (token ? { Authorization: `Bearer ${token}` } : {});
