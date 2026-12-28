import type { Draft } from "@performetre/api-client";
import { normalize, type Payload } from "./queue.ts";

/**
 * Saha modu taslağının eşitleyicisi: sunucudaki taslak + bu cihazdaki yedek. Web ve mobil aynı sınıfı kullanır.
 *
 * - Her değişiklik ÖNCE cihaz yedeğine yazılır, kısa bir beklemeden sonra sunucuya `version` ile gönderilir.
 *   Ağ yoksa yedek kalır; bağlantı dönünce (`retry`) ve belirli aralıklarla yeniden denenir.
 * - Başka bir cihaz aynı taslağı değiştirdiyse sunucu 409 döner: kullanıcı hangisinin kalacağını seçer
 *   (sessizce üzerine yazılmaz).
 * - Mobilde taslak çevrimdışı da başlatılabilir: sunucuda karşılığı olana kadar `remote.create` denenir.
 *   `client_id` aynı kaldığı için yanıtı kaybolan bir istek ikinci taslak açmaz.
 * - Yedekte yalnız sporcu kimlikleri ve girilen değerler vardır (ad yok); gönderim ya da silmede temizlenir.
 */
export type SyncStatus = "saved" | "dirty" | "saving" | "offline" | "conflict" | "submitted";

/** `id` null: sunucuda henüz karşılığı yok (çevrimdışı başlatıldı). `dirty`: sunucuya ulaşmamış değişiklik var. */
export type Backup = { id: string | null; version: number; payload: Payload; at: string; dirty: boolean };

export type DraftStore = { read(): Backup | null; write(b: Backup): void; clear(): void };

export type DraftRemote = {
  save(id: string, version: number, payload: Payload): Promise<Draft>;
  /** Yalnız çevrimdışı başlatmayı destekleyen istemcide (mobil). */
  create?(payload: Payload): Promise<Draft>;
};

export type DraftSnapshot = {
  id: string | null;
  payload: Payload;
  status: SyncStatus;
  savedAt: Date;
  /** Öbür cihazdaki sürüm; doluysa kullanıcı seçim yapmalı. */
  conflict: Draft | null;
  /** Bu cihazda, sunucudakinden eski bir sürümün üstüne yapılmış gönderilmemiş değişiklik. */
  restorable: Backup | null;
  /** Ağ dışı bir nedenle kaydedilemediyse API hata kodu (ör. seçili sporcu silinmiş). */
  error: string | null;
};

type Options = {
  /** Sunucudaki taslak; çevrimdışı açılışta null (o zaman yedek zorunludur). */
  draft: Draft | null;
  store: DraftStore;
  remote: DraftRemote;
  saveDelay?: number;
  retryDelay?: number;
};

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const codeOf = (e: unknown): string => {
  const code = (e as { code?: unknown } | null)?.code;
  return typeof code === "string" ? code : "";
};
const statusOf = (e: unknown): number => {
  const s = (e as { status?: unknown } | null)?.status;
  return typeof s === "number" ? s : 0;
};

export class DraftEngine {
  private snap: DraftSnapshot;
  private version: number;
  private dirty = false;
  private blocked: boolean;
  private saving: Promise<void> | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private started = false;
  private readonly listeners = new Set<() => void>();
  private readonly store: DraftStore;
  private readonly remote: DraftRemote;
  private readonly saveDelay: number;
  private readonly retryDelay: number;

  constructor({ draft, store, remote, saveDelay = 700, retryDelay = 10_000 }: Options) {
    this.store = store;
    this.remote = remote;
    this.saveDelay = saveDelay;
    this.retryDelay = retryDelay;
    const b = store.read();
    if (!draft && !b) throw new Error("DraftEngine: taslak da yedek de yok");
    const submitted = draft?.status === "submitted";
    this.blocked = submitted;
    this.version = draft?.version ?? b!.version;
    this.snap = {
      id: draft?.id ?? b!.id,
      payload: normalize(draft?.payload ?? b!.payload),
      status: submitted ? "submitted" : "saved",
      savedAt: new Date(draft?.updated_at ?? b!.at),
      conflict: null,
      restorable: null,
      error: null,
    };
    if (submitted || !b) return;
    const mine = normalize(b.payload);
    if (!draft) {
      this.dirty = b.dirty;
      if (this.dirty) this.snap.status = "dirty";
    } else if (b.dirty !== false && !same(mine, this.snap.payload)) {
      if (b.version === draft.version) {
        // Aynı sürümün üstüne yalnız bu cihazda yapılmış değişiklik: kaybolmasın, gönder.
        this.snap.payload = mine;
        this.snap.status = "dirty";
        this.dirty = true;
      } else {
        this.snap.restorable = b;
      }
    }
  }

  readonly getSnapshot = (): DraftSnapshot => this.snap;

  readonly subscribe = (fn: () => void): (() => void) => {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  };

  /** Ekran açılınca: bekleyen değişiklik varsa zamanlayıcıyı kurar. */
  start(): void {
    this.started = true;
    if (this.dirty && !this.blocked) this.schedule(this.saveDelay);
  }

  /** Ekran kapanınca: zamanlayıcı durur (yedek cihazda kalır). */
  stop(): void {
    this.started = false;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  currentVersion(): number {
    return this.version;
  }

  hasUnsaved(): boolean {
    return this.dirty || this.saving !== null;
  }

  /** Bağlantı döndü ya da uygulama öne geldi: bekleyeni hemen dene. */
  retry(): void {
    if (this.dirty && !this.blocked) void this.saveNow();
  }

  update(fn: (p: Payload) => Payload): void {
    if (this.snap.status === "submitted") return;
    const payload = fn(this.snap.payload);
    this.dirty = true;
    this.set({ payload, ...(this.blocked || this.snap.status === "offline" ? {} : { status: "dirty" as const }) });
    this.backup();
    if (!this.blocked) this.schedule(this.saveDelay);
  }

  /** Gönderimden önce: bekleyen değişiklikleri hemen yaz. false → yazılamadı (çevrimdışı/çakışma). */
  async flush(): Promise<boolean> {
    if (this.dirty || this.saving) await this.saveNow();
    return !this.dirty && !this.blocked && this.snap.id !== null;
  }

  resolveConflict(keep: "server" | "mine"): void {
    const c = this.snap.conflict;
    if (!c) return;
    this.version = c.version;
    this.blocked = false;
    if (keep === "server") {
      this.dirty = false;
      this.set({ conflict: null, payload: normalize(c.payload), status: "saved" });
      this.backup();
    } else {
      this.dirty = true;
      this.set({ conflict: null, status: "dirty" });
      this.backup();
      void this.saveNow();
    }
  }

  restore(yes: boolean): void {
    const b = this.snap.restorable;
    if (!b) return;
    this.set({ restorable: null });
    if (yes) this.update(() => normalize(b.payload));
    else this.backup();
  }

  markSubmitted(): void {
    this.blocked = true;
    this.dirty = false;
    this.stop();
    this.store.clear();
    this.set({ status: "submitted" });
  }

  private set(patch: Partial<DraftSnapshot>): void {
    this.snap = { ...this.snap, ...patch };
    for (const fn of this.listeners) fn();
  }

  private backup(): void {
    // Kullanıcı karar vermeden eski yedeğin üstüne yazılmaz: seçim yapılana kadar yedek o değişikliktir.
    if (this.snap.restorable && !this.dirty) return;
    this.store.write({ id: this.snap.id, version: this.version, payload: this.snap.payload, at: new Date().toISOString(), dirty: this.dirty });
  }

  private schedule(ms: number): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    if (this.started) this.timer = setTimeout(() => void this.saveNow(), ms);
  }

  private async saveNow(): Promise<void> {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    if (this.saving) {
      await this.saving;
      if (this.dirty && !this.blocked && this.snap.status !== "offline") return this.saveNow();
      return;
    }
    if (!this.dirty || this.blocked) return;
    this.saving = this.send();
    await this.saving;
    this.saving = null;
    if (this.dirty && !this.blocked && !this.timer) this.schedule(this.snap.status === "offline" ? this.retryDelay : this.saveDelay);
  }

  private async send(): Promise<void> {
    const sent = this.snap.payload;
    this.dirty = false;
    this.set({ status: "saving" });
    try {
      let d: Draft;
      if (this.snap.id) {
        d = await this.remote.save(this.snap.id, this.version, sent);
      } else {
        if (!this.remote.create) throw new Error("create desteklenmiyor");
        d = await this.remote.create(sent);
        // Aynı client_id ile daha önce açılmış taslak dönmüş olabilir: içeriği eskiyse değişiklik yeniden gönderilir.
        if (d.status === "submitted") throw Object.assign(new Error("submitted"), { code: "sessions.draft_submitted" });
        if (!same(normalize(d.payload), sent)) this.dirty = true;
      }
      this.version = d.version;
      this.set({ id: d.id, savedAt: new Date(d.updated_at), error: null, status: this.dirty ? "dirty" : "saved" });
      this.backup();
    } catch (e) {
      this.dirty = true;
      const code = codeOf(e);
      if (code === "sessions.draft_conflict") {
        this.blocked = true;
        const current = (e as { details?: { current?: Draft } }).details?.current ?? null;
        this.set({ conflict: current, status: "conflict" });
      } else if (code === "sessions.draft_submitted") {
        this.blocked = true;
        this.set({ status: "submitted" });
      } else {
        const st = statusOf(e);
        this.set({ status: "offline", error: st >= 400 && st < 500 ? code : null });
      }
    }
  }
}
