"use client";

import { ApiError, type Athlete, type CatalogTest, type Study } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Plus, RefreshCw, Search, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { normalize } from "@/components/sessions/queue";
import { TestsStep } from "@/components/sessions/setup-steps";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { fullName, WithClub } from "@/components/work/common";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";

function Back() {
  const t = useTranslations("studies");
  return (
    <Button variant="ghost" asChild className="-ms-3 self-start">
      <Link href="/sessions"><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("back")}</Link>
    </Button>
  );
}

export function NewStudyScreen() {
  return <WithClub>{(club) => <Loader key={club.id} clubId={club.id} />}</WithClub>;
}

export function StudyScreen({ id }: { id: string }) {
  const t = useTranslations("studies");
  const study = useQuery({ queryKey: ["study", id, "edit"], queryFn: () => api.studies.get(id), staleTime: Infinity, gcTime: 0, retry: false, refetchOnWindowFocus: false });
  if (study.isLoading) return <Skeleton className="h-96" />;
  if (!study.data) return <Card><EmptyState title={t("notFound")} action={<Back />} /></Card>;
  return <Loader key={study.data.updated_at} clubId={study.data.club_id} study={study.data} onReload={() => void study.refetch()} />;
}

function Loader({ clubId, study, onReload }: { clubId: string; study?: Study; onReload?: () => void }) {
  const catalog = useQuery({ queryKey: ["catalog", "tests", "all"], queryFn: () => api.catalog.tests({ limit: 1000, include_closed: true }), staleTime: 5 * 60_000 });
  const roster = useQuery({ queryKey: ["athletes", clubId, "", true, "all"], queryFn: () => api.athletes.list(clubId, { include_archived: true, limit: 500 }) });
  if (!catalog.data || !roster.data) return <Skeleton className="h-96" />;
  return <Editor clubId={clubId} study={study} catalog={catalog.data} roster={roster.data.items} onReload={onReload} />;
}

/** Grup/zaman satırı: ad değişse de kimliği aynı kalır (atamalar ve oturumlar kopmaz). */
type Row = { key: string; name: string; original?: string; locked?: boolean };
let serial = 0;
const row = (name = "", extra: Partial<Row> = {}): Row => ({ key: `r${(serial += 1)}`, name, ...extra });

function Rows({ rows, setRows, label, placeholder, addLabel, max }: {
  rows: Row[]; setRows: (rows: Row[]) => void; label: (n: number) => string; placeholder?: string; addLabel: string; max: number;
}) {
  const t = useTranslations("studies");
  return (
    <div className="flex flex-col gap-2">
      <ul className="flex flex-col gap-2">
        {rows.map((r, i) => (
          <li key={r.key} className="flex items-center gap-2">
            <Input value={r.name} maxLength={60} aria-label={label(i + 1)} placeholder={placeholder ?? label(i + 1)}
              onChange={(e) => setRows(rows.map((x) => (x.key === r.key ? { ...x, name: e.target.value } : x)))} />
            {r.locked ? <Badge className="shrink-0">{t("locked")}</Badge> : (
              <Button variant="ghost" size="icon" onClick={() => setRows(rows.filter((x) => x.key !== r.key))} aria-label={t("remove", { name: r.name || label(i + 1) })}>
                <X aria-hidden="true" />
              </Button>
            )}
          </li>
        ))}
      </ul>
      <Button variant="secondary" className="self-start" disabled={rows.length >= max} onClick={() => setRows([...rows, row()])}><Plus aria-hidden="true" />{addLabel}</Button>
    </div>
  );
}

function Editor({ clubId, study, catalog, roster, onReload }: {
  clubId: string; study?: Study; catalog: CatalogTest[]; roster: Athlete[]; onReload?: () => void;
}) {
  const t = useTranslations();
  const qc = useQueryClient();
  const router = useRouter();
  const tests = useMemo<Record<string, CatalogTest>>(() => Object.fromEntries(catalog.map((x) => [x.name, x])), [catalog]);
  const [name, setName] = useState(study?.name ?? "");
  const [chosen, setChosen] = useState<string[]>(study?.tests ?? []);
  const [times, setTimes] = useState<Row[]>(() => study
    ? study.times.map((z) => row(z.name, { original: z.name, locked: !!z.session_id || !!z.draft_id }))
    : [row(t("studies.pre")), row(t("studies.post"))]);
  const [groups, setGroups] = useState<Row[]>(() => (study?.groups ?? []).map((g) => row(g)));
  const [assigned, setAssigned] = useState<Record<string, string>>(() => {
    const keys = Object.fromEntries(groups.map((g) => [g.name, g.key]));
    return Object.fromEntries(Object.entries(study?.assignments ?? {}).flatMap(([a, g]) => (keys[g] ? [[a, keys[g]!]] : [])));
  });
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);

  useEffect(() => setError(null), [name, chosen, times, groups]); // düzeltilen eksik ekranda kalmasın

  const query = q.trim().toLocaleLowerCase();
  const people = roster.filter((a) => (!a.archived_at || assigned[a.id]) && !a.anonymized_at);
  const visible = people.filter((a) => !query || `${fullName(a)} ${a.group_name ?? ""}`.toLocaleLowerCase().includes(query));
  const groupName = Object.fromEntries(groups.map((g) => [g.key, g.name.trim()]));
  const assign = (ids: string[], key: string) =>
    setAssigned((prev) => {
      const next = { ...prev };
      for (const id of ids) if (key) next[id] = key; else delete next[id];
      return next;
    });

  async function save() {
    const z = times.map((r) => ({ ...r, name: r.name.trim() })).filter((r) => r.name || r.locked);
    const g = groups.map((r) => r.name.trim()).filter(Boolean);
    const repeated = (xs: string[]) => new Set(xs.map((x) => x.toLocaleLowerCase())).size !== xs.length;
    const problem = !name.trim() ? "name" : !chosen.length ? "tests" : !z.length || z.some((r) => !r.name) ? "times"
      : repeated(z.map((r) => r.name)) || repeated(g) ? "unique" : null;
    if (problem) return setError(t(`studies.need.${problem}`));
    setError(null);
    setBusy(true);
    const body = {
      name: name.trim(), tests: chosen, times: z.map((r) => r.name), groups: g,
      assignments: Object.fromEntries(Object.entries(assigned).flatMap(([a, k]) => (groupName[k] ? [[a, groupName[k]!]] : []))),
    };
    try {
      if (study) {
        const renamed = Object.fromEntries(z.filter((r) => r.original && r.original !== r.name).map((r) => [r.original!, r.name]));
        await api.studies.update(study.id, { ...body, updated_at: study.updated_at, renamed_times: renamed });
      } else await api.studies.create(clubId, body);
      toast.success(t("studies.saved"));
      for (const key of ["studies", "sessions", "study", "drafts"]) void qc.invalidateQueries({ queryKey: [key], refetchType: "none" });
      router.push("/sessions");
    } catch (e) {
      setStale(e instanceof ApiError && e.code === "studies.changed");
      setError(t(`errors.${errorKey(e)}`));
      setBusy(false);
    }
  }

  const example = `${name.trim() || t("studies.name")} · ${times[0]?.name.trim() || t("studies.pre")}`;
  return (
    <div className="flex flex-col gap-6 pb-24">
      <Back />
      <PageHeader title={study ? t("studies.editTitle") : t("studies.new")} description={t("studies.hint")} />
      {study?.unresolved ? <Notice tone="warning">{t("studies.unresolved", { count: study.unresolved })}</Notice> : null}
      <Card>
        <CardContent className="pt-6">
          <Field label={t("studies.name")} hint={t("studies.nameHint", { example })} required className="max-w-xl">
            <Input value={name} maxLength={130} onChange={(e) => setName(e.target.value)} />
          </Field>
        </CardContent>
      </Card>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>{t("studies.times")}</CardTitle><CardDescription>{t("studies.timesHint")}</CardDescription></CardHeader>
          <CardContent><Rows rows={times} setRows={setTimes} label={(n) => t("studies.timeN", { n })} addLabel={t("studies.addTime")} max={12} /></CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>{t("studies.groups")}</CardTitle><CardDescription>{t("studies.groupsHint")}</CardDescription></CardHeader>
          <CardContent><Rows rows={groups} setRows={setGroups} label={(n) => t("studies.groupN", { n })} addLabel={t("studies.addGroup")} max={12} /></CardContent>
        </Card>
      </div>
      <TestsStep payload={normalize({ tests: chosen })} update={(fn) => setChosen((x) => fn(normalize({ tests: x })).tests)} tests={tests} />
      <Card>
        <CardHeader><CardTitle>{t("studies.assign")}</CardTitle><CardDescription>{t("studies.assignHint")}</CardDescription></CardHeader>
        <CardContent className="flex flex-col gap-4">
          {!people.length ? <p className="text-sm text-muted">{t("sessions.noAthletes")}</p> : !groups.some((g) => g.name.trim()) ? <p className="text-sm text-muted">{t("studies.assignNoGroups")}</p> : (
            <>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <label className="relative block w-full sm:max-w-sm">
                  <span className="sr-only">{t("athletes.search")}</span>
                  <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
                  <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("athletes.search")} className="ps-9" />
                </label>
                <label className="flex items-center gap-2 text-sm sm:ms-auto">
                  <span className="shrink-0">{t("studies.assignVisible")}</span>
                  <Select value="" className="w-44" onChange={(e) => assign(visible.map((a) => a.id), e.target.value === "-" ? "" : e.target.value)}>
                    <option value="" disabled>{t("studies.chooseGroup")}</option>
                    {groups.filter((g) => g.name.trim()).map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}
                    <option value="-">{t("studies.unassigned")}</option>
                  </Select>
                </label>
              </div>
              <ul className="divide-y divide-border rounded-lg border border-border">
                {visible.map((a) => (
                  <li key={a.id} className="flex items-center justify-between gap-3 px-3 py-2">
                    <span className="min-w-0 truncate text-sm font-medium">{fullName(a)}</span>
                    <Select value={groupName[assigned[a.id] ?? ""] ? assigned[a.id] : ""} onChange={(e) => assign([a.id], e.target.value)} className="w-44 shrink-0" aria-label={fullName(a)}>
                      <option value="">{t("studies.unassigned")}</option>
                      {groups.filter((g) => g.name.trim()).map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}
                    </Select>
                  </li>
                ))}
              </ul>
            </>
          )}
        </CardContent>
      </Card>
      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 backdrop-blur lg:start-[17rem]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-end gap-3 px-4 py-3 sm:px-6">
          {error ? <p className="min-w-0 flex-1 text-sm font-medium text-danger" role="alert">{error}</p> : null}
          {stale && onReload ? <Button variant="secondary" onClick={onReload}><RefreshCw aria-hidden="true" />{t("studies.reload")}</Button> : null}
          <Button loading={busy} onClick={() => void save()}>{t("studies.save")}</Button>
        </div>
      </div>
    </div>
  );
}
