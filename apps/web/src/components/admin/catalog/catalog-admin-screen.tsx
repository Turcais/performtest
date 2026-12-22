"use client";

import type { CatalogRelease } from "@performetre/api-client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleCheck, History, Library, Lock, Plus, Ruler, Search } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useFormatter, useTranslations } from "next-intl";
import { useDeferredValue, useMemo, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { ConfirmDialog } from "../confirm-dialog";
import { DraftBar } from "./draft-bar";
import { ChangeList, normHref, PendingBadge, StatusBadge, testHref, useDraftSaved } from "./shared";

const TABS = ["tests", "norms", "releases"] as const;
type Tab = (typeof TABS)[number];
const fold = (s: string) => s.toLocaleLowerCase("tr").normalize("NFD").replace(/\p{M}/gu, "").replace(/ı/g, "i");

export function CatalogAdminScreen() {
  const t = useTranslations("catalogAdmin");
  const router = useRouter();
  const wanted = useSearchParams().get("tab") as Tab | null;
  const tab: Tab = wanted && TABS.includes(wanted) ? wanted : "tests";
  return (
    <>
      <PageHeader title={t("pageTitle")} description={t("subtitle")}
        actions={<Button asChild><Link href="/admin/catalog/test"><Plus aria-hidden="true" />{t("newTest")}</Link></Button>} />
      <DraftBar />
      <div className="mb-5 inline-flex max-w-full overflow-x-auto rounded-lg border border-border bg-sunken p-1" role="tablist" aria-label={t("pageTitle")}>
        {TABS.map((k) => (
          <button key={k} type="button" role="tab" id={`cat-tab-${k}`} aria-controls="cat-panel" aria-selected={tab === k}
            onClick={() => router.replace(`/admin/catalog?tab=${k}`)}
            className={cn("h-11 whitespace-nowrap rounded-md px-4 text-sm font-medium", tab === k ? "bg-surface text-fg shadow-xs" : "text-muted hover:text-fg")}>
            {t(`tab.${k}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="cat-panel" aria-labelledby={`cat-tab-${tab}`}>
        {tab === "tests" ? <TestsTab /> : tab === "norms" ? <NormsTab /> : <ReleasesTab />}
      </div>
    </>
  );
}

function Filters({ q, setQ, only, setOnly }: { q: string; setQ: (v: string) => void; only: string; setOnly: (v: string) => void }) {
  const t = useTranslations("catalogAdmin");
  return (
    <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:px-6">
      <label className="relative block w-full sm:max-w-md">
        <span className="sr-only">{t("search")}</span>
        <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
        <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} className="ps-9" />
      </label>
      <Select value={only} onChange={(e) => setOnly(e.target.value)} className="w-full sm:w-64" aria-label={t("filter")}>
        <option value="">{t("filterAll")}</option>
        <option value="changed">{t("filterChanged")}</option>
        <option value="pending">{t("filterPending")}</option>
      </Select>
    </div>
  );
}

function useFilter<R extends { status: string; pending: boolean }>(rows: R[] | undefined, text: (r: R) => string) {
  const [q, setQ] = useState("");
  const [only, setOnly] = useState("");
  const query = fold(useDeferredValue(q.trim()));
  const found = useMemo(
    () => (rows ?? []).filter((r) => (!query || query.split(/\s+/).every((w) => fold(text(r)).includes(w)))
      && (only === "changed" ? r.status !== "builtin" : only === "pending" ? r.pending : true)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, query, only],
  );
  return { found, bar: <Filters q={q} setQ={setQ} only={only} setOnly={setOnly} /> };
}

function ListCard({ bar, loading, empty, icon, children }: { bar: ReactNode; loading: boolean; empty: boolean; icon: ReactNode; children: ReactNode }) {
  const t = useTranslations("catalogAdmin");
  return (
    <Card>
      {bar}
      {loading ? <div className="flex flex-col gap-3 p-6">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-10" />)}</div>
        : empty ? <EmptyState icon={icon} title={t("noMatch")} /> : children}
    </Card>
  );
}

const rowLink = "inline-flex min-h-11 items-center font-medium text-primary underline-offset-4 hover:underline";

function TestsTab() {
  const t = useTranslations("catalogAdmin");
  const list = useQuery({ queryKey: ["admin", "catalog", "tests"], queryFn: () => api.catalogAdmin.tests() });
  const { found, bar } = useFilter(list.data?.tests, (r) => `${r.name} ${r.category} ${r.battery ?? ""} ${r.branch ?? ""}`);
  return (
    <ListCard bar={bar} loading={list.isLoading} empty={!found.length} icon={<Library />}>
      <Table>
        <THead><tr><TH>{t("colTest")}</TH><TH className="hidden md:table-cell">{t("colShelf")}</TH><TH>{t("colNorms")}</TH><TH>{t("colStatus")}</TH></tr></THead>
        <TBody>
          {found.map((r) => (
            <TR key={r.name}>
              <TD className="min-w-52"><Link href={testHref(r.name)} className={rowLink}>{r.name}</Link></TD>
              <TD className="hidden text-muted md:table-cell">{[r.category, r.battery, r.branch].filter((x, i, a) => x && a.indexOf(x) === i).join(" › ")}</TD>
              <TD className="tabular text-muted">{r.norms}</TD>
              <TD><span className="flex flex-wrap gap-1.5">
                <StatusBadge status={r.status} />
                {r.closed ? <Badge tone="neutral"><Lock aria-hidden="true" />{t("closed")}</Badge> : null}
                {r.pending ? <PendingBadge /> : null}
              </span></TD>
            </TR>
          ))}
        </TBody>
      </Table>
    </ListCard>
  );
}

function NormsTab() {
  const t = useTranslations("catalogAdmin");
  const list = useQuery({ queryKey: ["admin", "catalog", "norms"], queryFn: () => api.catalogAdmin.norms() });
  const { found, bar } = useFilter(list.data?.norms, (r) => `${r.test} ${r.variable} ${r.source}`);
  return (
    <>
      <p className="mb-4 max-w-3xl text-sm text-muted">{t("normsScope")}</p>
      <ListCard bar={bar} loading={list.isLoading} empty={!found.length} icon={<Ruler />}>
        <Table>
          <THead><tr><TH>{t("colNorm")}</TH><TH>{t("colAges")}</TH><TH className="hidden lg:table-cell">{t("source")}</TH><TH>{t("colStatus")}</TH></tr></THead>
          <TBody>
            {found.map((r) => (
              <TR key={`${r.test}|${r.variable}`}>
                <TD className="min-w-56 py-2">
                  <Link href={normHref(r.test, r.variable)} className={rowLink}>{r.test}</Link>
                  <p className="text-muted">{r.variable}</p>
                </TD>
                <TD className="whitespace-nowrap tabular"><bdi>{r.age_min}–{r.age_max}</bdi></TD>
                <TD className="hidden max-w-md text-muted lg:table-cell"><span className="line-clamp-2">{r.source}</span></TD>
                <TD><span className="flex flex-wrap gap-1.5"><StatusBadge status={r.status} />{r.pending ? <PendingBadge /> : null}</span></TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </ListCard>
    </>
  );
}

function ReleasesTab() {
  const t = useTranslations("catalogAdmin");
  const format = useFormatter();
  const { refresh, onError } = useDraftSaved();
  const [target, setTarget] = useState<CatalogRelease | null>(null);
  const list = useQuery({ queryKey: ["admin", "catalog", "releases"], queryFn: () => api.catalogAdmin.releases() });
  const draft = useQuery({ queryKey: ["admin", "catalog", "draft"], queryFn: () => api.catalogAdmin.draft() });
  const restore = useMutation({
    mutationFn: (id: number) => api.catalogAdmin.restore(id, draft.data!.version),
    onSuccess: async (r) => {
      setTarget(null);
      toast.success(t("restored"), r.kept.length ? { description: t("restoredKept", { tests: r.kept.join(", ") }), duration: 12_000 } : undefined);
      await refresh();
    },
    onError,
  });
  if (list.isLoading || !draft.data) return <Skeleton className="h-72" />;
  return (
    <>
      <p className="mb-4 max-w-3xl text-sm text-muted">{t("releasesHint", { engine: draft.data.engine })}</p>
      <ol className="flex flex-col gap-4">
        {(list.data ?? []).map((r) => (
          <li key={r.id}>
            <Card>
              <CardContent className="flex flex-col gap-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex flex-col gap-1">
                    <h2 className="flex flex-wrap items-center gap-2 text-base font-semibold">
                      <History className="size-4 text-subtle" aria-hidden="true" />
                      {r.id ? t("release", { id: r.id }) : t("releaseBuiltin")}
                      {r.live ? <Badge tone="success"><CircleCheck aria-hidden="true" />{t("live")}</Badge> : null}
                    </h2>
                    {r.published_at ? (
                      <p className="text-sm text-muted">
                        {format.dateTime(new Date(r.published_at), { dateStyle: "long", timeStyle: "short" })}{r.published_by ? ` · ${r.published_by}` : ""}
                      </p>
                    ) : <p className="text-sm text-muted">{t("releaseBuiltinHint")}</p>}
                  </div>
                  {r.live ? null : <Button variant="secondary" size="sm" onClick={() => setTarget(r)}>{t("restore")}</Button>}
                </div>
                {r.note ? <p className="whitespace-pre-line text-sm">{r.note}</p> : null}
                {r.changes.length ? (
                  <details>
                    <summary className="flex min-h-11 cursor-pointer items-center text-sm font-medium text-primary">{t("showChanges", { count: r.changes.length })}</summary>
                    <ChangeList changes={r.changes} />
                  </details>
                ) : null}
              </CardContent>
            </Card>
          </li>
        ))}
      </ol>
      <ConfirmDialog open={!!target} busy={restore.isPending} title={t("restoreTitle")} confirmLabel={t("restore")}
        body={t(draft.data.changes.length ? "restoreBodyPending" : "restoreBody")}
        onConfirm={() => target && restore.mutate(target.id)} onCancel={() => setTarget(null)} />
    </>
  );
}
