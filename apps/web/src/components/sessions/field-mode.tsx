"use client";

import { ApiError, type Athlete, type CatalogTest, type Draft, type DraftCheck } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, CircleAlert, CircleCheck, CloudOff, Flag, FlaskConical, Info, Loader2, RefreshCw, TriangleAlert } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { fullName, WarningList } from "@/components/work/common";
import { useActiveClub } from "@/components/shell/club-context";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { useApiErrorToast } from "@/lib/use-api-error";
import { useDraftSync, type SyncStatus } from "./draft-sync";
import { todayIso, valueCount } from "@performetre/field";
import { AthletesStep, InfoStep, TestsStep } from "./setup-steps";
import { useDay } from "./sessions-screen";
import { NextMode, TableMode } from "./values-step";

type Step = 1 | 2 | 3 | 4;

export function FieldModeScreen({ id }: { id: string }) {
  const t = useTranslations();
  const draft = useQuery({ queryKey: ["draft", id], queryFn: () => api.sessions.draft(id), staleTime: Infinity, gcTime: 0, retry: false });
  if (draft.isLoading) return <Skeleton className="h-96" />;
  if (!draft.data)
    return (
      <Card>
        <EmptyState title={t("errors.sessions_draft_not_found")} action={<Button asChild variant="secondary"><Link href="/sessions">{t("sessions.backToList")}</Link></Button>} />
      </Card>
    );
  if (draft.data.status === "submitted")
    return (
      <Card>
        <EmptyState
          icon={<CircleCheck />}
          title={t("errors.sessions_draft_submitted")}
          action={draft.data.submitted_session_id ? <Button asChild><Link href={`/sessions/${draft.data.submitted_session_id}`}>{t("sessions.openSession")}</Link></Button> : undefined}
        />
      </Card>
    );
  return <FieldMode draft={draft.data} />;
}

function SyncBadge({ status, offlineSince }: { status: SyncStatus; offlineSince: boolean }) {
  const t = useTranslations("sessions.sync");
  const map = {
    saved: { icon: CircleCheck, cls: "text-success" },
    dirty: { icon: Loader2, cls: "text-muted" },
    saving: { icon: Loader2, cls: "animate-spin text-muted" },
    offline: { icon: CloudOff, cls: "text-warning" },
    conflict: { icon: TriangleAlert, cls: "text-danger" },
    submitted: { icon: CircleCheck, cls: "text-success" },
  } as const;
  const { icon: Icon, cls } = map[status];
  return (
    <span className="inline-flex items-center gap-1.5 text-sm text-muted" role="status" aria-live="polite">
      <Icon className={cn("size-4", cls)} aria-hidden="true" />
      {t(status)}
      {status === "offline" && offlineSince ? <span className="sr-only">{t("offlineHint")}</span> : null}
    </span>
  );
}

function FieldMode({ draft }: { draft: Draft }) {
  const c = useCatalogText();
  const t = useTranslations();
  const f = useFormatter();
  const qc = useQueryClient();
  const router = useRouter();
  const showError = useApiErrorToast();
  const day = useDay();
  const { club } = useActiveClub();
  const sync = useDraftSync(draft);
  const { payload, update } = sync;

  const catalog = useQuery({ queryKey: ["catalog", "tests", "all"], queryFn: () => api.catalog.tests({ limit: 1000, include_closed: true }), staleTime: 5 * 60_000 });
  const tests = useMemo<Record<string, CatalogTest>>(() => Object.fromEntries((catalog.data ?? []).map((x) => [x.name, x])), [catalog.data]);
  const roster = useQuery({
    queryKey: ["athletes", draft.club_id, "", true, "all"],
    queryFn: () => api.athletes.list(draft.club_id, { include_archived: true, limit: 500 }),
  });
  const athleteList = roster.data?.items ?? [];
  const athletes = useMemo<Record<string, Athlete>>(() => Object.fromEntries(athleteList.map((a) => [a.id, a])), [athleteList]);

  const studyId = payload.study?.id;
  const study = useQuery({ queryKey: ["study", studyId], queryFn: () => api.studies.get(studyId!), enabled: !!studyId, retry: false }).data;

  const [step, setStep] = useState<Step>(() => (!draft.payload.tests?.length ? 1 : !draft.payload.athletes?.length ? 2 : 4));
  const [mode, setMode] = useState<"next" | "table">("next");
  useEffect(() => {
    // Eski davranış: telefon/tablet → Sıradaki, bilgisayar → Tablo (değiştirilebilir).
    setMode(window.matchMedia("(pointer: coarse)").matches || window.innerWidth < 900 ? "next" : "table");
  }, []);

  const [checking, setChecking] = useState(false);
  const [check, setCheck] = useState<DraftCheck | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Kulüp değişirse bu taslak başka kulübündür: listeye dön.
  useEffect(() => {
    if (club && club.id !== draft.club_id) router.push("/sessions");
  }, [club, draft.club_id, router]);

  const measuredOn = payload.info?.held_on || todayIso();
  const names = useMemo(() => Object.fromEntries(Object.values(athletes).map((a) => [a.id, fullName(a)])), [athletes]);
  const canGo = (s: Step) => s === 1 || (s === 2 && payload.tests.length > 0) || (s >= 3 && payload.tests.length > 0 && payload.athletes.length > 0);

  async function openCheck() {
    setChecking(true);
    try {
      if (!(await sync.flush())) {
        toast.error(t(sync.status === "conflict" ? "errors.sessions_draft_conflict" : "sessions.sync.cannotCheckOffline"));
        return;
      }
      setCheck(await api.sessions.check(draft.id));
    } catch (e) {
      showError(e);
    } finally {
      setChecking(false);
    }
  }

  async function submit() {
    if (!check) return;
    setSubmitting(true);
    try {
      const r = await api.sessions.submit(draft.id, sync.version(), check.warnings.length > 0);
      sync.markSubmitted();
      void qc.invalidateQueries({ queryKey: ["sessions", draft.club_id] });
      void qc.invalidateQueries({ queryKey: ["drafts", draft.club_id] });
      void qc.invalidateQueries({ queryKey: ["studies", draft.club_id] });
      toast.success(t("sessions.submitted", { records: r.records, name: r.session_name }));
      router.push(`/sessions/${r.session_id}`);
    } catch (e) {
      if (e instanceof ApiError && (e.code === "sessions.invalid_values" || e.code === "sessions.confirm_warnings")) {
        setCheck(await api.sessions.check(draft.id).catch(() => check));
      }
      showError(e);
    } finally {
      setSubmitting(false);
    }
  }

  const steps: { n: Step; label: string }[] = [
    { n: 1, label: t("sessions.step.tests") },
    { n: 2, label: t("sessions.step.athletes") },
    { n: 3, label: t("sessions.step.info") },
    { n: 4, label: t("sessions.step.values") },
  ];

  return (
    <div className="flex flex-col gap-5 pb-24">
      <Button variant="ghost" asChild className="-ms-3 self-start">
        <Link href="/sessions"><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("sessions.backToList")}</Link>
      </Button>
      <PageHeader
        eyebrow={t("sessions.fieldMode")}
        title={(study && payload.study ? `${study.name} · ${payload.study.time}` : payload.info?.name) || t("sessions.untitled")}
        description={t("sessions.draftSummary", { tests: payload.tests.length, athletes: payload.athletes.length, values: valueCount(payload) })}
        actions={<SyncBadge status={sync.status} offlineSince={sync.status === "offline"} />}
      />

      {study && payload.study ? (
        <Banner tone="info" icon={<FlaskConical />}>{t("sessions.studyBanner", { study: study.name, time: payload.study.time })}</Banner>
      ) : null}
      {sync.status === "offline" ? (
        <Banner tone="warning" icon={<CloudOff />}>{t("sessions.sync.offlineBanner")}</Banner>
      ) : null}
      {sync.conflict ? (
        <Banner tone="danger" icon={<TriangleAlert />}>
          <p>{t("sessions.sync.conflictBanner")}</p>
          <div className="flex flex-wrap gap-2 pt-2">
            <Button variant="secondary" onClick={() => sync.resolveConflict("server")}><RefreshCw aria-hidden="true" />{t("sessions.sync.keepServer")}</Button>
            <Button onClick={() => sync.resolveConflict("mine")}>{t("sessions.sync.keepMine")}</Button>
          </div>
        </Banner>
      ) : null}
      {sync.restorable ? (
        <Banner tone="info" icon={<RefreshCw />}>
          <p>{t("sessions.sync.restoreBanner", { when: f.dateTime(new Date(sync.restorable.at), { dateStyle: "medium", timeStyle: "short" }) })}</p>
          <div className="flex flex-wrap gap-2 pt-2">
            <Button variant="secondary" onClick={() => sync.restore(false)}>{t("sessions.sync.discardLocal")}</Button>
            <Button onClick={() => sync.restore(true)}>{t("sessions.sync.restoreLocal")}</Button>
          </div>
        </Banner>
      ) : null}

      <nav aria-label={t("sessions.stepsLabel")}>
        <ol className="flex flex-wrap gap-2">
          {steps.map((s) => (
            <li key={s.n}>
              <button
                type="button"
                disabled={!canGo(s.n)}
                aria-current={step === s.n ? "step" : undefined}
                onClick={() => setStep(s.n)}
                className={cn(
                  "flex min-h-11 items-center gap-2 rounded-full border px-4 text-sm disabled:opacity-50",
                  step === s.n ? "border-primary bg-primary-soft font-semibold text-on-primary-soft" : "border-border bg-surface hover:bg-sunken",
                )}
              >
                <span className="tabular">{s.n}</span>{s.label}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      {step === 1 ? <TestsStep payload={payload} update={update} tests={tests} /> : null}
      {step === 2 ? (roster.isLoading ? <Skeleton className="h-64" /> : <AthletesStep payload={payload} update={update} athletes={athleteList} study={study} />) : null}
      {step === 3 ? <InfoStep payload={payload} update={update} /> : null}
      {step === 4 ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex rounded-lg border border-border bg-sunken p-1" role="radiogroup" aria-label={t("sessions.modeLabel")}>
              {(["next", "table"] as const).map((m) => (
                <button key={m} type="button" role="radio" aria-checked={mode === m} onClick={() => setMode(m)}
                  className={cn("min-h-11 rounded-md px-4 text-sm", mode === m ? "bg-surface font-semibold shadow-xs" : "text-muted hover:text-fg")}>
                  {t(`sessions.mode.${m}`)}
                </button>
              ))}
            </div>
            <p className="text-sm text-muted">{t("sessions.measuredOn", { date: day(measuredOn) })}</p>
          </div>
          {catalog.isLoading || roster.isLoading ? (
            <Skeleton className="h-96" />
          ) : mode === "next" ? (
            <NextMode payload={payload} update={update} tests={tests} athletes={athletes} measuredOn={measuredOn} onFinish={openCheck} />
          ) : (
            <TableMode payload={payload} update={update} tests={tests} athletes={athletes} measuredOn={measuredOn} />
          )}
        </>
      ) : null}

      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 backdrop-blur lg:start-[17rem]">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Button variant="secondary" disabled={step === 1} onClick={() => setStep((step - 1) as Step)}>
            <ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("sessions.prevStep")}
          </Button>
          {step < 4 ? (
            <Button disabled={!canGo((step + 1) as Step)} onClick={() => setStep((step + 1) as Step)}>
              {t("sessions.nextStep")}<ArrowRight className="rtl:rotate-180" aria-hidden="true" />
            </Button>
          ) : (
            <Button loading={checking} disabled={!valueCount(payload)} onClick={() => void openCheck()}>
              {checking ? null : <Flag aria-hidden="true" />}{t("sessions.checkAndSave")}
            </Button>
          )}
        </div>
      </div>

      <Dialog open={!!check} onOpenChange={(o) => !o && setCheck(null)}>
        {check ? (
          <DialogContent title={t("sessions.confirmTitle")} description={t("sessions.confirmHint")} closeLabel={t("common.close")} className="max-w-2xl">
            <div className="flex flex-col gap-5">
              <dl className="grid grid-cols-2 gap-4 rounded-lg bg-sunken p-4 text-sm sm:grid-cols-4">
                <div><dt className="text-xs text-muted">{t("sessions.name")}</dt><dd className="font-medium">{check.session_name}</dd></div>
                <div><dt className="text-xs text-muted">{t("sessions.date")}</dt><dd className="font-medium tabular">{day(check.held_on)}</dd></div>
                <div><dt className="text-xs text-muted">{t("sessions.colAthletes")}</dt><dd className="font-medium tabular">{check.athletes}</dd></div>
                <div><dt className="text-xs text-muted">{t("sessions.colRecords")}</dt><dd className="font-medium tabular">{check.records}</dd></div>
              </dl>
              {check.joins ? (
                <Banner tone="info" icon={<Info />}>
                  <p>{t("sessions.joins", { date: day(check.joins.held_on) })}</p>
                  {check.joins.already_recorded ? <p className="pt-1">{t("sessions.joinsRepeated", { count: check.joins.already_recorded })}</p> : null}
                </Banner>
              ) : null}
              {check.problems.length ? (
                <div className="flex flex-col gap-2 rounded-lg bg-danger-soft p-4 text-sm" role="alert">
                  <p className="flex items-center gap-2 font-semibold text-danger"><CircleAlert className="size-4" aria-hidden="true" />{t("sessions.problemsTitle")}</p>
                  <ul className="list-disc ps-5">
                    {check.problems.map((p, i) => (
                      <li key={i}>
                        {[p.athlete_id ? names[p.athlete_id] : null, p.test && c.name(p.test), p.variable && c.name(p.variable)].filter(Boolean).join(" · ") || (study?.name ?? t("sessions.studyGroup"))}: {t(`sessions.problem.${p.code as "not_a_number"}`)}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {check.warnings.length ? (
                <div className="flex flex-col gap-2">
                  <p className="text-sm font-semibold">{t("sessions.warningsTitle", { count: check.warnings.length })}</p>
                  <WarningList warnings={check.warnings} names={names} />
                </div>
              ) : null}
              {check.derived_notes.length ? (
                <div className="flex flex-col gap-1 text-sm text-muted">
                  <p className="font-medium text-fg">{t("sessions.derivedNotes")}</p>
                  <ul className="list-disc ps-5">{check.derived_notes.map((n, i) => <li key={i}>{names[n.athlete_id]} · {c.name(n.test)}: <span lang="tr">{n.text_tr}</span></li>)}</ul>
                </div>
              ) : null}
              <div className="flex justify-end gap-2 border-t border-border pt-4">
                <Button variant="secondary" onClick={() => setCheck(null)}>{t("sessions.keepEditing")}</Button>
                <Button loading={submitting} disabled={!!check.problems.length || !check.records} onClick={() => void submit()}>
                  {check.warnings.length ? t("sessions.saveWithWarnings") : t("sessions.saveSession")}
                </Button>
              </div>
            </div>
          </DialogContent>
        ) : null}
      </Dialog>
    </div>
  );
}

function Banner({ tone, icon, children }: { tone: "warning" | "danger" | "info"; icon: React.ReactNode; children: React.ReactNode }) {
  const cls = { warning: "bg-warning-soft [&>svg]:text-warning", danger: "bg-danger-soft [&>svg]:text-danger", info: "bg-info-soft [&>svg]:text-info" }[tone];
  return (
    <div className={cn("flex items-start gap-3 rounded-lg p-4 text-sm [&>svg]:mt-0.5 [&>svg]:size-5 [&>svg]:shrink-0", cls)} role={tone === "info" ? "status" : "alert"}>
      {icon}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
