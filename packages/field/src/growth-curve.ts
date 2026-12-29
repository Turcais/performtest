import type { Curve } from "@performetre/api-client";

/**
 * Gelişim eğrisinin çizim hesabı (web ve telefon ortak). Bant basamaklıdır: her yaşın kendi norm hücresi; yaşlar
 * arasında ara değer üretilmez. Normu olmayan yaşta bant kesilir. Ekseni ters çevirmez (büyük değer yukarıda).
 */
export type CurveBox = { width: number; height: number; left: number; right: number; top: number; bottom: number };

/** Eksen için yuvarlak aralık: 1, 2, 2,5 ya da 5 × 10ⁿ. */
export function niceTicks(lo: number, hi: number, count: number): number[] {
  const span = hi - lo || Math.abs(hi) || 1;
  const raw = span / Math.max(1, count);
  const base = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * base >= raw * 0.999) ?? 10) * base;
  const out: number[] = [];
  for (let i = Math.ceil(lo / step - 1e-9); i * step <= hi + step * 1e-9; i++) out.push(Number((i * step).toPrecision(12)));
  return out;
}

export function curveLayout(curve: Curve, box: CurveBox, { yTicks = 4, minLabelGap = 44, minAgeGap = 32 } = {}) {
  const bands = curve.bands ?? [];
  const points = curve.points ?? [];
  const from = Math.min(...bands.map((b) => b.from_age), ...points.map((p) => p.age - 0.25));
  const to = Math.max(...bands.map((b) => b.to_age), ...points.map((p) => p.age + 0.25));
  const values = [...bands.flatMap((b) => [b.low, b.high]), ...points.map((p) => p.value)];
  const pad = (Math.max(...values) - Math.min(...values) || 1) * 0.08;
  const min = Math.min(...values), lo = min >= 0 ? Math.max(0, min - pad) : min - pad;
  const hi = Math.max(...values) + pad;
  const x = (age: number) => box.left + ((age - from) / (to - from || 1)) * (box.width - box.left - box.right);
  const y = (v: number) => box.top + (1 - (v - lo) / (hi - lo)) * (box.height - box.top - box.bottom);
  const r = (n: number) => Math.round(n * 10) / 10;

  const runs: (typeof bands)[] = [];
  for (const b of bands) {
    const run = runs[runs.length - 1];
    if (run && Math.abs(run[run.length - 1]!.to_age - b.from_age) < 1e-6) run.push(b);
    else runs.push([b]);
  }
  const edge = (run: typeof bands, pick: (b: (typeof bands)[number]) => number) =>
    run.flatMap((b) => [`${r(x(b.from_age))},${r(y(pick(b)))}`, `${r(x(b.to_age))},${r(y(pick(b)))}`]);
  const line = (pts: string[]) => `M${pts.join("L")}`;
  const middles = runs.flatMap((run) => {
    const known = run.filter((b) => b.mid != null);
    return known.length === run.length ? [line(edge(run, (b) => b.mid!))] : [];
  });

  const first = Math.ceil(from - 1e-6), last = Math.floor(to + 1e-6);
  const perYear = x(1) - x(0);
  const every = Math.max(1, Math.ceil(minAgeGap / perYear));
  const ages: number[] = [];
  for (let a = first; a <= last; a++) if ((a - first) % every === 0) ages.push(a);

  const px = points.map((p) => x(p.age));
  // Değer yazıları üst üste binmesin: son nokta her zaman, öncekiler en az `minLabelGap` uzakta.
  const labelled = new Set<number>();
  let previous = Infinity;
  for (let i = points.length - 1; i >= 0; i--) if (previous - px[i]! >= minLabelGap) { labelled.add(i); previous = px[i]!; }

  return {
    areas: runs.map((run) => `${line([...edge(run, (b) => b.high), ...edge(run, (b) => b.low).reverse()])}Z`),
    edges: runs.flatMap((run) => [line(edge(run, (b) => b.high)), line(edge(run, (b) => b.low))]),
    middles,
    ages: ages.map((age) => ({ age, x: x(age) })),
    ticks: niceTicks(lo, hi, yTicks).map((value) => ({ value, y: y(value) })),
    points: points.map((p, i) => ({ ...p, x: px[i]!, y: y(p.value), labelled: labelled.has(i) })),
    line: points.length > 1 ? points.map((p, i) => `${r(px[i]!)},${r(y(p.value))}`).join(" ") : null,
  };
}
