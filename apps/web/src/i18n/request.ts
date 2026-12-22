import { isLocale } from "@performetre/i18n";
import { getRequestConfig } from "next-intl/server";
import { withOverrides } from "./overrides";
import { routing } from "./routing";

export default getRequestConfig(async ({ requestLocale }) => {
  const requested = await requestLocale;
  const locale = isLocale(requested) ? requested : routing.defaultLocale;
  const messages = await withOverrides((await import(`@performetre/i18n/messages/${locale}.json`)).default, locale);
  return {
    locale,
    messages,
    timeZone: "Europe/Istanbul",
    onError: (e) => {
      if (process.env.NODE_ENV !== "production") console.warn(`[i18n] ${e.message}`);
    },
    getMessageFallback: ({ key, namespace }) => [namespace, key].filter(Boolean).join("."),
  };
});
