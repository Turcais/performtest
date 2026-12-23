"use client";

import type { Athlete, AthleteResult } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, ArrowLeft, BarChart3, ClipboardList, Pencil } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Avatar, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { ageOf, fullName, useMeasureFormat } from "@/components/work/common";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";
import { AthletePrivacyCard } from "@/components/privacy/athlete-privacy";
import { InterestCard } from "@/components/interest/interest-card";
import { AthleteFormDialog, useOptionLabel } from "./athlete-form";

export function AthleteDetailScreen({ id }: { id: string }) {
  const t = useTranslations();
  const athlete = useQuery({ queryKey: ["athlete", id], queryFn: () => api.athletes.get(id) });
  if (athlete.isLoading) return <Skeleton className="h-64" />;
  if (!athlete.data)
    return (
      <Card>
        <EmptyState title={t("errors.common_not_found")} action={<BackLink />} />
      </Card>
    );
  return <Detail athlete={athlete.data} />;
}

function BackLink() {
  const t = useTranslations("athletes");
  return (
    <Button variant="ghost" asChild className="-ms-3 self-start">
      <Link href="/athletes"><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("backToList")}</Link>
    </Button>
  );
}

function Detail({ athlete: a }: { athlete: Athlete }) {
  const t = useTranslations();
  const f = useFormatter();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const { label } = useOptionLabel();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const age = ageOf(a);

  async function toggleArchive() {
    setBusy(true);
    try {
      const next = a.archived_at ? await api.athletes.unarchive(a.id) : await api.athletes.archive(a.id);
      qc.setQueryData(["athlete", a.id], next);
      void qc.invalidateQueries({ queryKey: ["athletes", a.club_id] });
      toast.success(next.archived_at ? t("athletes.archivedToast") : t("athletes.unarchivedToast"));
    } catch (e) {
      showError(e);
    } finally {
      setBusy(false);
    }
  }

  const facts: [string, string][] = [
    [t("athletes.age"), age != null ? String(age) : "—"],
    [t("athletes.sex"), t(`athletes.sexValue.${a.sex as "female" | "male"}`)],
    [t("athletes.birthDate"), a.birth_date ? f.dateTime(new Date(`${a.birth_date}T00:00:00`), { dateStyle: "medium" }) : "—"],
    [t("athletes.height"), a.height_cm != null ? f.number(a.height_cm) : "—"],
    [t("athletes.weight"), a.weight_kg != null ? f.number(a.weight_kg) : "—"],
    [t("athletes.sport"), a.sport ? label("sports", a.sport) : "—"],
    [t("athletes.level"), a.level ? label("levels", a.level) : "—"],
    [t("athletes.group"), a.group_name || "—"],
    [t("athletes.training"), label("training", a.weekly_training)],
  ];

  return (
    <div className="flex flex-col gap-6">
      <BackLink />
      <PageHeader
        title={
          <span className="flex items-center gap-3">
            <Avatar name={fullName(a)} className="size-11 text-sm" />
            {fullName(a)}
            {a.archived_at ? <Badge><Archive aria-hidden="true" />{t("common.archived")}</Badge> : null}
          </span>
        }
        actions={
          <>
            {a.anonymized_at ? null : <Button variant="secondary" onClick={toggleArchive} loading={busy}>
              {busy ? null : a.archived_at ? <ArchiveRestore aria-hidden="true" /> : <Archive aria-hidden="true" />}
              {a.archived_at ? t("athletes.unarchive") : t("athletes.archive")}
            </Button>}
            <Button variant="secondary" asChild>
              <Link href={`/results?athlete=${a.id}`}><BarChart3 aria-hidden="true" />{t("nav.results")}</Link>
            </Button>
            {a.anonymized_at ? null : <Button onClick={() => setEditing(true)}><Pencil aria-hidden="true" />{t("common.edit")}</Button>}
          </>
        }
      />
      <Card>
        <CardHeader><CardTitle>{t("athletes.profile")}</CardTitle></CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:grid-cols-5">
            {facts.map(([k, v]) => (
              <div key={k} className="flex flex-col gap-0.5">
                <dt className="text-xs text-muted">{k}</dt>
                <dd className="text-sm font-medium tabular">{v}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
      <MeasurementsCard athleteId={a.id} />
      <InterestCard athlete={a} />
      <AthletePrivacyCard athlete={a} />
      <AthleteFormDialog
        clubId={a.club_id}
        athlete={a}
        open={editing}
        onClose={() => setEditing(false)}
        onSaved={(saved) => {
          setEditing(false);
          qc.setQueryData(["athlete", a.id], saved);
          void qc.invalidateQueries({ queryKey: ["athletes", a.club_id] });
          toast.success(t("athletes.updated"));
        }}
      />
    </div>
  );
}

/** Kayıtlı ölçümler (ham değerler). Norm kıyası ve gelişim grafiği Sonuçlar ekranında. */
export function MeasurementsCard({ athleteId }: { athleteId: string }) {
  const t = useTranslations("athletes");
  const f = useFormatter();
  const num = useMeasureFormat();
  const c = useCatalogText();
  const results = useQuery({ queryKey: ["athlete-results", athleteId], queryFn: () => api.athletes.results(athleteId) });
  const rows = useMemo(
    () => [...(results.data ?? [])].sort((x, y) => y.measured_on.localeCompare(x.measured_on) || x.test_name.localeCompare(y.test_name)),
    [results.data],
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("measurements")}</CardTitle>
      </CardHeader>
      {results.isLoading ? (
        <div className="p-6"><Skeleton className="h-24" /></div>
      ) : !rows.length ? (
        <EmptyState icon={<ClipboardList />} title={t("noMeasurements")} description={t("noMeasurementsHint")} />
      ) : (
        <Table>
          <THead>
            <tr>
              <TH>{t("colDate")}</TH>
              <TH>{t("colTest")}</TH>
              <TH>{t("colValues")}</TH>
              <TH className="hidden md:table-cell">{t("colSession")}</TH>
            </tr>
          </THead>
          <TBody>
            {rows.map((r: AthleteResult) => (
              <TR key={r.id}>
                <TD className="whitespace-nowrap tabular">{f.dateTime(new Date(`${r.measured_on}T00:00:00`), { dateStyle: "medium" })}</TD>
                <TD className="font-medium">{c.name(r.test_name)}</TD>
                <TD>
                  <ul className="flex flex-col gap-0.5 text-sm">
                    {Object.entries(r.measures).map(([k, v]) => (
                      <li key={k}><span className="text-muted">{c.name(k)}:</span> <span className="tabular">{num(v)}</span></li>
                    ))}
                  </ul>
                </TD>
                <TD className="hidden text-muted md:table-cell">{r.session?.name ?? "—"}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      )}
    </Card>
  );
}
