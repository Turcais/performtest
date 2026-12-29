import { J, median, type Pose, type PoseSample } from "./pose.ts";

/** Standart yer çekimi (m/s²). */
export const G = 9.80665;

/** Uçuş süresinden sıçrama yüksekliği (cm): h = g·t²/8 (Bosco ve ark., 1983). */
export const jumpHeight = (flight: number) => (100 * G * flight * flight) / 8;

/**
 * Kare aralığından gelen en büyük hata (± cm). Ayağın yerden kesilmesi ve yere değmesi en çok birer kare kayabilir;
 * birlikte uçuş süresini en çok bir kare aralığı değiştirir.
 */
export const jumpError = (flight: number, frame: number) => (100 * G * (2 * flight * frame + frame * frame)) / 8;

/** Bundan yavaş çekimde ölçüm yapılmaz (30 kare/sn'de hata ±4 cm'yi bulur) / uyarı verilir. */
export const MIN_JUMP_FPS = 50;
export const GOOD_JUMP_FPS = 100;

const toeY = (p: Pose) => Math.max(p[J.toeL]!.y, p[J.toeR]!.y);
const hipY = (p: Pose) => (p[J.hipL]!.y + p[J.hipR]!.y) / 2;
const height = (p: Pose) => (p[J.ankleL]!.y + p[J.ankleR]!.y) / 2 - p[J.nose]!.y;

export type Flight = { from: number; to: number; ground: number; body: number };

const RISE = 0.03;
const PEAK = 0.045;

/**
 * Seyrek örneklerden sıçramayı bulur: ikisi de yerden kesilen ayaklar + yükselen kalça. Birden çok sıçramada en yükseği.
 * Döndürülen `from`/`to` (sn, videonun kendi zamanı) kaba sınırdır; kesin kare `refineEdge` ile bulunur.
 */
export function findFlight(samples: PoseSample[]): Flight | null {
  const s = samples.filter((x): x is { t: number; pose: Pose } => !!x.pose);
  if (s.length < 8) return null;
  const body = median(s.map((x) => height(x.pose)));
  if (!(body > 0.1)) return null;
  // Zemin: örneklerin çoğunda ayak yerdedir; y aşağı büyüdüğü için üst yarının ortancası.
  const ys = s.map((x) => toeY(x.pose)).sort((a, b) => a - b);
  const ground = median(ys.slice(Math.floor(ys.length / 2)));
  const hip = median(s.filter((x) => ground - toeY(x.pose) < RISE * body).map((x) => hipY(x.pose)));
  let best: { a: number; b: number; peak: number } | null = null;
  for (let i = 0; i < s.length; i++) {
    if (ground - toeY(s[i]!.pose) <= RISE * body) continue;
    let j = i, peak = 0, rise = 0;
    while (j < s.length && ground - toeY(s[j]!.pose) > RISE * body) {
      peak = Math.max(peak, ground - toeY(s[j]!.pose));
      rise = Math.max(rise, hip - hipY(s[j]!.pose));
      j++;
    }
    // Baştan ya da sondan kesik sıçrama ölçülemez.
    if (i > 0 && j < s.length && peak > PEAK * body && rise > 0.02 * body && (!best || peak > best.peak)) best = { a: i, b: j - 1, peak };
    i = j;
  }
  return best ? { from: s[best.a - 1]!.t, to: s[best.b + 1]!.t, ground, body } : null;
}

/**
 * Kenarın kesin karesi. `frames`: kenarın çevresindeki ardışık kareler (artan zaman). Yakın yer düzeyi bu karelerin
 * yerdeki bölümünden yeniden bulunur; ayağın yerden yüksekliği doğruyla sıfıra uzatılır (uçuşun başında ve sonunda hız
 * neredeyse sabittir). Kalkışta havadaki ilk karenin, inişte yere değen ilk karenin sırasını verir.
 */
export function refineEdge(frames: PoseSample[], edge: "takeoff" | "landing", f: Flight): number | null {
  const y = frames.map((x) => (x.pose ? toeY(x.pose) : Number.NaN));
  const order = edge === "takeoff" ? y.map((_, i) => i) : y.map((_, i) => i).reverse(); // yerden havaya doğru
  const grounded = order.filter((i) => Math.abs(f.ground - y[i]!) < RISE * f.body).slice(0, Math.max(4, Math.floor(order.length / 3)));
  if (grounded.length < 2) return null;
  const g = median(grounded.map((i) => y[i]!));
  const rise = (i: number) => g - y[i]!;
  // Kararlı biçimde yükselen ilk kareler.
  const k = order.findIndex((i, n) => rise(i) > 0.02 * f.body && order.slice(n, n + 3).every((q) => !(rise(q) < 0.015 * f.body)));
  if (k < 0) return null;
  // Yalnız kenara bitişik birkaç kare: uzağa gidildikçe yer çekimi eğriliği doğruyu bozar.
  const fit: number[] = [];
  for (const i of order.slice(k, k + 6)) {
    if (!(rise(i) < 0.12 * f.body)) break;
    fit.push(i);
  }
  let cross = order[k]!;
  if (fit.length >= 3) {
    const mx = fit.reduce((a, i) => a + i, 0) / fit.length, my = fit.reduce((a, i) => a + rise(i), 0) / fit.length;
    const num = fit.reduce((a, i) => a + (i - mx) * (rise(i) - my), 0), den = fit.reduce((a, i) => a + (i - mx) ** 2, 0);
    const slope = num / den;
    if (edge === "takeoff" ? slope > 0 : slope < 0) cross = mx - my / slope;
  }
  const at = edge === "takeoff" ? Math.floor(cross) + 1 : Math.ceil(cross);
  return Math.max(0, Math.min(frames.length - 1, at));
}

export type GravityCheck = { stature: number; slowdown: 1 | 2 | 4 | 8 | null };

/**
 * Ağır çekim denetimi. Havadaki kalça yer çekimiyle düşer; görüntüdeki ivme, videonun gerçek zamana göre kaç kat
 * yavaş olduğunu ve (ölçek olarak) kişinin boyunu verir. Yavaşlatılmış video gerçek hız sanılırsa boy 4, 16 ya da 64 kat
 * büyük çıkar: 1–2,2 m aralığına düşüren kat seçilir. Hareket serbest düşüşe uymuyorsa null.
 */
export function gravityCheck(samples: PoseSample[], f: Flight): GravityCheck | null {
  const trim = (f.to - f.from) * 0.12;
  const s = samples.filter((x) => x.pose && x.t > f.from + trim && x.t < f.to - trim).map((x) => ({ t: x.t - (f.from + f.to) / 2, y: hipY(x.pose!) }));
  if (s.length < 6) return null;
  // y = a + b·t + c·t² en küçük kareler (t ortalanmış, çözüm normal denklemlerle).
  const S = (n: number) => s.reduce((q, x) => q + x.t ** n, 0), Y = (n: number) => s.reduce((q, x) => q + x.y * x.t ** n, 0);
  const m = [[s.length, S(1), S(2), Y(0)], [S(1), S(2), S(3), Y(1)], [S(2), S(3), S(4), Y(2)]];
  for (let i = 0; i < 3; i++) for (let r = 0; r < 3; r++) {
    if (r === i) continue;
    const k = m[r]![i]! / m[i]![i]!;
    for (let q = i; q < 4; q++) m[r]![q]! -= k * m[i]![q]!;
  }
  const c = m[2]![3]! / m[2]![2]!, b = m[1]![3]! / m[1]![1]!, a = m[0]![3]! / m[0]![0]!;
  if (!(c > 0)) return null;
  const mean = Y(0) / s.length;
  const total = s.reduce((q, x) => q + (x.y - mean) ** 2, 0), left = s.reduce((q, x) => q + (x.y - a - b * x.t - c * x.t * x.t) ** 2, 0);
  if (!total || 1 - left / total < 0.85) return null;
  // Burun–ayak bileği arası boyun yaklaşık %89'udur.
  const stature = ((f.body / 0.89) * G) / (2 * c);
  const slowdown = ([1, 2, 4, 8] as const).find((k) => stature / (k * k) >= 0.95 && stature / (k * k) <= 2.4) ?? null;
  return { stature: slowdown ? stature / slowdown ** 2 : stature, slowdown };
}
