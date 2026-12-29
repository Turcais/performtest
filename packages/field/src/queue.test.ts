import assert from "node:assert/strict";
import { test } from "node:test";
import type { CameraMethod } from "./camera/tests.ts";
import {
  advance, cellState, currentCell, fold, normalize, parseEntry, phaseAt, prune, stepBack, textOptions, toApiValues, valueCount, withMeasured, withValues,
} from "./index.ts";

const p = normalize({ tests: ["T1", "T2"], athletes: ["a", "b"] });

test("sıra test bazlıdır; atlanan ve ölçülen hücreler geçilir, bitince null", () => {
  assert.deepEqual(currentCell(p), { test: "T1", athlete: "a" });
  let x = advance(p, { test: "T1", athlete: "a" }, "done");
  assert.deepEqual(currentCell(x), { test: "T1", athlete: "b" });
  x = advance(x, { test: "T1", athlete: "b" }, "absent");
  assert.deepEqual(currentCell(x), { test: "T2", athlete: "a" });
  assert.deepEqual(currentCell(stepBack(x, { test: "T2", athlete: "a" })), { test: "T1", athlete: "b" });
  assert.equal(stepBack(p, { test: "T1", athlete: "a" }), p);
  x = advance(advance(x, { test: "T2", athlete: "a" }, "done"), { test: "T2", athlete: "b" }, "done");
  assert.equal(currentCell(x), null);
});

test("değer girilen hücre gelmedi sayılmaz; gelmedi işareti değeri siler; listeden çıkan temizlenir", () => {
  const c = { test: "T1", athlete: "a" };
  let x = withValues(p, c, { V: "12,5", W: " " });
  assert.equal(valueCount(x), 1);
  x = advance(x, c, "absent");
  assert.equal(valueCount(x), 0);
  assert.equal(cellState(withValues(x, c, { V: "1" }), c), undefined);
  assert.deepEqual(prune({ ...withValues(p, c, { V: "1" }), athletes: ["b"] }).values, {});
});

test("kamera ölçümü: değer elle değişince ölçüm bilgisi düşer, öbür alan değişince kalır", () => {
  const c = { test: "T1", athlete: "a" }, m: CameraMethod = { by: "camera", version: "1", fps: 240, error: 0.9, adjusted: false };
  const x = withMeasured(p, c, "V", "31,2", m);
  assert.deepEqual(x.values.a!.T1, { V: "31,2" });
  assert.deepEqual(x.methods, { a: { T1: { V: m } } });
  assert.deepEqual(withValues(x, c, { V: "31,2", W: "4" }).methods, x.methods);
  assert.deepEqual(withValues(x, c, { V: "31,3" }).methods, {});
  assert.deepEqual(withMeasured(x, c, "W", "30", m).methods, { a: { T1: { V: m, W: m } } });
  assert.deepEqual(advance(x, c, "absent").methods, {});
  assert.deepEqual(prune({ ...x, tests: ["T2"] }).methods, {});
  assert.deepEqual(normalize(x).methods, x.methods);
});

test("sayı girişi: virgül ve nokta; seçenekli değişken; API biçimi", () => {
  assert.equal(parseEntry("12,5"), 12.5);
  assert.equal(parseEntry(" "), null);
  assert.ok(Number.isNaN(parseEntry("1,2,3")));
  assert.deepEqual(textOptions("Baskın El (Sağ/Sol)"), ["Sağ", "Sol"]);
  assert.deepEqual(toApiValues({ V: "3,5", "El (Sağ/Sol)": "Sol", X: "" }, ["V", "El (Sağ/Sol)", "X"]), { V: 3.5, "El (Sağ/Sol)": "Sol" });
  assert.equal(toApiValues({ V: "abc" }, ["V"]), null);
});

test("SWFT evreleri 30/20/30/20/30/60; arama ı/i ve aksan ayırmaz", () => {
  assert.deepEqual([0, 29.9, 30, 50, 149, 210].map((t) => { const r = phaseAt(t); return r && `${r.phase.kind}${r.phase.n}:${r.left}`; }),
    ["work1:30", "work1:1", "rest1:20", "work2:30", "recovery3:41", null]);
  assert.equal(fold("IŞIL Çağrı"), "isil cagri");
});
