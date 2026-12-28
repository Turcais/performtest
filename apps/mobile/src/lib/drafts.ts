import type { Draft } from "@performetre/api-client";
import { DraftEngine, normalize, type Backup, type Payload } from "@performetre/field";
import * as Crypto from "expo-crypto";
import { api } from "./api";
import { kv } from "./storage";

/**
 * Ölçüm oturumu taslaklarının bu telefondaki deposu ve gönderim kuyruğu.
 *
 * Her taslağın bir yerel kimliği (`key`) vardır: çevrimdışı başlatılanda sunucuya gönderilecek `client_id`,
 * sunucudan açılanda sunucudaki kimlik. Kayıt kullanıcıya bağlıdır: oturum süresi dolup yeniden girilince
 * gönderilmemiş değerler durur; başka biri girerse onları görmez.
 */
export type LocalDraft = { key: string; clubId: string; backup: Backup };
type Stored = { club: string; backup: Backup };

const NONE: LocalDraft[] = [];
let owner = "";
let list: LocalDraft[] | null = null;
export function setDraftOwner(userId: string | null): void {
  if (owner === (userId ?? "")) return;
  owner = userId ?? "";
  list = null;
}

const PREFIX = "pf.draft.";
const path = (key: string) => `${PREFIX}${owner}.${key}`;
const listeners = new Set<() => void>();

function changed() {
  list = null;
  for (const fn of listeners) fn();
}
export function subscribeDrafts(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function read(key: string): Stored | null {
  try {
    const raw = kv.get(path(key));
    return raw ? (JSON.parse(raw) as Stored) : null;
  } catch {
    return null;
  }
}

/** Bu kullanıcının telefondaki taslakları (yeni → eski). Değişmedikçe aynı dizi döner. */
export function localDrafts(): LocalDraft[] {
  if (list) return list;
  if (!owner) return NONE;
  const prefix = path("");
  list = kv.keys().filter((k) => k.startsWith(prefix)).flatMap((k) => {
    const s = read(k.slice(prefix.length));
    return s ? [{ key: k.slice(prefix.length), clubId: s.club, backup: s.backup }] : [];
  }).sort((a, b) => b.backup.at.localeCompare(a.backup.at));
  return list;
}

export const unsentDrafts = () => localDrafts().filter((d) => d.backup.dirty);

export function findLocal(id: string): LocalDraft | null {
  return localDrafts().find((d) => d.key === id || d.backup.id === id) ?? null;
}

export function removeLocal(id: string): void {
  const d = findLocal(id);
  if (!d) return;
  kv.remove(path(d.key));
  changed();
}

export function clearDrafts(): void {
  for (const d of localDrafts()) kv.remove(path(d.key));
  changed();
}

/** Yeni ölçüm oturumu: bağlantı olmasa da hemen açılır; sunucudaki karşılığı ilk değişiklikte arkadan oluşur. */
export function startDraft(clubId: string): string {
  const key = Crypto.randomUUID();
  const backup: Backup = { id: null, version: 0, payload: normalize({}), at: new Date().toISOString(), dirty: false };
  kv.set(path(key), JSON.stringify({ club: clubId, backup } satisfies Stored));
  changed();
  return key;
}

function store(key: string, club: string) {
  return {
    read: () => read(key)?.backup ?? null,
    write: (backup: Backup) => {
      const before = read(key)?.backup;
      kv.set(path(key), JSON.stringify({ club, backup } satisfies Stored));
      list = null;
      // Her tuşta listeyi yeniden çizdirmeyelim: yalnız gönderim durumu ya da sunucu kimliği değişince.
      if (!before || before.dirty !== backup.dirty || before.id !== backup.id) changed();
    },
    clear: () => {
      kv.remove(path(key));
      changed();
    },
  };
}

const open = new Map<string, DraftEngine>();

export function openEngine(clubId: string, key: string, draft: Draft | null): DraftEngine {
  return new DraftEngine({
    draft,
    store: store(key, clubId),
    remote: { save: api.sessions.saveDraft, create: (payload: Payload) => api.sessions.createDraft(clubId, payload, key) },
  });
}
/** Ekrandaki taslağı arka plan gönderimi ayrıca göndermesin. */
export function holdEngine(key: string, engine: DraftEngine): () => void {
  open.set(key, engine);
  return () => void open.delete(key);
}

let syncing: Promise<void> | null = null;
let syncingKey: string | null = null;

/** Arka planda gönderilmekte olan taslak ekranda açılacaksa önce gönderim bitsin (iki eşitleyici çakışmasın). */
export async function whenIdle(key: string): Promise<void> {
  while (syncing && syncingKey === key) await syncing;
}

/** Gönderilmemiş taslakları sırayla gönderir. Çakışan taslak bekler: hangisinin kalacağına kullanıcı karar verir. */
export function syncDrafts(): Promise<void> {
  syncing ??= (async () => {
    try {
      for (const d of unsentDrafts()) {
        const held = open.get(d.key);
        if (held) held.retry();
        else {
          syncingKey = d.key;
          await openEngine(d.clubId, d.key, null).flush();
        }
      }
    } finally {
      syncingKey = null;
      syncing = null;
    }
  })();
  return syncing;
}

/** Açılıp hiçbir şey seçilmeden çıkılan yeni oturum iz bırakmaz. */
export function dropUntouched(key: string): void {
  const d = findLocal(key);
  if (d && !d.backup.id && !d.backup.dirty) removeLocal(d.key);
}

/** Sunucuda artık açık olmayan (gönderilmiş ya da silinmiş) taslakların temiz kopyaları telefondan silinir. */
export function dropClosed(clubId: string, openIds: Set<string>): void {
  const gone = localDrafts().filter((d) => d.clubId === clubId && !d.backup.dirty && !open.has(d.key) && (!d.backup.id || !openIds.has(d.backup.id)));
  if (!gone.length) return;
  for (const d of gone) kv.remove(path(d.key));
  changed();
}
