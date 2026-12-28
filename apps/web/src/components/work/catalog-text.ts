"use client";

import type { Locale } from "@performetre/api-client";
import { catalogText } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useLocale } from "next-intl";
import { useMemo } from "react";
import { api } from "@/lib/api-browser";

/** Katalog adları ekranda çevrilir, kayıtta Türkçe kalır: kurallar `@performetre/field` `catalogText`te (mobil ile ortak). */
export function useCatalogText() {
  const locale = useLocale() as Locale;
  const { data } = useQuery({
    queryKey: ["catalog", "labels", locale],
    queryFn: () => api.catalog.labels(locale),
    enabled: locale !== "tr",
    staleTime: 5 * 60_000,
  });
  return useMemo(() => catalogText(data, locale), [data, locale]);
}

export type CatalogText = ReturnType<typeof useCatalogText>;
