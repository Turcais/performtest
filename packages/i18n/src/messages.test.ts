/**
 * Bütün dillerde anahtar kümesi ve ICU yer tutucuları Türkçe kaynakla aynı olmalı.
 * Eksik/fazla anahtar ya da `{name}` gibi bir yer tutucunun düşmesi testi kırar.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { defaultLocale, locales, negotiateLocale } from "./index.ts";

type Tree = { [k: string]: string | Tree };

/** messages/: web arayüzü; reports/: sunucuda üretilen raporlar (API okur, web paketine girmez). */
const TREES = ["messages", "reports"] as const;

/** catalog/: test adları ve protokoller (düz metin, ICU değil; anahtar Türkçe metnin özeti). */
test("katalog çevirisi her dilde eksiksiz ve kalın işaretleri aynı", () => {
  const read = (l: string) => flatten(JSON.parse(readFileSync(new URL(`../catalog/${l}.json`, import.meta.url), "utf8")));
  const source = read(defaultLocale);
  for (const l of locales) {
    const got = read(l);
    assert.deepEqual([...got.keys()].sort(), [...source.keys()].sort(), l);
    for (const [k, v] of got) {
      assert.ok(v.trim(), `${l} ${k}`);
      assert.equal(v.split("**").length, source.get(k)!.split("**").length, `${l} ${k}`);
    }
  }
});

function load(locale: string, tree: (typeof TREES)[number] = "messages"): Tree {
  return JSON.parse(readFileSync(new URL(`../${tree}/${locale}.json`, import.meta.url), "utf8"));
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

/** Her `{arg, plural, ...}` bloğunun seçicileri (=0, one, few, other …). */
function pluralSelectors(msg: string): string[][] {
  const out: string[][] = [];
  const re = /\{\s*[A-Za-z_]\w*\s*,\s*plural\s*,/g;
  for (let m = re.exec(msg); m; m = re.exec(msg)) {
    const selectors: string[] = [];
    let i = m.index + m[0].length;
    let depth = 1;
    let token = "";
    for (; i < msg.length && depth > 0; i++) {
      const ch = msg[i]!;
      if (ch === "{") {
        if (depth === 1 && token.trim()) selectors.push(token.trim());
        token = "";
        depth++;
      } else if (ch === "}") depth--;
      else if (depth === 1) token += ch;
    }
    out.push(selectors);
  }
  return out;
}

/** Dilbilgisi sayıya göre değişen dillerde bütün CLDR kategorileri yazılmalı; `other` her dilde zorunlu. */
const STRICT_PLURAL_LOCALES = new Set(["ru", "ar"]);

for (const tree of TREES) {
  const source = flatten(load(defaultLocale, tree));
  for (const locale of locales) {
    test(`${tree}/${locale}: anahtarlar ve yer tutucular kaynakla aynı`, () => {
      const target = flatten(load(locale, tree));
      const missing = [...source.keys()].filter((k) => !target.has(k));
      const extra = [...target.keys()].filter((k) => !source.has(k));
      assert.deepEqual(missing, [], `eksik anahtar: ${missing.join(", ")}`);
      assert.deepEqual(extra, [], `fazla anahtar: ${extra.join(", ")}`);
      for (const [k, v] of source) {
        const t = target.get(k)!;
        assert.ok(t.trim().length > 0, `${k} boş`);
        assert.deepEqual(placeholders(t), placeholders(v), `${k} yer tutucuları farklı`);
        const required = STRICT_PLURAL_LOCALES.has(locale)
          ? new Intl.PluralRules(locale).resolvedOptions().pluralCategories
          : ["other"];
        for (const selectors of pluralSelectors(t)) {
          const missingCats = required.filter((c) => !selectors.includes(c));
          assert.deepEqual(missingCats, [], `${k}: eksik çoğul kategorisi ${missingCats.join(", ")}`);
        }
      }
    });
  }
}

test("Accept-Language eşleştirme", () => {
  assert.equal(negotiateLocale("ar-SA,ar;q=0.9,en;q=0.8"), "ar");
  assert.equal(negotiateLocale("de-CH;q=0.7, ja;q=0.9"), "de");
  assert.equal(negotiateLocale("ja"), "tr");
  assert.equal(negotiateLocale(null), "tr");
});
