import assert from "node:assert/strict";
import { test } from "node:test";
import type { Curve } from "@performetre/api-client";
import { curveLayout, niceTicks } from "./growth-curve.ts";

const box = { width: 640, height: 300, left: 40, right: 10, top: 20, bottom: 30 };
const band = (age: number, low: number, high: number, mid: number | null = (low + high) / 2) =>
  ({ from_age: age, to_age: age + 1, norm_age: age, low, mid, high });
const point = (age: number, value: number) =>
  ({ date: "2026-01-01", age, value, low: null, high: null, position: null });
const curve = (bands: ReturnType<typeof band>[], points: ReturnType<typeof point>[]) =>
  ({ available: true, by_birth_year: false, exact: true, bands, points }) as Curve;

test("eksen aralıkları yuvarlak ve sınırların içinde", () => {
  assert.deepEqual(niceTicks(87, 191, 4), [100, 150]);
  assert.deepEqual(niceTicks(3.9, 5.3, 4), [4, 4.5, 5]);
  assert.deepEqual(niceTicks(0, 1, 4), [0, 0.25, 0.5, 0.75, 1]);
});

test("bant basamaklıdır: yaşlar arasında ara değer yok, doğum gününde dikey geçiş", () => {
  const l = curveLayout(curve([band(9, 90, 150), band(10, 100, 160)], [point(9.5, 120)]), box);
  assert.equal(l.areas.length, 1);
  const top = l.edges[0]!.slice(1).split("L").map((p) => p.split(",").map(Number));
  assert.equal(top.length, 4);
  assert.equal(top[0]![1], top[1]![1]);
  assert.equal(top[1]![0], top[2]![0]);
  assert.notEqual(top[1]![1], top[2]![1]);
});

test("normu olmayan yaşta bant kesilir, ölçüm yine çizilir", () => {
  const l = curveLayout(curve([band(9, 90, 150), band(11, 100, 160)], [point(10.5, 200), point(12.6, 130)]), box);
  assert.equal(l.areas.length, 2);
  assert.ok(l.points.every((p) => p.x >= box.left && p.x <= box.width - box.right && p.y >= box.top && p.y <= box.height - box.bottom));
});

test("yakın noktalarda yalnız son değer yazılır; tek ölçümde çizgi yok; P50 eksikse orta çizgi yok", () => {
  const close = curveLayout(curve([band(9, 90, 150), band(10, 90, 150)], [point(9.5, 120), point(9.6, 124)]), box);
  assert.deepEqual(close.points.map((p) => p.labelled), [false, true]);
  const single = curveLayout(curve([band(9, 90, 150, null)], [point(9.5, 120)]), box);
  assert.equal(single.line, null);
  assert.deepEqual(single.middles, []);
});
