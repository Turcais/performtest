"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { errorKey } from "@/lib/errors";

/** Sorgu yüklenirken iskelet, hata verirse açıklama. */
export function Loaded<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  const t = useTranslations();
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.isError) return <Notice tone="danger">{t(`errors.${errorKey(query.error)}`)}</Notice>;
  return <Card className="flex flex-col gap-3 p-6">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-12" />)}</Card>;
}

export function useSystemFormat() {
  const f = useFormatter();
  return {
    time: (iso: string) => f.dateTime(new Date(iso), { dateStyle: "medium", timeStyle: "short" }),
    bytes: (n: number) => {
      const units = ["byte", "kilobyte", "megabyte", "gigabyte", "terabyte"] as const;
      const i = n > 0 ? Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024))) : 0;
      return f.number(n / 1024 ** i, { style: "unit", unit: units[i], unitDisplay: "short", maximumFractionDigits: i > 1 ? 1 : 0 });
    },
    number: (n: number) => f.number(n),
  };
}
