// Koddaki her sabit çeviri anahtarı tr.json'da var mı? (değişken anahtarların sabit ön eki denetlenir)
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
const root = new URL("../src/", import.meta.url);
const tr = JSON.parse(readFileSync(new URL("../../../packages/i18n/messages/tr.json", import.meta.url), "utf8"));
const has = (path) => path.split(".").reduce((o, k) => (o && typeof o === "object" ? o[k] : undefined), tr) !== undefined;
let bad = 0;
for (const f of readdirSync(root, { recursive: true }).filter((x) => /\.tsx?$/.test(x))) {
  const src = readFileSync(new URL(f, root), "utf8");
  // Bileşen başına ad alanı: her bildirim, aynı adın sonraki bildirimine kadar geçerlidir.
  const scope = {};
  const re = /const (\w+) = useTranslations\((?:"([^"]*)")?\)|\b(\w+)(?:\.rich|\.has)?\(\s*(?:"([\w.]+)"|`([\w.]*)\$\{[^`]*`)/g;
  for (const m of src.matchAll(re)) {
    if (m[1]) { scope[m[1]] = m[2] ?? ""; continue; }
    if (!(m[3] in scope)) continue;
    const key = [scope[m[3]], m[4] ?? m[5]?.replace(/\.?[^.]*$/, "")].filter(Boolean).join(".");
    if (key && !has(key)) { bad++; console.error(`${f}: ${key}`); }
  }
  for (const m of src.matchAll(/\bt\(\s*[\w. =!]+\? "([\w.]+)" : "([\w.]+)"\)/g)) for (const k of [m[1], m[2]]) {
    const key = [scope.t, k].filter(Boolean).join(".");
    if (!has(key)) { bad++; console.error(`${f}: ${key}`); }
  }
}
console.log(bad ? `${bad} eksik anahtar` : `anahtarlar tamam (${fileURLToPath(root)})`);
process.exit(bad ? 1 : 0);
