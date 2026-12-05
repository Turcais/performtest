"use client";

import { ApiError, type Draft } from "@performetre/api-client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api-browser";
import { normalize, type Payload } from "./queue";

/**
 * Saha modu taslağı: sunucudaki taslak + bu cihazdaki yedek.
 *
 * - Her değişiklik önce tarayıcı yedeğine (localStorage) yazılır, kısa bir beklemeden sonra sunucuya
 *   `version` ile gönderilir. Ağ yoksa yedek kalır; bağlantı dönünce (ve belirli aralıklarla) yeniden denenir.
 * - Başka bir cihaz aynı taslağı değiştirdiyse sunucu 409 döner: kullanıcı hangisinin kalacağını seçer
 *   (sessizce üzerine yazılmaz).
 * - Yedekte yalnız sporcu kimlikleri ve girilen değerler vardır (ad yok); gönderim ya da silmede temizlenir.
 */
export type SyncStatus = "saved" | "dirty" | "saving" | "offline" | "conflict" | "submitted";

type Backup = { version: number; payload: Payload; at: string };

const key = (id: string) => `pf.draft.${id}`;
const SAVE_DELAY = 700;
const RETRY_DELAY = 10_000;

function readBackup(id: string): Backup | null {
  try {
    const raw = window.localStorage.getItem(key(id));
    return raw ? (JSON.parse(raw) as Backup) : null;
  } catch {
    return null;
  }
}

function writeBackup(id: string, b: Backup) {
  try {
    window.localStorage.setItem(key(id), JSON.stringify(b));
  } catch {
    /* depolama dolu ya da kapalı: sunucu kaydı yine çalışır */
  }
}

export function clearBackup(id: string) {
  try {
    window.localStorage.removeItem(key(id));
  } catch {
    /* yok say */
  }
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function useDraftSync(draft: Draft) {
  const id = draft.id;
  const [payload, setPayload] = useState<Payload>(() => normalize(draft.payload));
  const [status, setStatus] = useState<SyncStatus>(draft.status === "submitted" ? "submitted" : "saved");
  const [conflict, setConflict] = useState<Draft | null>(null);
  const [restorable, setRestorable] = useState<Backup | null>(null);
  const [savedAt, setSavedAt] = useState<Date>(new Date(draft.updated_at));
  const version = useRef(draft.version);
  const latest = useRef<Payload>(normalize(draft.payload));
  const saving = useRef<Promise<void> | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dirty = useRef(false);
  const blocked = useRef(draft.status === "submitted");

  const saveNow = useCallback(async (): Promise<void> => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    if (saving.current) {
      await saving.current;
      if (dirty.current && !blocked.current) return saveNow();
      return;
    }
    if (!dirty.current || blocked.current) return;
    const sent = latest.current;
    dirty.current = false;
    setStatus("saving");
    const run = (async () => {
      try {
        const d = await api.sessions.saveDraft(id, version.current, sent);
        version.current = d.version;
        setSavedAt(new Date(d.updated_at));
        writeBackup(id, { version: d.version, payload: latest.current, at: new Date().toISOString() });
        setStatus(dirty.current ? "dirty" : "saved");
      } catch (e) {
        dirty.current = true;
        if (e instanceof ApiError && e.code === "sessions.draft_conflict") {
          blocked.current = true;
          setConflict((e.details.current as Draft) ?? null);
          setStatus("conflict");
        } else if (e instanceof ApiError && e.code === "sessions.draft_submitted") {
          blocked.current = true;
          setStatus("submitted");
        } else {
          setStatus("offline");
          timer.current = setTimeout(() => void saveNow(), RETRY_DELAY);
        }
      }
    })();
    saving.current = run;
    await run;
    saving.current = null;
    if (dirty.current && !blocked.current && !timer.current) timer.current = setTimeout(() => void saveNow(), SAVE_DELAY);
  }, [id]);

  const update = useCallback(
    (fn: (p: Payload) => Payload) => {
      if (blocked.current && status === "submitted") return;
      const next = fn(latest.current);
      latest.current = next;
      setPayload(next);
      dirty.current = true;
      writeBackup(id, { version: version.current, payload: next, at: new Date().toISOString() });
      if (!blocked.current) {
        setStatus((s) => (s === "offline" ? s : "dirty"));
        if (timer.current) clearTimeout(timer.current);
        timer.current = setTimeout(() => void saveNow(), SAVE_DELAY);
      }
    },
    [id, saveNow, status],
  );

  /** Gönderimden önce: bekleyen değişiklikleri hemen yaz. false → yazılamadı (çevrimdışı/çakışma). */
  const flush = useCallback(async (): Promise<boolean> => {
    if (dirty.current || saving.current) await saveNow();
    return !dirty.current && !blocked.current;
  }, [saveNow]);

  const resolveConflict = useCallback(
    (keep: "server" | "mine") => {
      if (!conflict) return;
      version.current = conflict.version;
      blocked.current = false;
      setConflict(null);
      if (keep === "server") {
        latest.current = normalize(conflict.payload);
        setPayload(latest.current);
        dirty.current = false;
        writeBackup(id, { version: conflict.version, payload: latest.current, at: new Date().toISOString() });
        setStatus("saved");
      } else {
        dirty.current = true;
        void saveNow();
      }
    },
    [conflict, id, saveNow],
  );

  const restore = useCallback(
    (yes: boolean) => {
      const b = restorable;
      setRestorable(null);
      if (!b) return;
      if (yes) update(() => b.payload);
      else writeBackup(id, { version: version.current, payload: latest.current, at: new Date().toISOString() });
    },
    [id, restorable, update],
  );

  // Açılışta: bu cihazda gönderilmemiş değişiklik var mı?
  useEffect(() => {
    if (draft.status === "submitted") return;
    const b = readBackup(id);
    if (!b || same(b.payload, normalize(draft.payload))) return;
    if (b.version === draft.version) {
      // Aynı sürümün üstüne yalnız bu cihazda yapılmış değişiklik: kaybolmasın, gönder.
      latest.current = b.payload;
      setPayload(b.payload);
      dirty.current = true;
      setStatus("dirty");
      timer.current = setTimeout(() => void saveNow(), SAVE_DELAY);
    } else {
      setRestorable(b);
    }
    // yalnız ilk açılışta
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Bağlantı dönünce hemen dene; sayfa kapanırken kaydedilmemiş değişiklik varsa uyar.
  useEffect(() => {
    const online = () => {
      if (dirty.current && !blocked.current) void saveNow();
    };
    const leave = (e: BeforeUnloadEvent) => {
      if (dirty.current || saving.current) e.preventDefault();
    };
    window.addEventListener("online", online);
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("online", online);
      window.removeEventListener("beforeunload", leave);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [saveNow]);

  return {
    payload, update, status, savedAt, conflict, resolveConflict, restorable, restore, flush,
    version: () => version.current,
    markSubmitted: () => {
      blocked.current = true;
      dirty.current = false;
      clearBackup(id);
      setStatus("submitted");
    },
  };
}
