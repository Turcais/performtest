"use client";

import type { Study } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleDashed, PencilLine, Pencil, Play, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/admin/confirm-dialog";
import { useDay } from "@/components/sessions/sessions-screen";
import type { WorkClub } from "@/components/shell/club-context";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";

/** Ölçüm oturumları sayfasında: çalışmalar ve her ölçüm zamanının durumu; ölçüm buradan başlar. */
export function StudiesCard({ club }: { club: WorkClub }) {
  const t = useTranslations("studies");
  const ts = useTranslations("sessions");
  const day = useDay();
  const qc = useQueryClient();
  const router = useRouter();
  const showError = useApiErrorToast();
  const [starting, setStarting] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Study | null>(null);
  const [busy, setBusy] = useState(false);
  const studies = useQuery({ queryKey: ["studies", club.id], queryFn: () => api.studies.list(club.id) });

  async function start(s: Study, time: string) {
    setStarting(`${s.id}${time}`);
    try {
      // Arşivdeki sporcu ölçülmez; sıra sporcu listesinin sırasıdır (sahada değiştirilebilir).
      const roster = await api.athletes.list(club.id, { limit: 500 });
      const catalog = await api.catalog.tests({ limit: 1000 });
      const open = new Set(catalog.map((x) => x.name));
      const d = await api.sessions.createDraft(club.id, {
        study: { id: s.id, time },
        tests: s.tests.filter((x) => open.has(x)),
        athletes: roster.items.filter((a) => s.assignments[a.id]).map((a) => a.id).slice(0, 300),
      }, crypto.randomUUID());
      router.push(`/sessions/draft/${d.id}`);
    } catch (e) {
      showError(e);
      setStarting(null);
    }
  }

  async function remove(s: Study) {
    setBusy(true);
    try {
      await api.studies.remove(s.id);
      toast.success(t("deleted"));
      void qc.invalidateQueries({ queryKey: ["studies", club.id] });
      void qc.invalidateQueries({ queryKey: ["sessions", club.id] });
    } catch (e) {
      showError(e);
    } finally {
      setBusy(false);
      setRemoving(null);
    }
  }

  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <CardTitle>{t("title")}</CardTitle>
          <CardDescription>{t("hint")}</CardDescription>
        </div>
        <Button variant="secondary" asChild><Link href="/sessions/studies/new"><Plus aria-hidden="true" />{t("new")}</Link></Button>
      </CardHeader>
      {studies.isLoading ? <CardContent><Skeleton className="h-16" /></CardContent> : null}
      {studies.data?.length ? (
        <ul className="divide-y divide-border pt-2">
          {studies.data.map((s) => (
            <li key={s.id} className="flex flex-col gap-3 px-5 py-4 sm:px-6">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="font-semibold">{s.name}</h3>
                  <p className="text-sm text-muted">{t("summary", { tests: s.tests.length, groups: s.groups.length, athletes: Object.keys(s.assignments).length })}</p>
                </div>
                <div className="flex shrink-0">
                  <Button variant="ghost" size="icon" asChild><Link href={`/sessions/studies/${s.id}`} aria-label={`${t("edit")}: ${s.name}`}><Pencil aria-hidden="true" /></Link></Button>
                  <Button variant="ghost" size="icon" onClick={() => setRemoving(s)} aria-label={`${t("delete")}: ${s.name}`}><Trash2 aria-hidden="true" /></Button>
                </div>
              </div>
              <ol className="flex flex-col gap-2">
                {s.times.map((z) => {
                  const Icon = z.draft_id ? PencilLine : z.session_id ? CircleCheck : CircleDashed;
                  return (
                    <li key={z.name} className="flex flex-col gap-2 rounded-lg border border-border p-3 sm:flex-row sm:items-center">
                      <Icon className={`hidden size-5 shrink-0 sm:block ${z.draft_id ? "text-warning" : z.session_id ? "text-success" : "text-subtle"}`} aria-hidden="true" />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium">{z.name}</p>
                        <p className="text-sm text-muted">
                          {z.session_id ? t("measured", { date: day(z.held_on), athletes: z.athletes, records: z.records }) : t("notMeasured")}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {z.session_id ? <Button variant="ghost" asChild><Link href={`/sessions/${z.session_id}`}>{t("openSession")}</Link></Button> : null}
                        {z.draft_id ? (
                          <Button asChild><Link href={`/sessions/draft/${z.draft_id}`}><Play className="rtl:rotate-180" aria-hidden="true" />{ts("continue")}</Link></Button>
                        ) : (
                          <Button variant={z.session_id ? "secondary" : "primary"} loading={starting === `${s.id}${z.name}`} disabled={!!starting} onClick={() => void start(s, z.name)}>
                            {z.session_id ? t("measureMore") : t("start")}
                          </Button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </li>
          ))}
        </ul>
      ) : <div className="pb-5" />}
      <ConfirmDialog
        open={!!removing}
        title={t("deleteTitle")}
        body={t("deleteBody")}
        confirmLabel={t("delete")}
        danger
        busy={busy}
        onConfirm={() => removing && void remove(removing)}
        onCancel={() => setRemoving(null)}
      />
    </Card>
  );
}
