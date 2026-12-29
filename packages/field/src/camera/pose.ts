/** Vücut noktaları (33 nokta, MediaPipe sırası). x en-boy oranıyla çarpılmış olmalı: iki eksen aynı ölçekte. y aşağı doğru büyür. */
export type Point = { x: number; y: number; v: number };
export type Pose = Point[];
export type PoseSample = { t: number; pose: Pose | null };

export const J = {
  nose: 0, mouthL: 9, mouthR: 10, shoulderL: 11, shoulderR: 12, elbowL: 13, elbowR: 14, wristL: 15, wristR: 16,
  hipL: 23, hipR: 24, kneeL: 25, kneeR: 26, ankleL: 27, ankleR: 28, heelL: 29, heelR: 30, toeL: 31, toeR: 32,
} as const;

/** Çizilecek kemikler. */
export const BONES: readonly (readonly [number, number])[] = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24], [23, 25], [25, 27], [24, 26], [26, 28], [27, 31], [28, 32],
];

export const mid = (a: Point, b: Point): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, v: Math.min(a.v, b.v) });
export const dist = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);

/** b köşesindeki açı (derece, 0–180). */
export function angle(a: Point, b: Point, c: Point): number {
  const ux = a.x - b.x, uy = a.y - b.y, wx = c.x - b.x, wy = c.y - b.y;
  const d = Math.hypot(ux, uy) * Math.hypot(wx, wy);
  return d ? (Math.acos(Math.max(-1, Math.min(1, (ux * wx + uy * wy) / d))) * 180) / Math.PI : 0;
}

/** Doğrunun yatayla açısı (derece, 0–90). */
export const slope = (a: Point, b: Point) => (Math.atan2(Math.abs(a.y - b.y), Math.abs(a.x - b.x)) * 180) / Math.PI;

export function median(xs: number[]): number {
  const s = [...xs].sort((a, b) => a - b);
  const n = s.length;
  return n ? (n % 2 ? s[(n - 1) / 2]! : (s[n / 2 - 1]! + s[n / 2]!) / 2) : Number.NaN;
}
