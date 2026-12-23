"use client";

import type { Athlete, InterestSurvey } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/admin/confirm-dialog";
import { useDay } from "@/components/sessions/sessions-screen";
import { useSessionUser } from "@/components/shell/session-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";

/** Sporcu profilinde: ilgi anketleri (en yeni önce) ve yeni anket. Veli görmez (sunucu da reddeder). */
export function InterestCard({ athlete: a }: { athlete: Athlete }) {
  const t = useTranslations();
  const f = useFormatter();
  const day = useDay();
  const user = useSessionUser();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [removing, setRemoving] = useState<InterestSurvey | null>(null);
  const [busy, setBusy] = useState(false);
  const staff = user.is_superadmin || user.memberships.some((m) => m.club.id === a.club_id && m.role !== "parent");
  const surveys = useQuery({ queryKey: ["interest", a.id], queryFn: () => api.interest.list(a.id), enabled: staff });
  if (!staff) return null;

  async function remove(s: InterestSurvey) {
    setBusy(true);
    try {
      await api.interest.remove(s.id);
      toast.success(t("interest.deleted"));
      void qc.invalidateQueries({ queryKey: ["interest", a.id] });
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
          <CardTitle>{t("interest.title")}</CardTitle>
          <CardDescription>{t("interest.cardHint")}</CardDescription>
        </div>
        {a.anonymized_at ? null : (
          <Button variant="secondary" asChild><Link href={`/athletes/${a.id}/interest`}><Plus aria-hidden="true" />{t("interest.new")}</Link></Button>
        )}
      </CardHeader>
      <CardContent>
        {surveys.isLoading ? <Skeleton className="h-16" /> : !surveys.data?.length ? <p className="text-sm text-muted">{t("interest.empty")}</p> : (
          <ul className="divide-y divide-border">
            {surveys.data.map((s, i) => (
              <li key={s.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="flex flex-wrap items-center gap-2 font-medium tabular">{day(s.surveyed_on)}{i === 0 ? <Badge>{t("interest.latest")}</Badge> : null}</p>
                    <p className="text-sm text-muted">{s.current ? t("interest.answered", { answered: s.answered, unknown: s.unknown }) : t("interest.old")}</p>
                  </div>
                  <Button variant="ghost" size="icon" onClick={() => setRemoving(s)} aria-label={`${t("interest.delete")}: ${day(s.surveyed_on)}`}><Trash2 aria-hidden="true" /></Button>
                </div>
                {i === 0 && s.current ? (
                  <>
                    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                      {Object.entries(s.scores).map(([g, v]) => (
                        <div key={g} className="rounded-lg bg-sunken px-3 py-2">
                          <dt className="text-xs text-muted">{t(`results.sportGroup.${g as "ball"}`)}</dt>
                          <dd className="text-lg font-semibold tabular">{v == null ? "—" : f.number(v, { minimumFractionDigits: 1 })}</dd>
                        </div>
                      ))}
                    </dl>
                    <p className="text-xs text-muted">{t("interest.scoreNote")}</p>
                  </>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
      <ConfirmDialog
        open={!!removing}
        title={t("interest.deleteTitle")}
        body={t("interest.deleteBody", { date: day(removing?.surveyed_on) })}
        confirmLabel={t("interest.delete")}
        danger
        busy={busy}
        onConfirm={() => removing && void remove(removing)}
        onCancel={() => setRemoving(null)}
      />
    </Card>
  );
}
