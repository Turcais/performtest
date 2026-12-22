"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, ShieldCheck } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { toast } from "sonner";
import type { WorkClub } from "@/components/shell/club-context";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { fullName, WithClub } from "@/components/work/common";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { useApiErrorToast } from "@/lib/use-api-error";

const YEARS = [1, 2, 3, 5, 10, 15, 20];

export function PrivacyScreen() {
  return <WithClub>{(club) => <Screen key={club.id} club={club} />}</WithClub>;
}

function Screen({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const f = useFormatter();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const key = ["club", club.id, "retention"];
  const q = useQuery({ queryKey: key, queryFn: () => api.privacy.retention(club.id), retry: false });
  const save = useMutation({
    mutationFn: (years: number | null) => api.privacy.setRetention(club.id, years),
    onSuccess: (r) => { qc.setQueryData(key, r); toast.success(t("privacy.retentionSaved")); },
    onError: showError,
  });
  const years = q.data?.retention_years ?? null;
  const options = years && !YEARS.includes(years) ? [...YEARS, years].sort((x, y) => x - y) : YEARS;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={club.name} title={t("privacy.pageTitle")} description={t("privacy.subtitle")} />
      {q.isLoading ? <Skeleton className="h-48" /> : q.isError ? (
        <Card><EmptyState title={t(`errors.${errorKey(q.error)}`)} /></Card>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>{t("privacy.retentionTitle")}</CardTitle>
              <CardDescription>{t("privacy.retentionHint")}</CardDescription>
            </CardHeader>
            <CardContent>
              <Select
                className="sm:max-w-xs"
                aria-label={t("privacy.retentionTitle")}
                value={years ?? ""}
                disabled={save.isPending}
                onChange={(e) => save.mutate(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">{t("privacy.retentionNone")}</option>
                {options.map((y) => <option key={y} value={y}>{t("privacy.retentionYears", { years: y })}</option>)}
              </Select>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-4"><CardTitle>{t("privacy.dueTitle")}</CardTitle></CardHeader>
            {q.data?.due.length ? (
              <ul className="divide-y divide-border border-t border-border">
                {q.data.due.map(({ athlete: a, last_activity }) => (
                  <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-3">
                    <div className="min-w-0">
                      <p className="font-medium"><bdi>{fullName(a)}</bdi></p>
                      <p className="text-sm text-muted">
                        {t("privacy.lastActivity", { date: f.dateTime(new Date(`${last_activity}T00:00:00`), { dateStyle: "medium" }) })}
                      </p>
                    </div>
                    <Button variant="secondary" asChild><Link href={`/athletes/${a.id}`}>{t("privacy.review")}</Link></Button>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState icon={years ? <ShieldCheck /> : <CalendarClock />} title={t(years ? "privacy.dueEmpty" : "privacy.dueOff")} />
            )}
          </Card>
        </>
      )}
    </div>
  );
}
