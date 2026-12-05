import { chart, colors, motion, normBands, radius, shadow, testVisual, typography, type SemanticColors } from "./index.ts";

const kebab = (s: string) => s.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`);

function themeBlock(mode: "light" | "dark"): string {
  const c: SemanticColors = colors[mode];
  const lines: string[] = [];
  for (const [k, v] of Object.entries(c)) lines.push(`  --pf-${kebab(k)}: ${v};`);
  chart[mode].forEach((v, i) => lines.push(`  --pf-chart-${i + 1}: ${v};`));
  for (const [k, v] of Object.entries(normBands[mode])) lines.push(`  --pf-norm-${k}: ${v};`);
  for (const [k, v] of Object.entries(shadow[mode])) lines.push(`  --pf-shadow-${k}: ${v};`);
  for (const [k, v] of Object.entries(testVisual[mode])) lines.push(`  --tg-${k}: ${v};`);
  lines.push(`  color-scheme: ${mode};`);
  return lines.join("\n");
}

function staticBlock(): string {
  const lines: string[] = [];
  lines.push(`  --pf-font-sans: ${typography.fontFamily.sans};`);
  lines.push(`  --pf-font-arabic: ${typography.fontFamily.arabic};`);
  lines.push(`  --pf-font-mono: ${typography.fontFamily.mono};`);
  for (const [k, v] of Object.entries(radius)) lines.push(`  --pf-radius-${k}: ${v}px;`);
  for (const [k, v] of Object.entries(motion.duration)) lines.push(`  --pf-duration-${k}: ${v}ms;`);
  for (const [k, v] of Object.entries(motion.easing)) lines.push(`  --pf-ease-${k}: ${v};`);
  return lines.join("\n");
}

export function renderCss(): string {
  return `/* Otomatik üretildi: packages/tokens/scripts/build.ts — elle düzenlemeyin. */
:root {
${staticBlock()}
}

:root,
:root[data-theme="light"] {
${themeBlock("light")}
}

:root[data-theme="dark"] {
${themeBlock("dark")}
}

@media (prefers-color-scheme: dark) {
  :root[data-theme="system"] {
${themeBlock("dark").replace(/^/gm, "  ")}
  }
}
`;
}
