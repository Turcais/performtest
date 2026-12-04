/**
 * Token'lardan CSS değişkenleri üretir → generated/tokens.css
 * Çalıştırma: pnpm --filter @performetre/tokens build
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { renderCss } from "../src/css.ts";

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "..", "generated", "tokens.css");
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, renderCss());
console.log(`yazıldı: ${out}`);
