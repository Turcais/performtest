import { defaultLocale, locales } from "@performetre/i18n";
import { defineRouting } from "next-intl/routing";

export const routing = defineRouting({
  locales,
  defaultLocale,
  localePrefix: "always",
  localeCookie: { name: "pf_locale", maxAge: 60 * 60 * 24 * 365, sameSite: "lax" },
});
