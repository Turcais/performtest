"use client";

import type { AdminCatalogProblem, AdminCatalogTest, AdminCatalogTestInput } from "@performetre/api-client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Library, Lock, Plus, Ruler, Trash2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { RichText } from "@/components/catalog/test-detail";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { ConfirmDialog } from "../confirm-dialog";
import { DraftBar } from "./draft-bar";
import { normHref, PendingBadge, ProblemList, problemsOf, StatusBadge, testHref, useDraftSaved } from "./shared";

const QUALITIES = ["max_strength", "power", "strength_endurance", "anaerobic", "aerobic", "speed", "agility", "flexibility",
  "balance_coordination", "anthropometry"] as const;
type Direction = "low" | "high" | "neutral";
type Row = { key: number; name: string; direction: Direction | ""; fixed: boolean; locked: boolean; norm: Direction | null };

export function BackToCatalogAdmin({ tab }: { tab: "tests" | "norms" }) {
  const t = useTranslations("catalogAdmin");
  return (
    <Button variant="ghost" asChild className="-ms-3 mb-3 self-start">
      <Link href={`/admin/catalog?tab=${tab}`}><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("pageTitle")}</Link>
    </Button>
  );
}

export function TestEditorScreen() {
  const t = useTranslations("catalogAdmin");
  const name = useSearchParams().get("name");
  // Odak dönünce sessizce yenilenmez: başka yöneticinin değişikliği yazılmakta olan formu silmesin.
  const test = useQuery({ queryKey: ["admin", "catalog", "test", name], queryFn: () => api.catalogAdmin.test(name!), enabled: !!name, retry: false, refetchOnWindowFocus: false });
  const list = useQuery({ queryKey: ["admin", "catalog", "tests"], queryFn: () => api.catalogAdmin.tests(), enabled: !name, refetchOnWindowFocus: false });
  return (
    <>
      <BackToCatalogAdmin tab="tests" />
      <DraftBar />
      {name ? (
        test.data ? <Editor key={JSON.stringify({ ...test.data, version: 0, usage: 0 })} test={test.data} version={test.data.version} />
          : test.isLoading ? <Skeleton className="h-96" />
          : <Card><EmptyState icon={<Library />} title={t("testNotFound")} /></Card>
      ) : list.data ? <Editor version={list.data.version} shelves={list.data.shelves} /> : <Skeleton className="h-96" />}
    </>
  );
}

const NEW_BATTERY = "+";
type Shelf = { category: string; battery: string | null; branch: string | null };

function Editor({ test, version, shelves = [] }: { test?: AdminCatalogTest; version: number; shelves?: Shelf[] }) {
  const t = useTranslations("catalogAdmin");
  const tq = useTranslations("catalogAdmin.quality");
  const router = useRouter();
  const { refresh, onError } = useDraftSaved();
  const [name, setName] = useState(test?.name ?? "");
  const [shelf, setShelf] = useState("");
  const [category, setCategory] = useState("");
  const [battery, setBattery] = useState("");
  const [protocol, setProtocol] = useState(test?.protocol ?? "");
  const [source, setSource] = useState(test?.source ?? "");
  const [quality, setQuality] = useState<AdminCatalogTestInput["quality"]>(test?.quality ?? "auto");
  const [closed, setClosed] = useState(test?.closed ?? false);
  const [rows, setRows] = useState<Row[]>(() => test
    ? test.variables.map((v, i) => ({ key: i, name: v.name, direction: v.direction ?? "", fixed: v.fixed, locked: v.locked, norm: v.norm_direction }))
    : [{ key: 0, name: "", direction: "", fixed: false, locked: false, norm: null }]);
  const [problems, setProblems] = useState<AdminCatalogProblem[]>([]);
  const [confirmRevert, setConfirmRevert] = useState(false);

  const usable = shelves.filter((s) => s.battery);
  const categories = [...new Set(shelves.map((s) => s.category))];
  const place = shelf === NEW_BATTERY ? { category, battery: battery.trim(), branch: null } : usable[Number(shelf)];
  const setRow = (key: number, patch: Partial<Row>) => setRows((r) => r.map((x) => (x.key === key ? { ...x, ...patch } : x)));

  const save = useMutation({
    mutationFn: () => {
      const named = rows.filter((r) => r.name.trim());
      const body: AdminCatalogTestInput = {
        version, name: name.trim(), protocol, source, quality, closed,
        variables: named.map((r) => r.name.trim()),
        directions: Object.fromEntries(named.filter((r) => r.direction).map((r) => [r.name.trim(), r.direction as Direction])),
      };
      return test ? api.catalogAdmin.saveTest(body)
        : api.catalogAdmin.createTest({ ...body, category: place!.category, battery: place!.battery!, branch: place!.branch });
    },
    onSuccess: async (r) => {
      setProblems([]);
      toast.success(t("savedToDraft"));
      if (!test) router.replace(testHref(r.name));
      await refresh();
    },
    onError: (e) => {
      setProblems(problemsOf(e));
      onError(e);
    },
  });
  const revert = useMutation({
    mutationFn: () => api.catalogAdmin.revertTest(version, test!.name),
    onSuccess: async () => {
      setConfirmRevert(false);
      toast.success(t("savedToDraft"));
      if (test!.status === "new") router.replace("/admin/catalog");
      await refresh();
    },
    onError: (e) => {
      setConfirmRevert(false);
      setProblems(problemsOf(e));
      onError(e);
    },
  });

  const use = test?.usage;
  const removable = test?.status === "new" && !use?.results && !use?.open_drafts;
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="flex flex-col gap-6">
      <PageHeader
        eyebrow={test ? [test.category, test.battery, test.branch].filter(Boolean).join(" › ") : undefined}
        title={test?.name ?? t("newTest")}
        description={test ? <span className="flex flex-wrap items-center gap-1.5 pt-1"><StatusBadge status={test.status} />{test.closed ? <Badge><Lock aria-hidden="true" />{t("closed")}</Badge> : null}{test.pending ? <PendingBadge /> : null}</span> : t("newTestHint")}
        actions={test && test.status !== "builtin" && (test.status === "modified" || removable)
          ? <Button variant="secondary" onClick={() => setConfirmRevert(true)}>{t(test.status === "new" ? "removeTest" : "revert")}</Button> : undefined}
      />
      {use && (use.results || use.open_drafts) ? <Notice tone="info">{t("usage", { results: use.results, athletes: use.athletes, drafts: use.open_drafts })}</Notice> : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-6">
          {test ? null : (
            <Card>
              <CardHeader><CardTitle>{t("identity")}</CardTitle></CardHeader>
              <CardContent className="flex flex-col gap-4">
                <Field label={t("testName")} hint={t("testNameHint")} required><Input value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></Field>
                <Field label={t("shelf")} hint={t("shelfHint")} required>
                  <Select value={shelf} onChange={(e) => setShelf(e.target.value)}>
                    <option value="" disabled>{t("choose")}</option>
                    <option value={NEW_BATTERY}>{t("newBattery")}</option>
                    {categories.map((c) => (
                      <optgroup key={c} label={c}>
                        {usable.map((s, i) => s.category === c ? <option key={i} value={i}>{[s.battery, s.branch].filter(Boolean).join(" › ")}</option> : null)}
                      </optgroup>
                    ))}
                  </Select>
                </Field>
                {shelf === NEW_BATTERY ? (
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label={t("category")} required>
                      <Select value={category} onChange={(e) => setCategory(e.target.value)}>
                        <option value="" disabled>{t("choose")}</option>
                        {categories.map((c) => <option key={c} value={c}>{c}</option>)}
                      </Select>
                    </Field>
                    <Field label={t("batteryName")} required><Input value={battery} maxLength={200} onChange={(e) => setBattery(e.target.value)} /></Field>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader><CardTitle>{t("variables")}</CardTitle><CardDescription>{t("variablesHint")}</CardDescription></CardHeader>
            <CardContent className="flex flex-col gap-4">
              <ul className="flex flex-col gap-3">
                {rows.map((r, i) => (
                  <li key={r.key} className="flex flex-col gap-2 rounded-lg border border-border p-3">
                    <div className="flex items-end gap-2">
                      <Field label={t("variableN", { n: i + 1 })} className="min-w-0 flex-1" hint={r.locked ? t("variableLocked") : undefined}>
                        <Input value={r.name} maxLength={120} disabled={r.fixed || r.locked} placeholder={t("variablePlaceholder")} onChange={(e) => setRow(r.key, { name: e.target.value })} />
                      </Field>
                      {r.fixed || r.locked ? null : (
                        <Button variant="ghost" size="icon" aria-label={t("removeVariable", { name: r.name || i + 1 })} onClick={() => setRows((x) => x.filter((y) => y.key !== r.key))}><Trash2 aria-hidden="true" /></Button>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-3">
                      {r.norm ? <p className="text-sm text-muted">{t("directionFromNorm", { direction: t(`direction.${r.norm}`) })}</p> : (
                        <Select value={r.direction} className="w-full sm:w-72" aria-label={t("directionOf", { name: r.name || i + 1 })} onChange={(e) => setRow(r.key, { direction: e.target.value as Direction | "" })}>
                          <option value="">{t("direction.none")}</option>
                          {(["high", "low", "neutral"] as const).map((d) => <option key={d} value={d}>{t(`direction.${d}`)}</option>)}
                        </Select>
                      )}
                      {test && test.variables.some((v) => v.name === r.name) ? (
                        <Button variant="secondary" size="sm" asChild>
                          <Link href={normHref(test.name, r.name)}><Ruler aria-hidden="true" />{t(r.norm ? "editNorm" : "addNorm")}</Link>
                        </Button>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
              <Button variant="secondary" className="self-start" disabled={rows.length >= 40}
                onClick={() => setRows((r) => [...r, { key: Math.max(-1, ...r.map((x) => x.key)) + 1, name: "", direction: "", fixed: false, locked: false, norm: null }])}>
                <Plus aria-hidden="true" />{t("addVariable")}
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>{t("classification")}</CardTitle></CardHeader>
            <CardContent className="flex flex-col gap-5">
              <Field label={t("qualityLabel")} hint={t("qualityHint")}>
                <Select value={quality} onChange={(e) => setQuality(e.target.value as AdminCatalogTestInput["quality"])}>
                  <option value="auto">{t("qualityAuto", { quality: test?.automatic_quality ? tq(test.automatic_quality) : tq("none") })}</option>
                  <option value="none">{tq("none")}</option>
                  {QUALITIES.map((x) => <option key={x} value={x}>{tq(x)}</option>)}
                </Select>
              </Field>
              {test ? (
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p id="closed-label" className="text-sm font-medium">{t("closeTest")}</p>
                    <p id="closed-hint" className="text-sm text-muted">{t("closeTestHint")}</p>
                  </div>
                  <Switch checked={closed} onCheckedChange={setClosed} aria-labelledby="closed-label" aria-describedby="closed-hint" />
                </div>
              ) : null}
            </CardContent>
          </Card>
        </div>

        <div className="flex min-w-0 flex-col gap-6">
          <Card>
            <CardHeader><CardTitle>{t("content")}</CardTitle><CardDescription>{t("contentHint")}</CardDescription></CardHeader>
            <CardContent className="flex flex-col gap-4">
              <Field label={t("protocol")} hint={t("protocolHint")} required><Textarea rows={14} maxLength={20_000} value={protocol} onChange={(e) => setProtocol(e.target.value)} /></Field>
              <Field label={t("source")} hint={t("sourceHint")} required><Textarea rows={4} maxLength={4_000} value={source} onChange={(e) => setSource(e.target.value)} /></Field>
            </CardContent>
          </Card>
          {protocol.trim() ? (
            <Card>
              <CardHeader><CardTitle>{t("preview")}</CardTitle></CardHeader>
              <CardContent><RichText text={protocol} /></CardContent>
            </Card>
          ) : null}
        </div>
      </div>

      {problems.length ? <Notice tone="danger"><ProblemList problems={problems} /></Notice> : null}
      <div className="sticky bottom-0 -mx-1 flex items-center gap-3 border-t border-border bg-canvas px-1 py-3">
        <Button type="submit" loading={save.isPending} disabled={!test && (!name.trim() || !place?.category || !place.battery)}>{t("saveDraft")}</Button>
        <p className="hidden text-sm text-muted sm:block">{t("saveHint")}</p>
      </div>
      <ConfirmDialog open={confirmRevert} danger busy={revert.isPending} title={t(test?.status === "new" ? "removeTest" : "revert")} confirmLabel={t(test?.status === "new" ? "removeTest" : "revert")}
        body={t(test?.status === "new" ? "removeTestBody" : "revertBody")} onConfirm={() => revert.mutate()} onCancel={() => setConfirmRevert(false)} />
    </form>
  );
}
