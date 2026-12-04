import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { colors, a11y, typography } from "./index.ts";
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

test("en küçük yazı boyutu 14 px", () => {
  for (const [size] of Object.values(typography.fontSize)) assert.ok(size >= a11y.minFontPx);
});

test("generated/tokens.css güncel", () => {
  const file = new URL("../generated/tokens.css", import.meta.url);
  assert.equal(readFileSync(file, "utf8"), renderCss(), "pnpm --filter @performetre/tokens build çalıştırın");
});
