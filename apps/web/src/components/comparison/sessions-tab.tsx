"use client";

import type { CompareSessions, CompareSessionsInput } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { Baby, Info } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import type { WorkClub } from "@/components/shell/club-context";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { useNum, useShortDate } from "@/components/results/charts";
import { ExportButtons, Notice, PickList, resolvePick, ResultFrame, ResultTitle, TestVariablePicker, VERDICT_MARK } from "./shared";

/** Oturumlar arası: aynı sporcu için Önce / Sonra / Fark; isteğe bağlı Wilcoxon (değişen ≥ 6). */
export function SessionsTab({ club }: { club: WorkClub }) {
  const t = useTranslations("comparison");
  const ts = useTranslations("comparison.sessions");
  const date = useShortDate();
  const sessions = useQuery({ queryKey: ["sessions", club.id], queryFn: () => api.sessions.list(club.id) });
  const items = useMemo(() => (sessions.data ?? []).map((s) => ({
    id: s.id, label: s.name,
    sub: ts("sessionSub", { date: date(s.held_on), count: s.athlete_count }),
  })), [sessions.data, ts, date]);
  const name = useMemo(() => Object.fromEntries(items.map((i) => [i.id, i.label])), [items]);

  const [before, setBefore] = useState<string[]>([]);
  const [after, setAfter] = useState<string[]>([]);
  const [pick, setPick] = useState({ test: "", variable: "" });
  const [showStats, setShowStats] = useState(false);
  const [submitted, setSubmitted] = useState<CompareSessionsInput | null>(null);

  const overlap = before.filter((s) => after.includes(s));
  const opts = useQuery({
    queryKey: ["cmp-ses-opts", club.id, before, after],
    queryFn: () => api.comparison.sessionsOptions(club.id, { before, after }),
    enabled: before.length > 0 && after.length > 0 && overlap.length === 0,
  });
  const { test, variable } = resolvePick(opts.data?.tests, pick.test, pick.variable);
  const params: CompareSessionsInput = { before, after, test, variable, stats: false };
  const ready = before.length > 0 && after.length > 0 && !overlap.length && !!test && !!variable && !opts.isFetching;
  const stale = submitted != null && JSON.stringify(submitted) !== JSON.stringify(params);
  const result = useQuery({
    queryKey: ["cmp-ses", club.id, submitted],
    queryFn: () => api.comparison.sessions(club.id, submitted!),
    enabled: submitted != null,
  });

  if (sessions.data && !sessions.data.length) return <EmptyState icon={<Info />} title={ts("none")} />;
  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-4 md:grid-cols-2">
        <PickList title={ts("before")} items={items} selected={before} onChange={setBefore} />
        <PickList title={ts("after")} items={items} selected={after} onChange={setAfter} />
      </div>
      {overlap.length ? (
        <Notice icon={<Info />}>{ts("same", { names: overlap.map((s) => name[s]).join(t("listSeparator")) })}</Notice>
      ) : null}
      <TestVariablePicker label={ts("testLabel")} tests={opts.data?.tests ?? []} test={test} variable={variable}
        onChange={(te, va) => setPick({ test: te, variable: va })} />
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input type="checkbox" className="size-5 accent-[var(--pf-primary)]" checked={showStats}
          onChange={(e) => setShowStats(e.target.checked)} />
        <span>{ts("stats")}<span className="block text-xs text-muted">{ts("statsHint", { n: 6 })}</span></span>
      </label>
      <div>
        <Button type="button" disabled={!ready} onClick={() => setSubmitted(params)}>{t("compare")}</Button>
        {!ready && !opts.isFetching ? <p className="mt-2 text-sm text-muted">{ts("needBoth")}</p> : null}
      </div>
      <ResultFrame pending={submitted ? null : ts("pending")} stale={stale} loading={result.isLoading}>
        {result.data && submitted ? (
          <SessionsResult r={result.data} showStats={showStats}
            run={(format, lang) => api.comparison.sessionsExport(club.id, { ...submitted, stats: showStats }, format, lang)} />
        ) : null}
      </ResultFrame>
    </div>
  );
}

function SessionsResult({ r, showStats, run }: {
  r: CompareSessions; showStats: boolean; run: Parameters<typeof ExportButtons>[0]["run"];
}) {
  const ts = useTranslations("comparison.sessions");
  const num = useNum();
  const f = useFormatter();
  const p3 = (v: number) => f.number(v, { minimumFractionDigits: 3, maximumFractionDigits: 3 }); // eski p_metni: 3 basamak
  const c = useCatalogText();
  const u = c.suffix(r.unit);
  const sign = (v: number | null | undefined) => (v == null ? "—" : `${v > 0 ? "+" : ""}${num(v)}`);
  const verdict = (v: CompareSessions["rows"][number]["verdict"]) => `${VERDICT_MARK[v]} ${ts(`verdict.${v}`)}`;
  const s = r.stats;
  const max = Math.max(0.01, ...r.rows.map((x) => Math.abs(x.diff ?? 0)));
  return (
    <>
      <ResultTitle test={r.test} variable={r.variable} unit={r.unit} />
      {r.young ? <Notice icon={<Baby />}>{ts("young")}</Notice> : null}
      {!r.rows.length ? <p className="text-muted">{ts("empty")}</p> : (
        <>
          <Table>
            <THead>
              <tr>
                <TH>{ts("col.athlete")}</TH><TH>{ts("col.age")}</TH><TH className="text-end">{ts("col.before")}</TH>
                <TH className="text-end">{ts("col.after")}</TH><TH className="text-end">{ts("col.diff")}</TH>
                <TH>{ts("col.direction")}</TH>
              </tr>
            </THead>
            <TBody>
              {r.rows.map((x) => (
                <TR key={x.athlete_id}>
                  <TD>{x.name}</TD>
                  <TD className="tabular">{x.age != null ? Math.round(x.age) : "—"}</TD>
                  <TD className="text-end tabular">{num(x.before)}</TD>
                  <TD className="text-end tabular">{num(x.after)}</TD>
                  <TD className="text-end tabular">{sign(x.diff)}</TD>
                  <TD className="whitespace-nowrap">{verdict(x.verdict)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
          {/* Fark çubukları: sıfırın iki yanı; her satırda yön sözcükle ve fark sayıyla yazılı */}
          <figure className="m-0 flex flex-col gap-1.5" aria-label={ts("chartLabel", { test: c.name(r.test), variable: c.name(r.variable) })}>
            {r.rows.map((x) => {
              const d = x.diff ?? 0;
              const w = (Math.abs(d) / max) * 50;
              const good = x.verdict === "better";
              return (
                <div key={x.athlete_id} className="grid grid-cols-[minmax(6rem,11rem)_1fr_auto] items-center gap-3 text-sm">
                  <span className="truncate">{x.name}</span>
                  <span className="relative block h-4 rounded bg-sunken" style={{ direction: "ltr" }} aria-hidden="true">
                    <span className="absolute -inset-y-1 left-1/2 border-s-2 border-border-strong" />
                    <span className={cn("absolute inset-y-0 rounded", good ? "bg-chart-1" : "bg-chart-2")}
                      style={d >= 0 ? { left: "50%", width: `${Math.max(0.8, w)}%` } : { left: `${50 - w}%`, width: `${Math.max(0.8, w)}%` }} />
                  </span>
                  <span className="whitespace-nowrap tabular">{verdict(x.verdict)} ({sign(x.diff)})</span>
                </div>
              );
            })}
            <figcaption className="text-sm text-muted">{ts("chartCaption")}</figcaption>
          </figure>
          <p className="text-sm">{ts("meanDiff", { diff: `${sign(r.mean_diff)}${u}`, n: r.n })}</p>
          {showStats ? (
            s.insufficient ? (
              <p className="text-sm text-muted">{ts("insufficient", { k: s.n, min: s.min_n })}</p>
            ) : (
              <div className="flex flex-col gap-1 text-sm">
                <p>{ts.rich("wilcoxon", {
                  b: (c) => <b>{c}</b>, method: ts(`method.${s.method!}`), n: s.n, w: num(s.w),
                  p: s.p != null && s.p < 0.001 ? ts("pBelow", { limit: p3(0.001) }) : ts("pEquals", { p: p3(s.p ?? 1) }),
                  r: num(s.r), effect: ts(`effect.${s.effect!}`),
                })}</p>
                <p className="text-muted">{ts("statsNote")}</p>
              </div>
            )
          ) : null}
        </>
      )}
      <ExportButtons run={run} />
    </>
  );
}
