import type { Athlete, CatalogTest } from "@performetre/api-client";
import { fullName } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { api } from "./api";

const PAGE = 500;

/** Kulübün bütün sporcuları (arşiv dahil). Tek sorgu: liste, saha modu ve raporlar çevrimdışı da bunu kullanır. */
export function useRoster(clubId: string | undefined) {
  const q = useQuery({
    queryKey: ["athletes", clubId, "all"],
    enabled: !!clubId,
    queryFn: async () => {
      const out: Athlete[] = [];
      for (;;) {
        const page = await api.athletes.list(clubId!, { include_archived: true, limit: PAGE, offset: out.length });
        out.push(...page.items);
        if (!page.items.length || out.length >= page.total) return out;
      }
    },
  });
  const list = useMemo(() => [...(q.data ?? [])].sort((a, b) => fullName(a).localeCompare(fullName(b), "tr")), [q.data]);
  const byId = useMemo<Record<string, Athlete>>(() => Object.fromEntries(list.map((a) => [a.id, a])), [list]);
  return { ...q, list, byId };
}

export function useCatalogTests() {
  const q = useQuery({ queryKey: ["catalog", "tests"], queryFn: () => api.catalog.tests({ limit: 1000, include_closed: true }), staleTime: 60 * 60_000 });
  const byName = useMemo<Record<string, CatalogTest>>(() => Object.fromEntries((q.data ?? []).map((x) => [x.name, x])), [q.data]);
  return { ...q, list: q.data ?? [], byName };
}
