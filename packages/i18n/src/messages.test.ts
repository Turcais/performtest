/**
 * Bütün dillerde anahtar kümesi ve ICU yer tutucuları Türkçe kaynakla aynı olmalı.
 * Eksik/fazla anahtar ya da `{name}` gibi bir yer tutucunun düşmesi testi kırar.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { defaultLocale, locales, negotiateLocale } from "./index.ts";

type Tree = { [k: string]: string | Tree };

function load(locale: string): Tree {
  return JSON.parse(readFileSync(new URL(`../messages/${locale}.json`, import.meta.url), "utf8"));
}

function flatten(tree: Tree, prefix = ""): Map<string, string> {
  const out = new Map<string, string>();
  for (const [k, v] of Object.entries(tree)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "string") out.set(key, v);
    else for (const [kk, vv] of flatten(v, key)) out.set(kk, vv);
  }
  return out;
}

/** Üst düzey ICU argüman adları: {name}, {count, plural, ...} → name, count */
function placeholders(msg: string): string[] {
  const names = new Set<string>();
  let depth = 0;
  for (let i = 0; i < msg.length; i++) {
    const ch = msg[i];
    if (ch === "{") {
      if (depth === 0) {
        const m = /^\{\s*([A-Za-z_][\w]*)/.exec(msg.slice(i));
        if (m?.[1]) names.add(m[1]);
      }
      depth++;
    } else if (ch === "}") depth--;
  }
  return [...names].sort();
}

const source = flatten(load(defaultLocale));

for (const locale of locales) {
  test(`${locale}: anahtarlar ve yer tutucular kaynakla aynı`, () => {
    const target = flatten(load(locale));
    const missing = [...source.keys()].filter((k) => !target.has(k));
    const extra = [...target.keys()].filter((k) => !source.has(k));
    assert.deepEqual(missing, [], `eksik anahtar: ${missing.join(", ")}`);
    assert.deepEqual(extra, [], `fazla anahtar: ${extra.join(", ")}`);
    for (const [k, v] of source) {
      const t = target.get(k)!;
      assert.ok(t.trim().length > 0, `${k} boş`);
      assert.deepEqual(placeholders(t), placeholders(v), `${k} yer tutucuları farklı`);
    }
  });
}

test("Accept-Language eşleştirme", () => {
  assert.equal(negotiateLocale("ar-SA,ar;q=0.9,en;q=0.8"), "ar");
  assert.equal(negotiateLocale("de-CH;q=0.7, ja;q=0.9"), "de");
  assert.equal(negotiateLocale("ja"), "tr");
  assert.equal(negotiateLocale(null), "tr");
});
