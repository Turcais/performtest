"use client";

import type { Locale } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { useLocale } from "next-intl";
import { useMemo } from "react";
import { api } from "@/lib/api-browser";

/**
 * Katalog adlarının kullanıcının dilindeki karşılığı. Test, değişken ve raf adları Türkçe KİMLİKTİR: isteklerde,
 * anahtarlarda ve seçici değerlerinde (`value`) hep Türkçe ad kalır; yalnız ekrana yazarken `name()` kullanılır.
 * Çevirisi olmayan ad (ör. yeni eklenen test) Türkçe gösterilir.
 */
export function useCatalogText() {
  const locale = useLocale() as Locale;
  const { data } = useQuery({
    queryKey: ["catalog", "labels", locale],
    queryFn: () => api.catalog.labels(locale),
    enabled: locale !== "tr",
    staleTime: 5 * 60_000,
  });
  return useMemo(() => {
    const name = (s: string | null | undefined) => (s == null ? "" : (data?.labels[s] ?? s));
    const unit = (s: string) => data?.units[s] ?? s;
    return {
      locale,
      name,
      unit,
      /** " s" — değerin ardına; birim yoksa boş. */
      suffix: (s: string | null | undefined) => (s ? ` ${unit(s)}` : ""),
      /** "Deneme 1 (cm)" zaten birimi taşıyorsa birim yeniden eklenmez. */
      withUnit: (variable: string, u: string) => (u && !variable.includes(`(${u})`) ? `${name(variable)} (${unit(u)})` : name(variable)),
      /** Seçenekli değişken ("Test Ekstremitesi (Sağ/Sol)"): seçeneğin adı, çevrilmiş parantezden aynı sırayla. */
      option: (variable: string, options: string[], option: string) => {
        const shown = /\(([^()]*\/[^()]*)\)/.exec(name(variable))?.[1]?.split("/");
        return shown?.length === options.length ? (shown[options.indexOf(option)] ?? option) : option;
      },
    };
  }, [data, locale]);
}

export type CatalogText = ReturnType<typeof useCatalogText>;
