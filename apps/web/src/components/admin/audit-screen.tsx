"use client";

import type { AuditEvent } from "@performetre/api-client";
import { useInfiniteQuery } from "@tanstack/react-query";
import { Ban, CircleCheck, CircleX, Download, Eye, ScrollText } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api-browser";
import { saveFile } from "@/lib/save-file";
import { useApiErrorToast } from "@/lib/use-api-error";

function Outcome({ value }: { value: string }) {
  const t = useTranslations("activity");
  if (value === "success") return <Badge tone="success"><CircleCheck aria-hidden="true" />{t("outcome_success")}</Badge>;
  if (value === "denied") return <Badge tone="danger"><Ban aria-hidden="true" />{t("outcome_denied")}</Badge>;
  return <Badge tone="warning"><CircleX aria-hidden="true" />{t("outcome_failure")}</Badge>;
}

export function AuditScreen() {
  const t = useTranslations();
  const format = useFormatter();
  const [outcome, setOutcome] = useState("");
  const [action, setAction] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [exporting, setExporting] = useState(false);
  const showError = useApiErrorToast();
  const filter = { outcome, action, date_from: from || undefined, date_to: to || undefined };

  async function exportCsv() {
    setExporting(true);
    try {
      saveFile(await api.admin.auditExport(filter));
    } catch (e) {
      showError(e);
    } finally {
      setExporting(false);
    }
  }

  const q = useInfiniteQuery({
    queryKey: ["admin", "audit", outcome, action, from, to],
    queryFn: ({ pageParam }) => api.admin.audit({ ...filter, before_id: pageParam, limit: 50 }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (last) => last.next_before_id ?? undefined,
  });
  const items: AuditEvent[] = q.data?.pages.flatMap((p) => p.items) ?? [];

  const label = (a: string, outcome: string) => {
    const k = `activity.${a.replaceAll(".", "_")}`;
    if (outcome !== "success" && t.has(`${k}_${outcome}`)) return t(`${k}_${outcome}`);
    return t.has(k) ? t(k) : a;
  };

  return (
    <>
      <PageHeader
        title={t("audit.pageTitle")}
        description={t("audit.subtitle")}
        actions={<Button variant="secondary" loading={exporting} onClick={exportCsv}>{exporting ? null : <Download aria-hidden="true" />}{t("audit.export")}</Button>}
      />
      <Card>
        <div className="grid gap-3 border-b border-border p-4 sm:grid-cols-2 sm:px-6 xl:grid-cols-4">
          <Select value={action} onChange={(e) => setAction(e.target.value)} aria-label={t("audit.filterAction")}>
            <option value="">{t("audit.allActions")}</option>
            <option value="auth.">{t("audit.actionAuth")}</option>
            <option value="admin.">{t("audit.actionAdmin")}</option>
            <option value="club.">{t("audit.actionClub")}</option>
            <option value="athletes.">{t("audit.actionAthletes")}</option>
            <option value="catalog.">{t("audit.actionCatalog")}</option>
            <option value="texts.">{t("nav.textsAdmin")}</option>
            <option value="system.">{t("nav.system")}</option>
            <option value="report.">{t("audit.actionReport")}</option>
            <option value="studies.">{t("studies.title")}</option>
            <option value="interest.">{t("interest.title")}</option>
          </Select>
          <Select value={outcome} onChange={(e) => setOutcome(e.target.value)} aria-label={t("audit.filterOutcome")}>
            <option value="">{t("common.all")}</option>
            <option value="success">{t("activity.outcome_success")}</option>
            <option value="failure">{t("activity.outcome_failure")}</option>
            <option value="denied">{t("activity.outcome_denied")}</option>
          </Select>
          <label className="flex items-center gap-3 text-sm">
            <span className="shrink-0 text-muted">{t("audit.dateFrom")}</span>
            <Input type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} />
          </label>
          <label className="flex items-center gap-3 text-sm">
            <span className="shrink-0 text-muted">{t("audit.dateTo")}</span>
            <Input type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} />
          </label>
        </div>
        {q.isLoading ? (
          <div className="flex flex-col gap-3 p-6">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : !items.length ? (
          <EmptyState icon={<ScrollText />} title={t("audit.empty")} />
        ) : (
          <Table>
            <THead>
              <tr>
                <TH>{t("audit.colTime")}</TH>
                <TH>{t("audit.colActor")}</TH>
                <TH>{t("audit.colAction")}</TH>
                <TH>{t("audit.colOutcome")}</TH>
                <TH className="hidden lg:table-cell">{t("audit.colSource")}</TH>
              </tr>
            </THead>
            <TBody>
              {items.map((e) => (
                <TR key={e.id}>
                  <TD className="whitespace-nowrap tabular text-muted">
                    <time dateTime={e.occurred_at}>
                      {format.dateTime(new Date(e.occurred_at), { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                    </time>
                  </TD>
                  <TD className="max-w-56 truncate" dir="ltr">{e.actor_email || t("activity.system")}</TD>
                  <TD>
                    <p className="font-medium">{label(e.action, e.outcome)}</p>
                    <p className="font-mono text-xs text-subtle" dir="ltr">{e.action}</p>
                    {e.details.impersonating && !e.action.startsWith("admin.impersonate_") ? <p className="flex items-center gap-1 text-xs text-warning"><Eye className="size-3.5" aria-hidden="true" />{t("impersonation.audited")}</p> : null}
                  </TD>
                  <TD><Outcome value={e.outcome} /></TD>
                  <TD className="hidden font-mono text-xs text-muted lg:table-cell" dir="ltr">
                    {e.ip ?? "—"}
                    {e.request_id ? <span className="block text-subtle">{e.request_id}</span> : null}
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
        {q.hasNextPage ? (
          <div className="flex justify-center border-t border-border p-4">
            <Button variant="secondary" loading={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>{t("common.loadMore")}</Button>
          </div>
        ) : null}
      </Card>
    </>
  );
}
