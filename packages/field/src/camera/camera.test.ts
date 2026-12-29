import assert from "node:assert/strict";
import { test } from "node:test";
import { G, J, RepCounter, cameraSpec, findFlight, gravityCheck, jumpError, jumpHeight, parseCameraResult, readVideoTiming, refineEdge, type Point, type Pose, type PoseSample } from "./index.ts";

const rad = (d: number) => (d * Math.PI) / 180;
const P = (x: number, y: number, v = 0.95): Point => ({ x, y, v });
const blank = (): Pose => Array.from({ length: 33 }, () => P(0.5, 0.5));
const both = (p: Pose, left: number, q: Point) => { p[left] = q; p[left + 1] = { ...q, v: 0.7 }; };

/** Yandan şınav: dirsek açısı verilir. */
function pushup(elbow: number): Pose {
  const p = blank(), h = 0.4 * Math.sin(rad(elbow / 2));
  both(p, J.wristL, P(0.3, 0.8));
  both(p, J.shoulderL, P(0.3, 0.8 - h));
  both(p, J.elbowL, P(0.3 + 0.2 * Math.cos(rad(elbow / 2)), 0.8 - h / 2));
  both(p, J.hipL, P(0.7, 0.8 - h * 0.6));
  both(p, J.kneeL, P(0.95, 0.78));
  both(p, J.ankleL, P(1.2, 0.79));
  return p;
}
/** Yandan mekik: gövdenin yerle açısı. */
function situp(trunk: number): Pose {
  const p = blank();
  both(p, J.hipL, P(0.6, 0.8));
  both(p, J.kneeL, P(0.8, 0.6));
  both(p, J.ankleL, P(0.95, 0.8));
  both(p, J.shoulderL, P(0.6 - 0.3 * Math.cos(rad(trunk)), 0.8 - 0.3 * Math.sin(rad(trunk))));
  return p;
}
/** Önden barfiks: 0 = kollar açık, 1 = çene barda. */
function pullup(up: number): Pose {
  const p = blank(), y = 0.45 - 0.22 * up;
  for (const [s, k] of [[-1, 0], [1, 1]] as const) {
    p[J.wristL + k] = P(0.5 + s * 0.12, 0.2);
    p[J.shoulderL + k] = P(0.5 + s * 0.08, y);
    p[J.elbowL + k] = P(0.5 + s * (0.1 + 0.12 * up), (0.2 + y) / 2 + 0.08 * up);
    p[J.hipL + k] = P(0.5 + s * 0.05, y + 0.25);
    p[J.mouthL + k] = P(0.5 + s * 0.01, y - 0.05);
  }
  return p;
}
const FPS = 20;
/** Her tekrar `period` sn; derinlikler 0–1. */
function run(mode: "pushup" | "situp" | "pullup", pose: (depth: number) => Pose, depths: number[], period = 1.5) {
  const c = new RepCounter(mode);
  let t = 0;
  for (; t < 0.5; t += 1 / FPS) c.push(t, pose(0));
  for (const d of depths) for (let q = 0; q < period * FPS; q++, t += 1 / FPS) c.push(t, pose(d * Math.sin((Math.PI * q) / (period * FPS)) ** 2));
  for (let q = 0; q < 6; q++, t += 1 / FPS) c.push(t, pose(0));
  return c.state;
}

test("tekrar sayımı: tam tekrarlar sayılır, yarım kalan ayrı bildirilir", () => {
  assert.deepEqual(run("pushup", (d) => pushup(172 - 90 * d), [1, 1, 1, 0.55, 1]), { count: 4, incomplete: 1, status: "ok" });
  assert.deepEqual(run("situp", (d) => situp(70 * d), [1, 1, 0.6, 1]), { count: 3, incomplete: 1, status: "ok" });
  assert.deepEqual(run("pullup", pullup, [1, 1, 1, 0.6, 1]), { count: 4, incomplete: 1, status: "ok" });
});

test("tekrar sayımı: hızlı çocuk tekrarı (0,8 sn) kaçmaz", () => {
  assert.equal(run("situp", (d) => situp(72 * d), Array(20).fill(1), 0.8).count, 20);
  assert.equal(run("pushup", (d) => pushup(172 - 90 * d), Array(20).fill(1), 0.8).count, 20);
});

test("tekrar sayımı: başka hareket ve ayakta kol bükme sayılmaz", () => {
  assert.equal(run("situp", (d) => pushup(172 - 90 * d), [1, 1, 1]).count, 0);
  const standing = (d: number) => { const p = pushup(172 - 90 * d); both(p, J.hipL, P(0.3, 1.1)); both(p, J.kneeL, P(0.3, 1.3)); return p; };
  assert.equal(run("pushup", standing, [1, 1, 1]).count, 0);
});

test("tekrar sayımı: kişi kadrajdan çıkınca sayı korunur, duruş yeniden beklenir", () => {
  const c = new RepCounter("pushup");
  let t = 0;
  const go = (from: number, to: number) => { for (let i = 0; i <= 10; i++, t += 0.06) c.push(t, pushup(from + ((to - from) * i) / 10)); };
  go(172, 172); go(172, 82); go(82, 172);
  assert.equal(c.state.count, 1);
  for (let i = 0; i < 40; i++, t += 0.06) c.push(t, null);
  assert.deepEqual(c.state, { count: 1, incomplete: 0, status: "no-person" });
  go(82, 172);
  assert.equal(c.state.count, 1, "inişi görülmeyen hareket sayılmaz");
});

/** 1,60 m boyunda kişi; `flight` sn uçuş; kare hızı ve ağır çekim katı verilir. Nokta titremesi ±0,2 cm. */
function jumper(flight: number, fps: number, slow = 1, noise = 0.002) {
  const scale = 0.7 / 1.6, start = 1, end = 2 + flight, floor = 0.9;
  let seed = 7;
  const n = () => { seed = (seed * 16807) % 2147483647; return (seed / 2147483647 - 0.5) * 2 * noise; };
  return (container: number): PoseSample => {
    const t = Math.round((container / slow) * fps) / fps, u = t - start;
    const air = u > 0 && u < flight ? (G * u * (flight - u)) / 2 : 0;
    const crouch = u <= 0 && u > -0.5 ? 0.3 * Math.sin((Math.PI * -u) / 0.5) : u >= flight && u < flight + 0.4 ? 0.2 * Math.sin((Math.PI * (u - flight)) / 0.4) : 0;
    const p = blank(), y = (m: number) => floor - (m + n()) * scale;
    p[J.nose] = P(0.5, y(1.49 - crouch + air));
    for (const k of [0, 1]) {
      p[J.hipL + k] = P(0.5, y(0.85 - crouch * 0.8 + air));
      p[J.ankleL + k] = P(0.5, y(0.07 + air));
      p[J.toeL + k] = P(0.52, y(0.01 + air));
    }
    return { t: container, pose: container < 0 || t > end ? null : p };
  };
}

for (const [flight, fps, slow] of [[0.45, 240, 1], [0.5, 240, 8], [0.36, 120, 1], [0.6, 120, 4], [0.52, 240, 4]] as const)
  test(`sıçrama: ${flight} sn uçuş, ${fps} kare/sn, ${slow} kat yavaş video`, () => {
    const at = jumper(flight, fps, slow), dur = (2 + flight) * slow, frame = slow / fps;
    const coarse = Array.from({ length: 90 }, (_, i) => at((dur * i) / 90));
    const f = findFlight(coarse)!;
    assert.ok(f, "sıçrama bulunmalı");
    const g = gravityCheck(Array.from({ length: 24 }, (_, i) => at(f.from + ((f.to - f.from) * i) / 24)), f)!;
    assert.equal(g.slowdown, slow);
    assert.ok(Math.abs(g.stature - 1.6) < 0.25, `boy ${g.stature}`);
    const around = (t: number) => { const c = Math.round(t / frame); return Array.from({ length: 81 }, (_, i) => at((c - 40 + i) * frame)); };
    const a = around(f.from), b = around(f.to);
    const T = (b[refineEdge(b, "landing", f)!]!.t - a[refineEdge(a, "takeoff", f)!]!.t) / slow;
    assert.ok(Math.abs(jumpHeight(T) - jumpHeight(flight)) <= jumpError(flight, 1.5 / fps) + 1e-9, `${jumpHeight(T)} ↔ ${jumpHeight(flight)}`);
  });

test("sıçrama: ayakta duran ya da yalnız çömelen kişide sıçrama bulunmaz", () => {
  const at = jumper(0.02, 120);
  assert.equal(findFlight(Array.from({ length: 60 }, (_, i) => at(i / 30))), null);
});

test("yükseklik ve hata payı", () => {
  assert.ok(Math.abs(jumpHeight(0.5) - 30.65) < 0.01);
  assert.ok(jumpError(0.5, 1 / 240) < 0.55 && jumpError(0.5, 1 / 30) > 4);
});

test("mp4 başlığı: kare zamanları ve Android çekim hızı", async () => {
  const u32 = (n: number) => [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
  const s = (x: string) => [...x].map((c) => c.charCodeAt(0));
  const box = (type: string, ...body: number[][]): number[] => { const b = body.flat(); return [...u32(b.length + 8), ...s(type), ...b]; };
  const float = [...new Uint8Array(new Float32Array([240]).buffer)].reverse();
  const stbl = box("stbl", box("stts", u32(0), u32(2), u32(3), u32(1000), u32(2), u32(500)));
  const file = [
    ...box("ftyp", s("isom")), ...box("mdat", Array(50).fill(1)),
    ...box("moov",
      box("trak", box("mdia", box("hdlr", u32(0), u32(0), s("soun")))),
      box("trak", box("mdia", box("mdhd", u32(0), u32(0), u32(0), u32(30_000), u32(0)), box("hdlr", u32(0), u32(0), s("vide")), box("minf", stbl))),
      box("meta", box("keys", u32(0), u32(1), box("mdta", s("com.android.capture.fps"))), box("ilst", [...u32(28), ...u32(1), ...box("data", u32(23), u32(0), float)].slice(0, 28)))),
  ];
  const r = await readVideoTiming(new Blob([new Uint8Array(file)]));
  assert.deepEqual(r?.times.map((t) => Math.round(t * 30_000)), [0, 1000, 2000, 3000, 3500]);
  assert.equal(r?.captureFps, 240);
  assert.equal(await readVideoTiming(new Blob([new Uint8Array(200)])), null);
});

test("ölçülebilen testler ve sayfadan gelen ileti", () => {
  assert.deepEqual(cameraSpec("Dikey Sıçrama (CMJ)", "Deneme 1 (cm)"), { mode: "jump", seconds: null });
  assert.equal(cameraSpec("Dikey Sıçrama Tam Batarya (CMJ + SJ + DJ)", "DJ Deneme 1 (cm)"), null);
  const method = { by: "camera", version: "1", fps: 240, error: 0.5, adjusted: false };
  assert.deepEqual(parseCameraResult(JSON.stringify({ type: "camera-result", value: 31.2, method }), "jump"), { value: 31.2, method });
  for (const bad of ["x", "null", "{}", JSON.stringify({ type: "camera-result", value: 900, method }), JSON.stringify({ type: "camera-result", value: 3, method: { by: "elle" } })])
    assert.equal(parseCameraResult(bad, "jump"), null);
  assert.equal(parseCameraResult(JSON.stringify({ type: "camera-result", value: 3.5, method }), "situp"), null);
});
