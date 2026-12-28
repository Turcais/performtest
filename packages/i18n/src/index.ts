/**
 * Performetre çok dillilik — dil meta verisi.
 * Mesajlar `messages/<dil>.json` (ICU MessageFormat); web'de next-intl,
 * React Native'de use-intl aynı dosyaları okur.
 */

export const locales = ["tr", "en", "de", "fr", "es", "ru", "ar"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "tr";

export type LocaleInfo = {
  code: Locale;
  /** Dilin kendi adıyla gösterimi (dil seçicide her zaman bu). */
  nativeName: string;
  /** İngilizce ad (yönetim ekranları, günlükler). */
  englishName: string;
  dir: "ltr" | "rtl";
  /** Intl biçimlendirmesi için BCP 47 etiketi. */
  intl: string;
};

export const localeInfo: Record<Locale, LocaleInfo> = {
  tr: { code: "tr", nativeName: "Türkçe", englishName: "Turkish", dir: "ltr", intl: "tr-TR" },
  en: { code: "en", nativeName: "English", englishName: "English", dir: "ltr", intl: "en-GB" },
  de: { code: "de", nativeName: "Deutsch", englishName: "German", dir: "ltr", intl: "de-DE" },
  fr: { code: "fr", nativeName: "Français", englishName: "French", dir: "ltr", intl: "fr-FR" },
  es: { code: "es", nativeName: "Español", englishName: "Spanish", dir: "ltr", intl: "es-ES" },
  ru: { code: "ru", nativeName: "Русский", englishName: "Russian", dir: "ltr", intl: "ru-RU" },
  // Arapçada sayılar Latin rakamla (ölçüm verisi için okunurluk; admin ayarıyla değişecek — Faz 4).
  ar: { code: "ar", nativeName: "العربية", englishName: "Arabic", dir: "rtl", intl: "ar-u-nu-latn" },
};

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (locales as readonly string[]).includes(value);
}

/** Accept-Language başlığından en uygun dili seçer. */
export function negotiateLocale(acceptLanguage: string | null | undefined): Locale {
  if (!acceptLanguage) return defaultLocale;
  const ranked = acceptLanguage
    .split(",")
    .map((part) => {
      const [tag = "", ...params] = part.trim().split(";");
      const q = params.find((p) => p.trim().startsWith("q="));
      return { tag: tag.toLowerCase(), q: q ? Number(q.split("=")[1]) || 0 : 1 };
    })
    .sort((a, b) => b.q - a.q);
  for (const { tag } of ranked) {
    const base = tag.split("-")[0];
    if (isLocale(base)) return base;
  }
  return defaultLocale;
}

export type MessageTree = { [key: string]: string | MessageTree };

/** Yerleşik ağacı değiştirmeden düzeltmeleri uygular; ağaçta olmayan anahtar yok sayılır. */
export function applyOverrides(tree: MessageTree, overrides: Record<string, string>): MessageTree {
  const out: MessageTree = { ...tree };
  for (const [key, value] of Object.entries(overrides)) {
    const path = key.split(".");
    const last = path.pop()!;
    let node: MessageTree | undefined = out;
    for (const part of path) {
      const child: string | MessageTree | undefined = Object.hasOwn(node, part) ? node[part] : undefined;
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
