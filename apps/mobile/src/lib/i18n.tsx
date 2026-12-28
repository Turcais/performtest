import { applyOverrides, isLocale, localeInfo, negotiateLocale, type Locale, type MessageTree } from "@performetre/i18n";
import { useQuery } from "@tanstack/react-query";
import { reloadAppAsync } from "expo";
import { getCalendars, getLocales } from "expo-localization";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { I18nManager, Platform } from "react-native";
import { IntlProvider } from "use-intl";
import { api } from "./api";
import { kv } from "./storage";

/** Web ile aynı metin dosyaları. Yalnız seçilen dil belleğe alınır. */
const load: Record<Locale, () => MessageTree> = {
  tr: () => require("@performetre/i18n/messages/tr.json") as MessageTree,
  en: () => require("@performetre/i18n/messages/en.json") as MessageTree,
  de: () => require("@performetre/i18n/messages/de.json") as MessageTree,
  fr: () => require("@performetre/i18n/messages/fr.json") as MessageTree,
  es: () => require("@performetre/i18n/messages/es.json") as MessageTree,
  ru: () => require("@performetre/i18n/messages/ru.json") as MessageTree,
  ar: () => require("@performetre/i18n/messages/ar.json") as MessageTree,
};

const KEY = "pf.locale";
const LangContext = createContext<{ lang: Locale; setLang: (l: Locale) => void } | null>(null);

function initial(): Locale {
  const saved = kv.get(KEY);
  return isLocale(saved) ? saved : negotiateLocale(getLocales().map((l) => l.languageTag).join(","));
}

/** Yazım yönü uygulama açılırken belirlenir; değiştiyse uygulama kendini yeniden başlatır. */
function applyDirection(lang: Locale): boolean {
  const rtl = localeInfo[lang].dir === "rtl";
  if (Platform.OS === "web") {
    document.documentElement.dir = rtl ? "rtl" : "ltr";
    document.documentElement.lang = lang;
    return false;
  }
  if (I18nManager.isRTL === rtl) return false;
  I18nManager.allowRTL(rtl);
  I18nManager.forceRTL(rtl);
  return true;
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, set] = useState<Locale>(() => {
    const l = initial();
    // İlk açılışta telefonun dili Arapçaysa yön burada ayarlanır, bir kez yeniden başlar.
    if (applyDirection(l) && kv.get("pf.rtlApplied") !== l) {
      kv.set("pf.rtlApplied", l);
      void reloadAppAsync();
    }
    return l;
  });
  const setLang = useCallback((l: Locale) => {
    kv.set(KEY, l);
    kv.remove("pf.rtlApplied");
    set(l);
    if (applyDirection(l)) void reloadAppAsync();
  }, []);

  // Yöneticinin düzelttiği metinler: okunamazsa son bilinen (önbellek), o da yoksa yerleşik metin.
  const overrides = useQuery({ queryKey: ["texts", lang], queryFn: () => api.texts.public(lang), staleTime: 60 * 60_000 }).data;
  const messages = useMemo(() => applyOverrides(load[lang](), overrides?.messages ?? {}), [lang, overrides]);
  const ctx = useMemo(() => ({ lang, setLang }), [lang, setLang]);

  return (
    <LangContext.Provider value={ctx}>
      <IntlProvider
        locale={localeInfo[lang].intl}
        messages={messages}
        timeZone={getCalendars()[0]?.timeZone ?? "Europe/Istanbul"}
        onError={(e) => { if (__DEV__) console.warn(`[i18n] ${e.message}`); }}
        getMessageFallback={({ key, namespace }) => [namespace, key].filter(Boolean).join(".")}
      >
        {children}
      </IntlProvider>
    </LangContext.Provider>
  );
}

export function useLang() {
  const c = useContext(LangContext);
  if (!c) throw new Error("LanguageProvider yok");
  return c;
}
