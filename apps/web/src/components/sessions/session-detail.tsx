"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ClipboardList } from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { fullName, useMeasureFormat } from "@/components/work/common";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useDay } from "./sessions-screen";

/** Kaydedilmiş ölçüm oturumu: ham değerler (norm kıyası Faz 3'teki Sonuçlar'da). Düzeltme "Kayıt düzelt"te. */
export function SessionDetailScreen({ id }: { id: string }) {
  const c = useCatalogText();
  const t = useTranslations();
  const day = useDay();
  const num = useMeasureFormat();
  const s = useQuery({ queryKey: ["session", id], queryFn: () => api.sessions.get(id), retry: false });
  const athleteIds = useMemo(() => [...new Set((s.data?.results ?? []).map((r) => r.athlete_id))], [s.data]);
  const names = useQuery({
    queryKey: ["session-names", id, athleteIds],
    queryFn: async () => Object.fromEntries(await Promise.all(athleteIds.map(async (a) => [a, fullName(await api.athletes.get(a))] as const))),
    enabled: athleteIds.length > 0 && athleteIds.length <= 300,
    staleTime: 60_000,
  });
  const rows = useMemo(
    () => [...(s.data?.results ?? [])].sort((a, b) =>
      (names.data?.[a.athlete_id] ?? "").localeCompare(names.data?.[b.athlete_id] ?? "") || a.test_name.localeCompare(b.test_name)),
    [names.data, s.data],
  );

  const back = (
    <Button variant="ghost" asChild className="-ms-3 self-start">
      <Link href="/sessions"><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("sessions.backToList")}</Link>
    </Button>
  );
  if (s.isLoading) return <Skeleton className="h-96" />;
  if (!s.data) return <div className="flex flex-col gap-4">{back}<Card><EmptyState title={t("errors.sessions_not_found")} /></Card></div>;
  const d = s.data;
  return (
    <div className="flex flex-col gap-5">
      {back}
      <PageHeader
        title={d.name}
        description={[day(d.held_on), d.location, d.administrator].filter(Boolean).join(" · ")}
        actions={<Button variant="secondary" asChild><Link href={{ pathname: "/corrections", query: { session: d.id } }}>{t("sessions.correctRecords")}</Link></Button>}
      />
      <p className="text-sm text-muted">{t("sessions.detailSummary", { athletes: d.athlete_count, records: d.result_count })}</p>
      <Card>
        {!rows.length ? (
          <EmptyState icon={<ClipboardList />} title={t("sessions.noRecords")} />
        ) : (
          <Table>
            <THead>
              <tr>
                <TH>{t("sessions.athlete")}</TH>
                <TH>{t("athletes.colTest")}</TH>
                <TH>{t("athletes.colValues")}</TH>
                <TH className="hidden md:table-cell">{t("sessions.note")}</TH>
              </tr>
            </THead>
            <TBody>
              {rows.map((r) => (
                <TR key={r.id}>
                  <TD className="font-medium">{names.data?.[r.athlete_id] ?? "…"}</TD>
                  <TD>{c.name(r.test_name)}</TD>
                  <TD>
                    <ul className="flex flex-col gap-0.5 text-sm">
                      {Object.entries(r.measures).map(([k, v]) => <li key={k}><span className="text-muted">{c.name(k)}:</span> <span className="tabular">{num(v)}</span></li>)}
                    </ul>
                  </TD>
                  <TD className="hidden text-muted md:table-cell">{r.notes || "—"}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
