import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { accents, colors, a11y, testVisual, typography } from "./index.ts";
import { contrastRatio } from "./contrast.ts";
import { renderCss } from "./css.ts";

// Her (yazı, zemin) çifti en az 4.5:1 olmalı.
const pairs: Array<[keyof typeof colors.light, keyof typeof colors.light]> = [
  ["text", "canvas"], ["text", "surface"], ["text", "surfaceSunken"], ["text", "surfaceRaised"],
  ["textMuted", "canvas"], ["textMuted", "surface"], ["textMuted", "surfaceSunken"],
  ["textSubtle", "surface"], ["textSubtle", "canvas"],
  ["primaryText", "primary"], ["primaryText", "primaryHover"],
  ["primary", "surface"], ["primary", "canvas"],
  ["primarySoftText", "primarySoft"],
  ["success", "surface"], ["warning", "surface"], ["danger", "surface"], ["info", "surface"],
  ["success", "successSoft"], ["warning", "warningSoft"], ["danger", "dangerSoft"], ["info", "infoSoft"],
];

for (const mode of ["light", "dark"] as const) {
  for (const [fg, bg] of pairs) {
    test(`${mode}: ${fg} / ${bg} ≥ ${a11y.minContrast}`, () => {
      const r = contrastRatio(colors[mode][fg], colors[mode][bg]);
      assert.ok(r >= a11y.minContrast, `${r.toFixed(2)} < ${a11y.minContrast}`);
    });
  }
}

for (const mode of ["light", "dark"] as const) {
  test(`${mode}: test görseli çizgisi ve etiketi yüzeyde ≥ ${a11y.minContrast}`, () => {
    const v = testVisual[mode];
    for (const fg of [v.murekkep, v.ikincil, v.ana]) assert.ok(contrastRatio(fg, v.yuzey) >= a11y.minContrast, fg);
    for (const fg of [v.forma, v.sort, v.rakip]) assert.ok(contrastRatio(fg, v.yuzey) >= 3, `figür ${fg}`);
  });
}

for (const [name, modes] of Object.entries(accents)) {
  for (const mode of ["light", "dark"] as const) {
    test(`vurgu ${name} (${mode}) kontrastı yeterli`, () => {
      const c = { ...colors[mode], ...modes[mode] };
      for (const [fg, bg] of pairs) {
        const r = contrastRatio(c[fg], c[bg]);
        assert.ok(r >= a11y.minContrast, `${fg}/${bg} ${r.toFixed(2)}`);
      }
      assert.ok(contrastRatio(c.focusRing, c.surface) >= 3, "odak halkası");
    });
  }
}

test("en küçük yazı boyutu 14 px", () => {
  for (const [size] of Object.values(typography.fontSize)) assert.ok(size >= a11y.minFontPx);
});

test("generated/tokens.css güncel", () => {
  const file = new URL("../generated/tokens.css", import.meta.url);
  assert.equal(readFileSync(file, "utf8"), renderCss(), "pnpm --filter @performetre/tokens build çalıştırın");
});
