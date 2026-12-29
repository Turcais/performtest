import type { DraftPayload, NoteTag } from "@performetre/api-client";
import type { CameraMethod } from "./camera/tests.ts";

/** Taslak içeriği, bütün alanları dolu (API varsayılanları istemcide de uygulanır). */
export type Payload = Required<Omit<DraftPayload, "position" | "info" | "study" | "methods">> & {
  /** Kamerayla ölçülen değişkenler: {sporcu: {test: {değişken: ölçüm bilgisi}}}. */
  methods: Record<string, Record<string, Record<string, CameraMethod>>>;
  info: { name: string; held_on?: string | null; location: string; administrator: string };
  position?: DraftPayload["position"];
  /** Çalışmanın ölçüm zamanı; doluysa oturumun adı çalışmadan gelir. */
  study?: DraftPayload["study"];
};

export function normalize(p: DraftPayload): Payload {
  return {
    tests: p.tests ?? [],
    athletes: p.athletes ?? [],
    info: { name: p.info?.name ?? "", held_on: p.info?.held_on ?? null, location: p.info?.location ?? "", administrator: p.info?.administrator ?? "" },
    values: p.values ?? {},
    methods: (p.methods ?? {}) as Payload["methods"],
    notes: p.notes ?? {},
    state: p.state ?? {},
    position: p.position ?? null,
    study: p.study ?? null,
  };
}

/** Eski ortak.METIN_DEGISKEN_KALIBI: bu değişkenler sayı değil seçenektir (ör. "Baskın El (Sağ/Sol)"). */
export const TEXT_VARIABLE = /\((Sağ\/Sol|Geçti\/Kalmadı|E\/K)\)/;
export const NOTE_TAGS: NoteTag[] = ["tired", "suspected_injury", "slippery_surface", "repeated"];

export function textOptions(variable: string): string[] | null {
  const m = TEXT_VARIABLE.exec(variable);
  return m ? m[1]!.split("/") : null;
}

/** Eski sayi_girdisi: virgül ya da nokta; boş → null; sayı değilse NaN. */
export function parseEntry(s: string | undefined): number | null {
  const v = (s ?? "").trim().replace(/\s/g, "").replace(",", ".");
  if (!v) return null;
  return /^[-+]?(\d+\.?\d*|\.\d+)$/.test(v) ? Number(v) : Number.NaN;
}

export type Cell = { test: string; athlete: string };

/** Test bazlı sıra (eski ot_kuyrugu): aynı test sporcudan sporcuya, sonra sıradaki test. */
export function queue(p: Payload): Cell[] {
  return p.tests.flatMap((test) => p.athletes.map((athlete) => ({ test, athlete })));
}

export function cellState(p: Payload, c: Cell): "done" | "absent" | undefined {
  return p.state?.[c.athlete]?.[c.test];
}

/** Eski ot_siradaki: `after`dan sonraki ilk bekleyen hücre; başa sarar; hepsi bittiyse null. */
export function nextPending(p: Payload, after?: Cell | null): Cell | null {
  const q = queue(p);
  const i = after ? q.findIndex((c) => c.test === after.test && c.athlete === after.athlete) : -1;
  const start = i >= 0 ? i + 1 : 0;
  for (const c of [...q.slice(start), ...q.slice(0, start)]) if (!cellState(p, c)) return c;
  return null;
}

export function currentCell(p: Payload): Cell | null {
  const pos = p.position;
  if (pos && p.tests.includes(pos.test) && p.athletes.includes(pos.athlete_id) && !cellState(p, { test: pos.test, athlete: pos.athlete_id }))
    return { test: pos.test, athlete: pos.athlete_id };
  return nextPending(p, pos ? { test: pos.test, athlete: pos.athlete_id } : null);
}

export function cellValues(p: Payload, c: Cell): Record<string, string> {
  return p.values?.[c.athlete]?.[c.test] ?? {};
}

export function valueCount(p: Payload): number {
  return Object.values(p.values ?? {}).reduce(
    (n, byTest) => n + Object.values(byTest).reduce((m, vars) => m + Object.values(vars).filter((v) => v.trim()).length, 0),
    0,
  );
}

type Nested<T> = Record<string, Record<string, T>>;

function setNested<T>(obj: Nested<T> | undefined, a: string, b: string, v: T | undefined): Nested<T> {
  const out: Nested<T> = { ...(obj ?? {}) };
  const inner = { ...(out[a] ?? {}) };
  if (v === undefined) delete inner[b];
  else inner[b] = v;
  if (Object.keys(inner).length) out[a] = inner;
  else delete out[a];
  return out;
}

export function withValues(p: Payload, c: Cell, values: Record<string, string>): Payload {
  const clean = Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim()));
  const next: Payload = { ...p, values: setNested(p.values, c.athlete, c.test, Object.keys(clean).length ? clean : undefined) };
  // Kameranın ölçtüğü değer elle değişince artık kamera ölçümü değildir.
  const before = cellValues(p, c), methods = Object.entries(cellMethods(p, c)).filter(([v]) => clean[v] !== undefined && clean[v] === before[v]);
  next.methods = setNested(p.methods, c.athlete, c.test, methods.length ? Object.fromEntries(methods) : undefined);
  // Değer girilen hücre "gelmedi" olamaz (eski _ot_deger_cb).
  if (Object.keys(clean).length && cellState(p, c) === "absent") next.state = setNested(p.state, c.athlete, c.test, undefined);
  return next;
}

export function cellMethods(p: Payload, c: Cell): Record<string, CameraMethod> {
  return p.methods?.[c.athlete]?.[c.test] ?? {};
}

/** Kameranın ölçtüğü ve antrenörün onayladığı değeri, ölçüm bilgisiyle birlikte yazar. */
export function withMeasured(p: Payload, c: Cell, variable: string, value: string, method: CameraMethod): Payload {
  const next = withValues(p, c, { ...cellValues(p, c), [variable]: value });
  return { ...next, methods: setNested(next.methods, c.athlete, c.test, { ...cellMethods(next, c), [variable]: method }) };
}

export function withState(p: Payload, c: Cell, s: "done" | "absent" | undefined): Payload {
  let next: Payload = { ...p, state: setNested(p.state, c.athlete, c.test, s) };
  if (s === "absent") next = { ...next, values: setNested(next.values, c.athlete, c.test, undefined), methods: setNested(next.methods as Nested<Record<string, CameraMethod>>, c.athlete, c.test, undefined) };
  return next;
}

export function withNote(p: Payload, c: Cell, note: { tags: NoteTag[]; text: string }): Payload {
  const empty = !note.tags.length && !note.text.trim();
  return { ...p, notes: setNested(p.notes, c.athlete, c.test, empty ? undefined : note) };
}

/** Listeden çıkan test/sporcunun değerleri, notları ve durumu da çıkar (sunucu "not_in_draft" saymasın). */
export function prune(p: Payload): Payload {
  const tests = new Set(p.tests);
  const athletes = new Set(p.athletes);
  const keep = <T,>(o: Nested<T> | undefined): Nested<T> =>
    Object.fromEntries(
      Object.entries(o ?? {})
        .filter(([a]) => athletes.has(a))
        .map(([a, byTest]) => [a, Object.fromEntries(Object.entries(byTest).filter(([t]) => tests.has(t)))] as const)
        .filter(([, byTest]) => Object.keys(byTest).length),
    );
  const pos = p.position && tests.has(p.position.test) && athletes.has(p.position.athlete_id) ? p.position : null;
  return { ...p, values: keep(p.values), methods: keep(p.methods), notes: keep(p.notes), state: keep(p.state), position: pos };
}

export function todayIso(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Ekrandaki metin değerler → API biçimi (sayı ya da seçenek). Sayı olmayan alan varsa ya da hepsi boşsa null. */
export function toApiValues(values: Record<string, string>, variables: string[]): Record<string, number | string> | null {
  const out: Record<string, number | string> = {};
  for (const v of variables) {
    const raw = values[v]?.trim();
    if (!raw) continue;
    if (textOptions(v)) out[v] = raw;
    else {
      const n = parseEntry(raw);
      if (n === null || Number.isNaN(n)) return null;
      out[v] = n;
    }
  }
  return Object.keys(out).length ? out : null;
}

/** Hücreyi verilen durumla kapatır ve sıradaki bekleyen hücreye geçer. */
export function advance(p: Payload, c: Cell, s: "done" | "absent"): Payload {
  const next = withState(p, c, s);
  const n = nextPending(next, c);
  return { ...next, position: n ? { test: n.test, athlete_id: n.athlete } : null };
}

/** Bir önceki hücreyi yeniden açar ve ona döner; ilk hücredeyse değişiklik yok. */
export function stepBack(p: Payload, c: Cell): Payload {
  const q = queue(p);
  const prev = q[q.findIndex((x) => x.test === c.test && x.athlete === c.athlete) - 1];
  return prev ? { ...withState(p, prev, undefined), position: { test: prev.test, athlete_id: prev.athlete } } : p;
}
