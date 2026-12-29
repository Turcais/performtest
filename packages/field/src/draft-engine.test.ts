import assert from "node:assert/strict";
import { test } from "node:test";
import type { Draft } from "@performetre/api-client";
import { DraftEngine, type Backup, type DraftRemote, type DraftStore } from "./draft-engine.ts";
import { withValues, type Payload } from "./queue.ts";

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const cell = { test: "Sprint", athlete: "a1" };
const base: Payload = { tests: ["Sprint"], athletes: ["a1"], info: { name: "", held_on: null, location: "", administrator: "" }, values: {}, methods: {}, notes: {}, state: {}, position: null, study: null };
const draft = (version: number, payload: Payload = base, over: Partial<Draft> = {}): Draft =>
  ({ id: "d1", club_id: "c1", client_id: null, version, status: "open", payload, submitted_session_id: null, created_at: "2026-12-28T08:00:00Z", updated_at: "2026-12-28T08:00:00Z", ...over }) as Draft;
const err = (code: string, status: number, details: object = {}) => Object.assign(new Error(code), { code, status, details });
const set = (v: string) => (p: Payload) => withValues(p, cell, { "Süre (sn)": v });
const valueOf = (p: { values?: Payload["values"] }) => p.values?.["a1"]?.["Sprint"]?.["Süre (sn)"];

function memory(initial: Backup | null = null): DraftStore & { now: () => Backup | null } {
  let b = initial;
  return { read: () => b, write: (x) => { b = structuredClone(x); }, clear: () => { b = null; }, now: () => b };
}

/** Sürüm denetimi yapan sahte sunucu; `down` iken ağ hatası. */
function server(start: Draft | null) {
  const s: { current: Draft | null; down: boolean; saves: number; creates: number; remote: Required<DraftRemote> } = {
    current: start, down: false, saves: 0, creates: 0,
    remote: {
      async save(_id, version, payload) {
        s.saves++;
        if (s.down) throw err("common.network", 0);
        if (version !== s.current!.version) throw err("sessions.draft_conflict", 409, { current: s.current });
        s.current = { ...s.current!, version: version + 1, payload: structuredClone(payload) } as Draft;
        return s.current;
      },
      async create(payload) {
        s.creates++;
        if (s.down) throw err("common.network", 0);
        s.current ??= draft(1, structuredClone(payload));
        return s.current;
      },
    },
  };
  return s;
}
const engine = (d: Draft | null, store: DraftStore, remote: DraftRemote) => {
  const e = new DraftEngine({ draft: d, store, remote, saveDelay: 5, retryDelay: 15 });
  e.start();
  return e;
};

test("değişiklik önce yedeğe, sonra sunucuya yazılır; art arda değişiklikler tek istekte gider", async () => {
  const s = server(draft(1));
  const store = memory();
  const e = engine(s.current, store, s.remote);
  e.update(set("1"));
  e.update(set("12"));
  assert.equal(valueOf(store.now()!.payload), "12");
  assert.equal(store.now()!.dirty, true);
  await wait(30);
  assert.equal(s.saves, 1);
  assert.equal(valueOf(s.current!.payload), "12");
  assert.equal(e.getSnapshot().status, "saved");
  assert.equal(store.now()!.dirty, false);
  e.stop();
});

test("çevrimdışıyken yedekte kalır, bağlantı dönünce kendiliğinden gider", async () => {
  const s = server(draft(1));
  const store = memory();
  const e = engine(s.current, store, s.remote);
  s.down = true;
  e.update(set("9"));
  await wait(12);
  assert.equal(e.getSnapshot().status, "offline");
  assert.equal(await e.flush(), false);
  s.down = false;
  await wait(40);
  assert.equal(e.getSnapshot().status, "saved");
  assert.equal(valueOf(s.current!.payload), "9");
  e.stop();
});

test("çevrimdışı başlatılan taslak bağlantı dönünce sunucuda bir kez açılır, sonra kaydedilir", async () => {
  const s = server(null);
  const store = memory({ id: null, version: 0, payload: base, at: "2026-12-28T08:00:00Z", dirty: true });
  s.down = true;
  const e = engine(null, store, s.remote);
  e.update(set("3"));
  await wait(12);
  assert.equal(e.getSnapshot().id, null);
  s.down = false;
  assert.equal(await e.flush(), true);
  assert.equal(e.getSnapshot().id, "d1");
  assert.equal(store.now()!.id, "d1");
  e.update(set("4"));
  assert.equal(await e.flush(), true);
  assert.equal(valueOf(s.current!.payload), "4");
  assert.equal(s.current!.version, 2);
  e.stop();
});

test("açma yanıtı kaybolduysa var olan taslak döner ve yeni değerler üstüne yazılır", async () => {
  const s = server(draft(1, base)); // ilk istek sunucuya ulaşmış, yanıtı kaybolmuş
  const store = memory({ id: null, version: 0, payload: set("7")(base), at: "2026-12-28T08:00:00Z", dirty: true });
  const e = engine(null, store, s.remote);
  await wait(40);
  assert.equal(valueOf(s.current!.payload), "7");
  assert.equal(e.getSnapshot().status, "saved");
  e.stop();
});

for (const keep of ["server", "mine"] as const) {
  test(`çakışmada sessizce üzerine yazılmaz; seçim: ${keep}`, async () => {
    const s = server(draft(1));
    const e = engine(s.current, memory(), s.remote);
    s.current = draft(5, set("50")(base));
    e.update(set("1"));
    await wait(15);
    assert.equal(e.getSnapshot().status, "conflict");
    assert.equal(valueOf(s.current.payload), "50");
    e.resolveConflict(keep);
    await wait(15);
    assert.equal(valueOf(s.current!.payload), keep === "server" ? "50" : "1");
    assert.equal(valueOf(e.getSnapshot().payload), keep === "server" ? "50" : "1");
    assert.equal(e.getSnapshot().status, "saved");
    e.stop();
  });
}

test("açılışta: aynı sürümün üstündeki yedek gönderilir, eski sürümünki kullanıcıya sorulur, temiz yedek yok sayılır", async () => {
  const mine = set("8")(base);
  const s = server(draft(2));
  const a = engine(s.current, memory({ id: "d1", version: 2, payload: mine, at: "2026-12-28T08:00:00Z", dirty: true }), s.remote);
  await wait(20);
  assert.equal(valueOf(s.current!.payload), "8");
  a.stop();

  const old = memory({ id: "d1", version: 1, payload: mine, at: "2026-12-28T08:00:00Z", dirty: true });
  const b = engine(draft(4), old, server(draft(4)).remote);
  assert.ok(b.getSnapshot().restorable);
  assert.equal(valueOf(b.getSnapshot().payload), undefined);
  b.restore(true);
  assert.equal(valueOf(b.getSnapshot().payload), "8");
  b.stop();

  const clean = engine(draft(4), memory({ id: "d1", version: 1, payload: mine, at: "2026-12-28T08:00:00Z", dirty: false }), s.remote);
  assert.equal(clean.getSnapshot().restorable, null);
  clean.stop();
});

test("gönderilmiş taslak değişmez, yedek silinir; sunucu reddi hata koduyla görünür", async () => {
  const store = memory();
  const s = server(draft(1));
  const e = engine(s.current, store, s.remote);
  e.update(set("1"));
  await e.flush();
  e.markSubmitted();
  e.update(set("2"));
  assert.equal(store.now(), null);
  assert.equal(valueOf(e.getSnapshot().payload), "1");

  const bad = engine(draft(1), memory(), { save: async () => { throw err("sessions.invalid_draft", 422); } });
  bad.update(set("1"));
  await wait(10);
  assert.equal(bad.getSnapshot().error, "sessions.invalid_draft");
  bad.stop();
});
