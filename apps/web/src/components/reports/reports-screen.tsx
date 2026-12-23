"use client";

import type { Athlete, DownloadedFile } from "@performetre/api-client";
import { localeInfo, locales, type Locale } from "@performetre/i18n";
import { useQueries, useQuery } from "@tanstack/react-query";
import { Building2, ClipboardList, FileDown, HeartHandshake, Info, Languages, Lock, RotateCw, UserRound } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState, type ReactNode } from "react";
import { Notice } from "@/components/comparison/shared";
import { useActiveClub, type WorkClub } from "@/components/shell/club-context";
import { useSessionUser } from "@/components/shell/session-context";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { fullName, WithClub } from "@/components/work/common";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { saveFile } from "@/lib/save-file";
import { useApiErrorToast } from "@/lib/use-api-error";

const TABS = ["parent", "coach", "club"] as const;
type Tab = (typeof TABS)[number];
const ICON: Record<Tab, ReactNode> = { parent: <HeartHandshake />, coach: <ClipboardList />, club: <Building2 /> };

/**
 * Raporlar (eski Raporlar sekmeleri): personel için Veli · Antrenör · Kulüp raporu; veli için yalnız kendi
 * çocuğunun veli raporu. Rapor sunucuda üretilen bağımsız bir HTML belgesidir; burada betiksiz, yalıtılmış bir
 * iframe'de (sandbox, srcdoc) gösterilir ve sunucuda A4 PDF'e çevrilerek indirilir.
 */
export function ReportsScreen() {
  const { club, loading } = useActiveClub();
  const user = useSessionUser();
  if (loading) return <Skeleton className="h-64" />;
  if (club) return <StaffReports key={club.id} club={club} />;
  if (user.memberships.some((m) => m.role === "parent")) return <ParentReports />;
  return <WithClub>{() => null}</WithClub>;
}

function useParam(name: string) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const set = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) (v ? next.set(k, v) : next.delete(k));
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  };
  return [params.get(name) ?? "", set] as const;
}

function sortAthletes(items: Athlete[]) {
  return [...items].sort((a, b) => fullName(a).localeCompare(fullName(b)));
}

function StaffReports({ club }: { club: WorkClub }) {
  const t = useTranslations("reports");
  const uiLocale = useLocale() as Locale;
  const [rawTab, set] = useParam("tab");
  const [athleteParam] = useParam("athlete");
  const tab: Tab = TABS.includes(rawTab as Tab) ? (rawTab as Tab) : "parent";
  const [lang, setLang] = useState<Locale>(uiLocale);
  const [roster, setRoster] = useState(false);
  const athletes = useQuery({ queryKey: ["athletes", club.id, "all"], queryFn: () => api.athletes.list(club.id, { limit: 500 }) });
  const list = useMemo(() => sortAthletes(athletes.data?.items ?? []), [athletes.data]);
  const athlete = list.find((a) => a.id === athleteParam) ?? list[0];

  return (
    <>
      <PageHeader eyebrow={club.name} title={t("title")} description={t("subtitle")} />
      <div role="tablist" aria-label={t("tabsLabel")}
        className="mb-6 grid grid-cols-3 gap-1 rounded-xl border border-border bg-sunken p-1">
        {TABS.map((k) => (
          <button key={k} type="button" role="tab" id={`rep-tab-${k}`} aria-controls={`rep-panel-${k}`}
            aria-selected={tab === k} onClick={() => set({ tab: k })}
            className={cn("flex min-h-11 items-center justify-center gap-2 rounded-lg px-2 text-sm font-medium",
              "[&>svg]:size-4 [&>svg]:shrink-0",
              tab === k ? "bg-surface text-fg shadow-sm" : "text-muted hover:text-fg")}>
            {ICON[k]}<span className="truncate">{t(`tabs.${k}`)}</span>
          </button>
        ))}
      </div>
      <section id={`rep-panel-${tab}`} role="tabpanel" aria-labelledby={`rep-tab-${tab}`} className="flex flex-col gap-5">
        <p className="text-sm text-muted">{t(`about.${tab}`)}</p>
        <Card>
          <CardContent className="grid gap-4 pt-5 md:grid-cols-2">
            {tab !== "club" ? (
              <Field label={t("athlete")}>
                <Select dir="auto" value={athlete?.id ?? ""} disabled={!list.length}
                  onChange={(e) => set({ athlete: e.target.value })}>
                  {!list.length ? <option value="">—</option> : null}
                  {list.map((a) => <option key={a.id} value={a.id}>{fullName(a)}</option>)}
                </Select>
              </Field>
            ) : (
              <label className="flex min-h-11 items-center gap-3 text-sm md:col-span-2">
                <input type="checkbox" className="size-5 shrink-0 accent-[var(--pf-primary)]" checked={roster}
                  onChange={(e) => setRoster(e.target.checked)} />
                <span>{t("roster")}<span className="block text-xs text-muted">{t("rosterHint")}</span></span>
              </label>
            )}
            {tab === "parent" ? <LanguageField value={lang} onChange={setLang} /> : null}
          </CardContent>
        </Card>
        {tab !== "parent" && uiLocale !== "tr" ? <Notice icon={<Languages />}>{t("turkishOnly")}</Notice> : null}
        {athletes.isLoading ? <Skeleton className="h-96" /> : tab === "club" ? (
          <ReportViewer key={`club-${roster}`} queryKey={["report", "club", club.id, roster]}
            title={t("frameTitle", { report: t("tabs.club"), name: club.name })}
            html={() => api.reports.club(club.id, roster)} pdf={() => api.reports.clubPdf(club.id, roster)} />
        ) : !athlete ? (
          <Card><EmptyState icon={<UserRound />} title={t("noAthletes")} /></Card>
        ) : tab === "parent" ? (
          <ReportViewer queryKey={["report", "parent", athlete.id, lang]}
            title={t("frameTitle", { report: t("tabs.parent"), name: fullName(athlete) })}
            html={() => api.reports.parent(athlete.id, lang)} pdf={() => api.reports.parentPdf(athlete.id, lang)} />
        ) : (
          <ReportViewer queryKey={["report", "coach", athlete.id]}
            title={t("frameTitle", { report: t("tabs.coach"), name: fullName(athlete) })}
            html={() => api.reports.coach(athlete.id)} pdf={() => api.reports.coachPdf(athlete.id)} />
        )}
      </section>
    </>
  );
}

/** Veli: bağlı olduğu sporcular (veritabanı yalnız onları gösterir); rapor dili varsayılan olarak arayüz dili. */
function ParentReports() {
  const t = useTranslations("reports");
  const user = useSessionUser();
  const uiLocale = useLocale() as Locale;
  const [athleteParam, set] = useParam("athlete");
  const [lang, setLang] = useState<Locale>(uiLocale);
  const clubs = user.memberships.filter((m) => m.role === "parent").map((m) => m.club);
  const queries = useQueries({
    queries: clubs.map((c) => ({
      queryKey: ["athletes", c.id, "all"],
      queryFn: () => api.athletes.list(c.id, { limit: 500 }),
    })),
  });
  const loading = queries.some((q) => q.isLoading);
  const list = sortAthletes(queries.flatMap((q) => q.data?.items ?? []));
  const athlete = list.find((a) => a.id === athleteParam) ?? list[0];

  return (
    <>
      <PageHeader title={t("title")} description={t("parentSubtitle")} />
      {!user.features.parent_reports ? (
        <Card><EmptyState icon={<Lock />} title={t("parentOff")} /></Card>
      ) : loading ? <Skeleton className="h-96" /> : !athlete ? (
        <Card><EmptyState icon={<UserRound />} title={t("parentNone")} /></Card>
      ) : (
        <div className="flex flex-col gap-5">
          <Card>
            <CardContent className="grid gap-4 pt-5 md:grid-cols-2">
              {list.length > 1 ? (
                <Field label={t("athlete")}>
                  <Select dir="auto" value={athlete.id} onChange={(e) => set({ athlete: e.target.value })}>
                    {list.map((a) => <option key={a.id} value={a.id}>{fullName(a)}</option>)}
                  </Select>
                </Field>
              ) : (
                <div className="flex min-h-11 items-center gap-2 font-semibold">
                  <UserRound className="size-4 text-muted" aria-hidden="true" />{fullName(athlete)}
                </div>
              )}
              <LanguageField value={lang} onChange={setLang} />
            </CardContent>
          </Card>
          <ReportViewer queryKey={["report", "parent", athlete.id, lang]}
            title={t("frameTitle", { report: t("tabs.parent"), name: fullName(athlete) })}
            html={() => api.reports.parent(athlete.id, lang)} pdf={() => api.reports.parentPdf(athlete.id, lang)} />
        </div>
      )}
    </>
  );
}

function LanguageField({ value, onChange }: { value: Locale; onChange: (l: Locale) => void }) {
  const t = useTranslations("reports");
  return (
    <Field label={t("language")} hint={t("languageHint")}>
      <Select value={value} onChange={(e) => onChange(e.target.value as Locale)}>
        {locales.map((l) => <option key={l} value={l} lang={l}>{localeInfo[l].nativeName}</option>)}
      </Select>
    </Field>
  );
}

/**
 * Rapor önizlemesi: `sandbox=""` ile betik, form, açılır pencere ve üst sayfaya erişim kapalı; içerik ayrı
 * (opak) bir kökende çalışır. PDF sunucuda üretilir; yazdırıcı meşgul/yoksa anlaşılır bir hata gösterilir.
 */
function ReportViewer({ queryKey, title, html, pdf }: {
  queryKey: unknown[]; title: string; html: () => Promise<string>; pdf: () => Promise<DownloadedFile>;
}) {
  const t = useTranslations("reports");
  const onError = useApiErrorToast();
  const { features } = useSessionUser();
  const [busy, setBusy] = useState(false);
  const doc = useQuery({ queryKey, queryFn: html, staleTime: 30_000, retry: false });
  const download = async () => {
    setBusy(true);
    try {
      saveFile(await pdf());
    } catch (e) {
      onError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        {features.server_pdf ? (
          <Button type="button" onClick={download} disabled={busy || !doc.data} loading={busy}>
            {busy ? null : <FileDown aria-hidden="true" />}{busy ? t("preparingPdf") : t("downloadPdf")}
          </Button>
        ) : null}
        <p className="text-sm text-muted">{t("previewNote")}</p>
      </div>
      {doc.isLoading ? <Skeleton className="h-[70vh]" /> : doc.isError ? (
        <Card>
          <EmptyState icon={<Info />} title={t("loadFailed")} action={
            <Button type="button" variant="secondary" onClick={() => doc.refetch()}>
              <RotateCw aria-hidden="true" />{t("retry")}
            </Button>
          } />
        </Card>
      ) : (
        <iframe title={title} sandbox="" srcDoc={doc.data ?? ""} referrerPolicy="no-referrer"
          className="h-[75vh] min-h-[28rem] w-full rounded-xl border border-border bg-surface" />
      )}
    </div>
  );
}
