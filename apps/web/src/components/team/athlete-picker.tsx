"use client";

import type { LinkedAthlete } from "@performetre/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus, Search, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useDeferredValue, useState } from "react";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { api } from "@/lib/api-browser";

const fullName = (a: LinkedAthlete) => [a.first_name, a.last_name].filter(Boolean).join(" ");

/** Kulüpten sporcu seçimi: seçilenler üstte, altta arama. `single`: yeni seçim öncekinin yerine geçer. */
export function AthletePicker({
  clubId, value, onChange, legend, hint, single, excludeId,
}: {
  clubId: string;
  value: LinkedAthlete[];
  onChange: (v: LinkedAthlete[]) => void;
  legend?: string;
  hint?: string;
  single?: boolean;
  excludeId?: string;
}) {
  const t = useTranslations("team");
  const [q, setQ] = useState("");
  const query = useDeferredValue(q.trim());
  const found = useQuery({
    queryKey: ["club", clubId, "athlete-picker", query],
    queryFn: () => api.athletes.list(clubId, { q: query, limit: 20 }),
    placeholderData: keepPreviousData,
  });
  const chosen = new Set(value.map((a) => a.id));
  const options = (found.data?.items ?? []).filter((a) => !chosen.has(a.id) && a.id !== excludeId);

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="text-sm font-medium">{legend ?? t("athletes")}</legend>
      {legend && !hint ? null : <p className="text-xs text-muted">{hint ?? t("athletesHint")}</p>}
      {value.length ? (
        <ul className="flex flex-wrap gap-2">
          {value.map((a) => (
            <li key={a.id} className="flex items-center gap-1 rounded-lg bg-primary-soft ps-3 text-sm font-medium text-on-primary-soft">
              <bdi>{fullName(a)}</bdi>
              <button
                type="button"
                className="flex size-11 items-center justify-center rounded-lg hover:bg-surface/50"
                aria-label={t("removeAthlete", { name: fullName(a) })}
                onClick={() => onChange(value.filter((x) => x.id !== a.id))}
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="relative">
        <Search className="pointer-events-none absolute start-3 top-1/2 size-[1.125rem] -translate-y-1/2 text-subtle" aria-hidden="true" />
        <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("searchAthlete")} aria-label={t("searchAthlete")} className="ps-10" />
      </div>
      <div className="max-h-52 overflow-y-auto rounded-lg border border-border" aria-busy={found.isFetching || undefined}>
        {found.isLoading ? (
          <div className="p-3"><Skeleton className="h-9" /></div>
        ) : options.length ? (
          <ul className="divide-y divide-border">
            {options.map((a) => (
              <li key={a.id}>
                <button
                  type="button"
                  className="flex min-h-11 w-full items-center gap-2 px-3 text-start text-sm hover:bg-sunken"
                  onClick={() => onChange([...(single ? [] : value), { id: a.id, first_name: a.first_name, last_name: a.last_name }])}
                >
                  <Plus className="size-4 shrink-0 text-primary" aria-hidden="true" />
                  <bdi className="min-w-0 truncate">{fullName(a)}</bdi>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-3 py-3 text-sm text-muted">{t("noAthlete")}</p>
        )}
      </div>
    </fieldset>
  );
}
