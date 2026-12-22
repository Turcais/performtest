import "server-only";

import { createApiClient } from "@performetre/api-client";
import type { Locale } from "@performetre/i18n";
import { PHASE_PRODUCTION_BUILD } from "next/constants";
import { cache } from "react";

type Tree = { [key: string]: string | Tree };

const api = createApiClient({
  baseUrl: process.env.PERFORMETRE_API_INTERNAL_URL ?? "http://127.0.0.1:8000",
  auth: { kind: "cookie", getCsrfToken: () => null },
});
const lastKnown = new Map<Locale, Record<string, string>>();
const TIMEOUT_MS = 1_500;

/**
 * Yöneticinin düzelttiği arayüz metinleri (Faz 4d). İstek başına bir kez okunur; API yanıt vermezse son bilinen
 * düzeltmeler, o da yoksa yerleşik metin kullanılır — metin yüzünden sayfa açılmaz olmaz.
 */
const overridesFor = cache(async (locale: Locale): Promise<Record<string, string>> => {
  if (process.env.NEXT_PHASE === PHASE_PRODUCTION_BUILD) return {};
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    const late = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error("timeout")), TIMEOUT_MS);
    });
    const { messages } = await Promise.race([api.texts.public(locale), late]);
    lastKnown.set(locale, messages);
    return messages;
  } catch {
    return lastKnown.get(locale) ?? {};
  } finally {
    clearTimeout(timer);
  }
});

/** Yerleşik ağacı değiştirmeden düzeltmeleri uygular; ağaçta olmayan anahtar yok sayılır. */
export function applyOverrides(tree: Tree, overrides: Record<string, string>): Tree {
  const out: Tree = { ...tree };
  for (const [key, value] of Object.entries(overrides)) {
    const path = key.split(".");
    const last = path.pop()!;
    let node: Tree | undefined = out;
    for (const part of path) {
      const child: string | Tree | undefined = Object.hasOwn(node, part) ? node[part] : undefined;
      if (typeof child !== "object") {
        node = undefined;
        break;
      }
      node = node[part] = { ...child };
    }
    if (node && Object.hasOwn(node, last) && typeof node[last] === "string") node[last] = value;
  }
  return out;
}

export async function withOverrides<T extends Tree>(messages: T, locale: Locale): Promise<T> {
  return applyOverrides(messages, await overridesFor(locale)) as T;
}
