"use client";

import type { Draft } from "@performetre/api-client";
import { DraftEngine, type Backup, type DraftStore, type SyncStatus } from "@performetre/field";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "@/lib/api-browser";

export type { SyncStatus };

/** Taslağın bu tarayıcıdaki yedeği (localStorage). Mantık: `@performetre/field` DraftEngine (mobil ile ortak). */
function browserStore(id: string): DraftStore {
  const key = `pf.draft.${id}`;
  return {
    read: () => {
      try {
        const raw = window.localStorage.getItem(key);
        return raw ? (JSON.parse(raw) as Backup) : null;
      } catch {
        return null;
      }
    },
    write: (b) => {
      try {
        window.localStorage.setItem(key, JSON.stringify(b));
      } catch {
        /* depolama dolu ya da kapalı: sunucu kaydı yine çalışır */
      }
    },
    clear: () => {
      try {
        window.localStorage.removeItem(key);
      } catch {
        /* yok say */
      }
    },
  };
}

export function clearBackup(id: string) {
  browserStore(id).clear();
}

export function useDraftSync(draft: Draft) {
  const [engine] = useState(() => new DraftEngine({ draft, store: browserStore(draft.id), remote: { save: api.sessions.saveDraft } }));
  const snap = useSyncExternalStore(engine.subscribe, engine.getSnapshot, engine.getSnapshot);

  // Bağlantı dönünce hemen dene; sayfa kapanırken kaydedilmemiş değişiklik varsa uyar.
  useEffect(() => {
    engine.start();
    const online = () => engine.retry();
    const leave = (e: BeforeUnloadEvent) => {
      if (engine.hasUnsaved()) e.preventDefault();
    };
    window.addEventListener("online", online);
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("online", online);
      window.removeEventListener("beforeunload", leave);
      engine.stop();
    };
  }, [engine]);

  return {
    ...snap,
    update: (fn: Parameters<DraftEngine["update"]>[0]) => engine.update(fn),
    resolveConflict: (keep: "server" | "mine") => engine.resolveConflict(keep),
    restore: (yes: boolean) => engine.restore(yes),
    flush: () => engine.flush(),
    version: () => engine.currentVersion(),
    markSubmitted: () => engine.markSubmitted(),
  };
}
