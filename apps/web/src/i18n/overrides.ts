import "server-only";

import { createApiClient } from "@performetre/api-client";
import { applyOverrides, type Locale, type MessageTree } from "@performetre/i18n";
import { PHASE_PRODUCTION_BUILD } from "next/constants";
import { cache } from "react";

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

export async function withOverrides<T extends MessageTree>(messages: T, locale: Locale): Promise<T> {
  return applyOverrides(messages, await overridesFor(locale)) as T;
}
