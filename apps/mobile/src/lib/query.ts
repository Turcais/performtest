import { ApiError } from "@performetre/api-client";
import { createSyncStoragePersister } from "@tanstack/query-sync-storage-persister";
import { focusManager, onlineManager, QueryClient, type Query } from "@tanstack/react-query";
import * as Network from "expo-network";
import { AppState } from "react-native";
import { kv } from "./storage";

/**
 * Çevrimdışı çalışmak için telefonda SAKLANAN sorgular: sporcu listesi, katalog, oturum listesi.
 * Sonuçlar, raporlar ve ham ölçümler saklanmaz; bağlantı ister.
 */
const PERSISTED = new Set(["me", "athletes", "athlete-options", "catalog", "catalog-labels", "sessions", "drafts", "brand", "texts", "study"]);
const DAY = 24 * 60 * 60_000;
export const CACHE_MAX_AGE = 14 * DAY;
export const CACHE_KEY = "pf.cache";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: CACHE_MAX_AGE,
      retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500),
    },
  },
});

export const persister = createSyncStoragePersister({
  key: CACHE_KEY,
  throttleTime: 2_000,
  storage: { getItem: kv.get, setItem: kv.set, removeItem: kv.remove },
});
export const shouldPersist = (q: Query) => q.state.status === "success" && PERSISTED.has(String(q.queryKey[0]));

/** React Native'de tarayıcı olayları yok: ağ ve öne gelme durumu elle bağlanır. */
export function connectManagers(): () => void {
  const apply = (s: Network.NetworkState) => onlineManager.setOnline(s.isConnected !== false && s.isInternetReachable !== false);
  void Network.getNetworkStateAsync().then(apply).catch(() => undefined);
  const net = Network.addNetworkStateListener(apply);
  const app = AppState.addEventListener("change", (s) => focusManager.setFocused(s === "active"));
  return () => {
    net.remove();
    app.remove();
  };
}
