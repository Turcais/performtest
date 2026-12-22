"use client";

import type { AdminCatalogProblem, AdminNorm, AdminNormInput, NormBandRow } from "@performetre/api-client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Download, Ruler, Upload } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useFormatter, useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { fileToBase64 } from "@/lib/file-base64";
import { saveFile } from "@/lib/save-file";
import { ConfirmDialog } from "../confirm-dialog";
import { DraftBar } from "./draft-bar";
import { PendingBadge, ProblemList, problemsOf, StatusBadge, testHref, useDraftSaved } from "./shared";
import { BackToCatalogAdmin } from "./test-editor";

export function NormEditorScreen() {
  const t = useTranslations("catalogAdmin");
  const params = useSearchParams();
  const test = params.get("test") ?? "";
  const variable = params.get("variable") ?? "";
  const norm = useQuery({
    queryKey: ["admin", "catalog", "norm", test, variable], queryFn: () => api.catalogAdmin.norm(test, variable),
    enabled: !!test && !!variable, retry: false, refetchOnWindowFocus: false,
  });
  return (
    <>
      <BackToCatalogAdmin tab="norms" />
      <DraftBar />
      {norm.data ? <Editor key={JSON.stringify({ ...norm.data, version: 0, impact: 0 })} norm={norm.data} />
        : norm.isLoading ? <Skeleton className="h-96" />
        : <Card><EmptyState icon={<Ruler />} title={t("testNotFound")} /></Card>}
    </>
  );
}

function Editor({ norm }: { norm: AdminNorm }) {
  const t = useTranslations("catalogAdmin");
  const { refresh, onError } = useDraftSaved();
  const [unit, setUnit] = useState(norm.unit);
  const [direction, setDirection] = useState(norm.direction);
  const [n, setN] = useState(norm.n);
  const [source, setSource] = useState(norm.source);
  const [uploaded, setUploaded] = useState<NormBandRow[] | null>(null);
  const [problems, setProblems] = useState<AdminCatalogProblem[]>([]);
  const [confirm, setConfirm] = useState<"remove" | "revert" | null>(null);
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const rows = uploaded ?? norm.rows;
  const removed = norm.status === "removed";
  const { version, test, variable } = norm;

  const done = async () => {
    setConfirm(null);
    setProblems([]);
    toast.success(t("savedToDraft"));
    await refresh();
  };
  const failed = (e: unknown) => {
    setConfirm(null);
    setProblems(problemsOf(e));
    onError(e);
  };
  const save = useMutation({ mutationFn: (body: AdminNormInput) => api.catalogAdmin.saveNorm(body), onSuccess: done, onError: failed });
  const revert = useMutation({ mutationFn: () => api.catalogAdmin.revertNorm(version, test, variable), onSuccess: done, onError: failed });

  async function pick(f: File | undefined) {
    if (!f) return;
    setBusy(true);
    try {
      const r = await api.catalogAdmin.parseNorm(f.name, await fileToBase64(f));
      setProblems(r.problems);
      setUploaded(r.problems.length ? null : r.rows);
      if (!r.problems.length) toast.success(t("tableRead", { count: r.rows.length }));
    } catch (e) {
      failed(e);
    } finally {
      setBusy(false);
      if (file.current) file.current.value = "";
    }
  }
  async function download() {
    try {
      saveFile(await api.catalogAdmin.normTable(test, variable));
    } catch (e) {
      onError(e);
    }
  }

  return (
    <form className="flex flex-col gap-6" onSubmit={(e) => { e.preventDefault(); save.mutate({ version, test, variable, unit, direction, n, source, rows: uploaded, removed: false }); }}>
      <PageHeader
        eyebrow={<Link href={testHref(test)} className="underline-offset-4 hover:underline">{test}</Link>}
        title={variable}
        description={<span className="flex flex-wrap items-center gap-1.5 pt-1">{norm.exists ? <StatusBadge status={norm.status} /> : null}{norm.pending ? <PendingBadge /> : null}</span>}
        actions={<>
          {norm.status !== "builtin" && norm.exists && norm.status !== "new" ? <Button variant="secondary" onClick={() => setConfirm("revert")}>{t("revert")}</Button> : null}
          {norm.exists && !removed ? <Button variant="secondary" onClick={() => setConfirm("remove")}>{t("removeNorm")}</Button> : null}
        </>}
      />
      {norm.impact.results ? <Notice tone="info">{t("impact", { results: norm.impact.results, athletes: norm.impact.athletes })} {t("impactHint")}</Notice> : null}
      {removed ? <Notice tone="warning">{t("normRemovedNotice")}</Notice> : null}

      <Card>
        <CardHeader><CardTitle>{t("normMeta")}</CardTitle><CardDescription>{t("normMetaHint")}</CardDescription></CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label={t("unit")}><Input value={unit} maxLength={30} disabled={removed} onChange={(e) => setUnit(e.target.value)} /></Field>
            <Field label={t("directionLabel")}>
              <Select value={direction} disabled={removed} onChange={(e) => setDirection(e.target.value as AdminNorm["direction"])}>
                {(["high", "low", "neutral"] as const).map((d) => <option key={d} value={d}>{t(`direction.${d}`)}</option>)}
              </Select>
            </Field>
            <Field label={t("sample")} hint={t("sampleHint")} required><Input value={n} maxLength={200} disabled={removed} onChange={(e) => setN(e.target.value)} /></Field>
          </div>
          <Field label={t("source")} hint={t("normSourceHint")} required><Textarea rows={3} maxLength={4_000} value={source} disabled={removed} onChange={(e) => setSource(e.target.value)} /></Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("table")}</CardTitle>
          <CardDescription>{t(norm.quarters ? "tableQuarters" : "tableHint")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={download}><Download aria-hidden="true" />{t(norm.rows.length ? "downloadTable" : "downloadTemplate")}</Button>
            {norm.quarters || removed ? null : (
              <>
                <input ref={file} type="file" accept=".csv,.txt,.xlsx" className="sr-only" tabIndex={-1} aria-label={t("uploadTable")} onChange={(e) => void pick(e.target.files?.[0])} />
                <Button variant="secondary" loading={busy} onClick={() => file.current?.click()}>{busy ? null : <Upload aria-hidden="true" />}{t("uploadTable")}</Button>
              </>
            )}
          </div>
          {problems.length ? <Notice tone="danger"><p className="font-medium">{t("errorsTitle")}</p><ProblemList problems={problems} /></Notice> : null}
          {uploaded ? <Notice tone="warning">{t("uploadPreview")}</Notice> : null}
          {rows.length ? <BandTable rows={rows} live={norm.live_rows} /> : <p className="text-sm text-muted">{t("noTable")}</p>}
        </CardContent>
      </Card>

      {removed ? null : (
        <div className="sticky bottom-0 -mx-1 flex items-center gap-3 border-t border-border bg-canvas px-1 py-3">
          <Button type="submit" loading={save.isPending} disabled={!rows.length}>{t("saveDraft")}</Button>
          {uploaded ? <Button variant="secondary" onClick={() => setUploaded(null)}>{t("dropUpload")}</Button> : null}
          <p className="hidden text-sm text-muted sm:block">{t("saveHint")}</p>
        </div>
      )}
      <ConfirmDialog open={!!confirm} danger={confirm === "remove"} busy={save.isPending || revert.isPending}
        title={t(confirm === "remove" ? "removeNorm" : "revert")} confirmLabel={t(confirm === "remove" ? "removeNorm" : "revert")}
        body={t(confirm === "remove" ? "removeNormBody" : "revertBody")} onCancel={() => setConfirm(null)}
        onConfirm={() => confirm === "remove" ? save.mutate({ version, test, variable, unit, direction, n, source, rows: null, removed: true }) : revert.mutate()} />
    </form>
  );
}

/** Yüzdelik tablosu; yayındakinden farklı hücre kalın + "●" + eski değer (yalnız renkle değil). */
function BandTable({ rows, live }: { rows: NormBandRow[]; live: NormBandRow[] }) {
  const t = useTranslations("catalogAdmin");
  const format = useFormatter();
  const columns = [...new Set(rows.flatMap((r) => Object.keys(r.bands)))].sort((a, b) => Number(a.slice(1)) - Number(b.slice(1)));
  const before = new Map(live.map((r) => [`${r.age}|${r.sex}`, r.bands]));
  const now = new Set(rows.map((r) => `${r.age}|${r.sex}`));
  const num = (v: number) => format.number(v, { maximumFractionDigits: 4 });
  const compare = live.length > 0;
  let changed = 0;
  const cells = rows.map((r) => columns.map((c) => {
    const old = before.get(`${r.age}|${r.sex}`)?.[c];
    const diff = compare && old !== r.bands[c];
    if (diff) changed += 1;
    return { value: r.bands[c], old, diff };
  }));
  const gone = live.filter((r) => !now.has(`${r.age}|${r.sex}`)).length;
  return (
    <div className="flex flex-col gap-2">
      {changed || gone ? <p className="text-sm text-muted">{t("changedCells", { count: changed, gone })}</p> : null}
      <div className="max-h-[32rem] overflow-auto rounded-lg border border-border">
        <Table>
          <THead><tr><TH>{t("age")}</TH><TH>{t("sex")}</TH>{columns.map((c) => <TH key={c}>{c}</TH>)}</tr></THead>
          <TBody>
            {rows.map((r, i) => (
              <TR key={`${r.age}|${r.sex}`}>
                <TD className="h-11 tabular">{r.age}</TD>
                <TD className="h-11 whitespace-nowrap">{t(`sexes.${r.sex}`)}</TD>
                {cells[i]!.map((c, j) => (
                  <TD key={j} className="h-11 whitespace-nowrap tabular">
                    {c.value === undefined ? "—" : c.diff
                      ? <span className="font-semibold text-warning"><span aria-hidden="true">● </span>{num(c.value)}<span className="ms-1 font-normal text-muted">{c.old === undefined ? t("cellNew") : t("cellWas", { value: num(c.old) })}</span></span>
                      : num(c.value)}
                  </TD>
                ))}
              </TR>
            ))}
          </TBody>
        </Table>
      </div>
    </div>
  );
}
