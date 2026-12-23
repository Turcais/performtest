"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ClipboardList, PencilLine, Play, Plus, Timer, Trash2 } from "lucide-react";
import { useFormatter, useNow, useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/admin/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { WithClub } from "@/components/work/common";
import type { WorkClub } from "@/components/shell/club-context";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";
import { StudiesCard } from "@/components/studies/studies-card";
import { clearBackup } from "./draft-sync";

export function SessionsScreen() {
  return <WithClub>{(club) => <Sessions key={club.id} club={club} />}</WithClub>;
}

export function useDay() {
  const f = useFormatter();
  return (iso?: string | null) => (iso ? f.dateTime(new Date(`${iso.slice(0, 10)}T00:00:00`), { dateStyle: "medium" }) : "—");
}

function Sessions({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const f = useFormatter();
  const day = useDay();
  const now = useNow({ updateInterval: 60_000 });
  const qc = useQueryClient();
  const router = useRouter();
  const showError = useApiErrorToast();
  const [creating, setCreating] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const drafts = useQuery({ queryKey: ["drafts", club.id], queryFn: () => api.sessions.drafts(club.id) });
  const sessions = useQuery({ queryKey: ["sessions", club.id], queryFn: () => api.sessions.list(club.id) });

  async function start() {
    setCreating(true);
    try {
      const d = await api.sessions.createDraft(club.id, { tests: [], athletes: [], info: { name: "", location: "", administrator: "" } }, crypto.randomUUID());
      router.push(`/sessions/draft/${d.id}`);
    } catch (e) {
      showError(e);
      setCreating(false);
    }
  }

  async function remove(id: string) {
    try {
      await api.sessions.deleteDraft(id);
      clearBackup(id);
      toast.success(t("sessions.draftDeleted"));
      void qc.invalidateQueries({ queryKey: ["drafts", club.id] });
      void qc.invalidateQueries({ queryKey: ["studies", club.id] });
    } catch (e) {
      showError(e);
    } finally {
      setRemoving(null);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow={club.name}
        title={t("sessions.pageTitle")}
        description={t("sessions.subtitle")}
        actions={<Button onClick={start} loading={creating}>{creating ? null : <Plus aria-hidden="true" />}{t("sessions.new")}</Button>}
      />
      <div className="flex flex-col gap-6">
        {drafts.data?.length ? (
          <Card>
            <CardHeader><CardTitle>{t("sessions.openDrafts")}</CardTitle></CardHeader>
            <ul className="divide-y divide-border pt-3">
              {drafts.data.map((d) => (
                <li key={d.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 font-medium">
                      <PencilLine className="size-4 text-warning" aria-hidden="true" />
                      {d.name || t("sessions.untitled")}
                    </p>
                    <p className="text-sm text-muted">
                      {t("sessions.draftSummary", { tests: d.tests, athletes: d.athletes, values: d.values })}
                      {" · "}
                      {t("sessions.lastSaved", { when: f.relativeTime(new Date(d.updated_at), now) })}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="ghost" size="icon" aria-label={`${t("sessions.deleteDraft")}: ${d.name || t("sessions.untitled")}`} onClick={() => setRemoving(d.id)}>
                      <Trash2 aria-hidden="true" />
                    </Button>
                    <Button asChild><Link href={`/sessions/draft/${d.id}`}><Play className="rtl:rotate-180" aria-hidden="true" />{t("sessions.continue")}</Link></Button>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        ) : null}

        <StudiesCard club={club} />

        <Card>
          <CardHeader><CardTitle>{t("sessions.saved")}</CardTitle></CardHeader>
          {sessions.isLoading || drafts.isLoading ? (
            <div className="flex flex-col gap-3 p-6">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>
          ) : !sessions.data?.length ? (
            <EmptyState
              icon={<Timer />}
              title={t("sessions.empty")}
              description={t("sessions.emptyHint")}
              action={<Button onClick={start} loading={creating}>{creating ? null : <Plus aria-hidden="true" />}{t("sessions.new")}</Button>}
            />
          ) : (
            <Table className="mt-3">
              <THead>
                <tr>
                  <TH>{t("sessions.colName")}</TH>
                  <TH>{t("sessions.colDate")}</TH>
                  <TH className="text-end">{t("sessions.colAthletes")}</TH>
                  <TH className="hidden text-end sm:table-cell">{t("sessions.colRecords")}</TH>
                  <TH className="hidden md:table-cell">{t("sessions.colLocation")}</TH>
                </tr>
              </THead>
              <TBody>
                {sessions.data.map((s) => (
                  <TR key={s.id}>
                    <TD>
                      <Link href={`/sessions/${s.id}`} className="flex min-h-11 items-center gap-2 font-medium hover:text-primary">
                        <ClipboardList className="size-4 shrink-0 text-subtle" aria-hidden="true" />{s.name}
                      </Link>
                    </TD>
                    <TD className="whitespace-nowrap tabular">{day(s.held_on)}</TD>
                    <TD className="text-end tabular">{s.athlete_count}</TD>
                    <TD className="hidden text-end tabular sm:table-cell">{s.result_count}</TD>
                    <TD className="hidden text-muted md:table-cell">{s.location || "—"}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </Card>
      </div>
      <ConfirmDialog
        open={!!removing}
        title={t("sessions.deleteDraftTitle")}
        body={t("sessions.deleteDraftBody")}
        confirmLabel={t("sessions.deleteDraft")}
        danger
        onConfirm={() => removing && remove(removing)}
        onCancel={() => setRemoving(null)}
      />
    </>
  );
}
