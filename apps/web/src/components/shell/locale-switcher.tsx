"use client";

import { localeInfo, locales, type Locale } from "@performetre/i18n";
import { Languages } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useTransition } from "react";
import { Button } from "@/components/ui/button";
import {
  Dropdown,
  DropdownContent,
  DropdownLabel,
  DropdownRadioGroup,
  DropdownRadioItem,
  DropdownTrigger,
} from "@/components/ui/dropdown";
import { usePathname, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";

export function LocaleSwitcher({ persist = false, showLabel = false }: { persist?: boolean; showLabel?: boolean }) {
  const t = useTranslations("common");
  const locale = useLocale() as Locale;
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();

  function change(next: string) {
    const target = next as Locale;
    if (persist) void api.auth.updateMe({ preferred_locale: target }).catch(() => undefined);
    startTransition(() => router.replace(pathname, { locale: target }));
  }

  return (
    <Dropdown>
      <DropdownTrigger asChild>
        <Button variant="ghost" size={showLabel ? "md" : "icon"} aria-label={showLabel ? `${t("language")}: ${localeInfo[locale].nativeName}` : t("language")} loading={pending}>
          {pending ? null : <Languages aria-hidden="true" />}
          {showLabel ? <span>{localeInfo[locale].nativeName}</span> : null}
        </Button>
      </DropdownTrigger>
      <DropdownContent align="end" className="min-w-48">
        <DropdownLabel>{t("language")}</DropdownLabel>
        <DropdownRadioGroup value={locale} onValueChange={change}>
          {locales.map((l) => (
            <DropdownRadioItem key={l} value={l} lang={l} dir={localeInfo[l].dir}>
              <span className="w-6 text-xs font-semibold uppercase text-subtle" aria-hidden="true">{l}</span>
              {localeInfo[l].nativeName}
            </DropdownRadioItem>
          ))}
        </DropdownRadioGroup>
      </DropdownContent>
    </Dropdown>
  );
}
