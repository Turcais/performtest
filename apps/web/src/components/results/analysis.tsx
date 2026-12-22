"use client";

import type { NormRow, ResultsOverview } from "@performetre/api-client";
import { Compass, LineChart, ListTree, Ruler, Table2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { MeasurementsCard } from "@/components/athletes/athlete-detail";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { cn } from "@/lib/cn";
import { DevelopmentChart, usePairLabel, useChangeText, useNum, useShortDate } from "./charts";

const TABS = ["trend", "norms", "zprofile", "branch", "records"] as const;
type Tab = (typeof TABS)[number];
const ICON: Record<Tab, React.ReactNode> = {
  trend: <LineChart />, norms: <Ruler />, zprofile: <ListTree />, branch: <Compass />, records: <Table2 />,
};

/** Ayrıntılı analiz (eski 7 sekme; "Sporcu karşılaştırma" Karşılaştırma ekranında, Excel indirme Kayıtlarda). */
export function AnalysisTabs({ overview, athleteId }: { overview: ResultsOverview; athleteId: string }) {
  const t = useTranslations("results.analysis");
  const [tab, setTab] = useState<Tab>("trend");
  return (
    <section aria-labelledby="analysis-title" className="flex min-w-0 flex-col gap-4">
      <h2 id="analysis-title" className="text-lg font-semibold">{t("title")}</h2>
      <div className="-mx-1 min-w-0 overflow-x-auto px-1 pb-1">
        <div className="inline-flex rounded-lg border border-border bg-sunken p-1" role="tablist" aria-label={t("title")}>
          {TABS.map((k) => (
            <button key={k} type="button" role="tab" id={`tab-${k}`} aria-controls={`panel-${k}`} aria-selected={tab === k}
              onClick={() => setTab(k)}
              className={cn("flex min-h-11 items-center gap-2 whitespace-nowrap rounded-md px-4 text-sm [&>svg]:size-4",
                tab === k ? "bg-surface font-semibold shadow-xs" : "text-muted hover:text-fg")}>
              <span aria-hidden="true" className="[&>svg]:size-4">{ICON[k]}</span>{t(`tab.${k}`)}
            </button>
          ))}
        </div>
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "trend" ? <Trend overview={overview} /> : null}
        {tab === "norms" ? <Norms rows={overview.analysis.norms} /> : null}
        {tab === "zprofile" ? <ZProfile overview={overview} /> : null}
        {tab === "branch" ? <BranchDetail overview={overview} /> : null}
        {tab === "records" ? <MeasurementsCard athleteId={athleteId} /> : null}
      </div>
    </section>
  );
}

function Trend({ overview }: { overview: ResultsOverview }) {
  const label = usePairLabel();
  const t = useTranslations("results");
  const change = useChangeText();
  if (!overview.pairs.length) return <Card><EmptyState title={t("cards.development.empty")} /></Card>;
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {overview.pairs.map((p, i) => {
        const c = change(p);
        return (
          <Card key={i}>
            <CardHeader><CardTitle className="text-sm">{label(p)}</CardTitle></CardHeader>
            <CardContent className="flex flex-col gap-2">
              {c ? <p className="text-sm font-semibold"><span aria-hidden="true">{c.arrow} </span>{c.text}</p> : null}
              {p.measurements.length >= 2 ? <DevelopmentChart pair={p} /> : null}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}

/** Norm düzeyi (1–6): sözcük + simge; renk yalnız destek. */
const LEVEL_MARK: Record<number, string> = { 1: "▼▼", 2: "▼", 3: "−", 4: "+", 5: "▲", 6: "▲▲" };
const LEVEL_TONE = (l: number) => (l <= 2 ? "text-norm-below" : l <= 4 ? "text-norm-within" : "text-norm-above");

function Norms({ rows }: { rows: NormRow[] }) {
  const cat = useCatalogText();
  const t = useTranslations("results.analysis.norms");
  const num = useNum();
  const date = useShortDate();
  if (!rows.length) return <Card><EmptyState title={t("empty")} /></Card>;
  return (
    <Card>
      <Table>
        <THead>
          <tr>
            <TH>{t("test")}</TH><TH>{t("value")}</TH><TH className="hidden md:table-cell">{t("date")}</TH>
            <TH>{t("percentile")}</TH><TH>{t("level")}</TH><TH>{t("z")}</TH>
          </tr>
        </THead>
        <TBody>
          {rows.map((r, i) => (
            <TR key={i}>
              <TD>
                <div className="font-medium">{cat.name(r.test)}</div>
                <div className="text-sm text-muted">{cat.name(r.variable)}</div>
                {r.note_tr ? <div className="text-sm text-subtle" lang="tr">{r.note_tr}</div> : null}
              </TD>
              <TD className="tabular">{num(r.value)}</TD>
              <TD className="hidden whitespace-nowrap tabular md:table-cell">
                {date(r.date)}{r.norm_age != null ? <div className="text-sm text-muted">{t("normAge", { age: r.norm_age })}</div> : null}
              </TD>
              <TD className="tabular">{r.percentile != null ? `P${num(r.percentile, 0)}` : "—"}</TD>
              <TD>
                {r.level != null ? (
                  <span className="whitespace-nowrap">
                    <span aria-hidden="true" className={cn("me-1 font-semibold", LEVEL_TONE(r.level))}>{LEVEL_MARK[r.level]}</span>
                    {t(`levelName.${r.level as 1}`)}
                  </span>
                ) : "—"}
                {r.kind === "descriptive" ? <div className="text-sm text-muted">{t("descriptive")}</div> : null}
              </TD>
              <TD className="tabular">{num(r.z)}</TD>
            </TR>
          ))}
        </TBody>
      </Table>
      <p className="px-5 py-3 text-sm text-muted">{t("footnote")}</p>
    </Card>
  );
}

/** Z profili: yalnız performans satırları; çubuk 0'dan sağa/sola (±3'te kırpılır), sayı her zaman yazılı. */
function ZProfile({ overview }: { overview: ResultsOverview }) {
  const cat = useCatalogText();
  const t = useTranslations("results.analysis.zprofile");
  const num = useNum();
  const rows = overview.analysis.norms.filter((r) => r.kind === "performance" && r.z != null);
  const comps = overview.analysis.composites;
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader><CardTitle className="text-base">{t("title")}</CardTitle></CardHeader>
        <CardContent>
          {rows.length ? (
            <ul className="flex flex-col gap-2" role="list">
              {rows.map((r, i) => {
                const z = Math.max(-3, Math.min(3, r.z ?? 0));
                const w = (Math.abs(z) / 3) * 50;
                return (
                  <li key={i} className="grid grid-cols-[minmax(8rem,1.2fr)_2fr_4rem] items-center gap-3 text-sm"
                    aria-label={t("barLabel", { test: `${cat.name(r.test)} › ${cat.name(r.variable)}`, z: num(r.z) })}>
                    <span aria-hidden="true" className="truncate" title={`${cat.name(r.test)} › ${cat.name(r.variable)}`}>{cat.name(r.test)}</span>
                    <span aria-hidden="true" dir="ltr" className="relative block h-3.5 rounded-full bg-sunken">
                      <span className="absolute inset-y-0 start-1/2 w-px bg-border-strong" />
                      <span className={cn("absolute inset-y-0 rounded-full", z >= 0 ? "bg-norm-above" : "bg-norm-below")}
                        style={z >= 0 ? { left: "50%", width: `${w}%` } : { right: "50%", width: `${w}%` }} />
                    </span>
                    <b aria-hidden="true" className="tabular text-end">{z >= 0 ? "+" : ""}{num(r.z)}</b>
                  </li>
                );
              })}
            </ul>
          ) : <p className="text-sm text-muted">{t("empty")}</p>}
          <p className="mt-3 text-sm text-muted">{t("note")}</p>
        </CardContent>
      </Card>
      {comps.length ? (
        <Card>
          <CardHeader><CardTitle className="text-base">{t("composites")}</CardTitle></CardHeader>
          <CardContent className="flex flex-col gap-3">
            {comps.map((c) => (
              <div key={c.name} className="text-sm">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-medium">{cat.name(c.name)}</span>
                  <b className="tabular">{c.value != null ? num(c.value) : "—"}</b>
                </div>
                {c.missing.length ? <p className="text-muted">{t("missing", { tests: c.missing.map(cat.name).join(", ") })}</p> : null}
                {c.notes_tr.map((n, i) => <p key={i} lang="tr" className="text-muted">{n}</p>)}
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
      {overview.analysis.limits_tr.length ? (
        <Card>
          <CardHeader><CardTitle className="text-base">{t("limits")}</CardTitle></CardHeader>
          <CardContent>
            <ul className="flex list-disc flex-col gap-1 ps-5 text-sm" role="list">
              {overview.analysis.limits_tr.map(([test, note], i) => <li key={i}><b>{cat.name(test)}</b>: <span lang="tr">{note}</span></li>)}
            </ul>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

function BranchDetail({ overview }: { overview: ResultsOverview }) {
  const t = useTranslations("results");
  const num = useNum();
  const b = overview.branch;
  const interest = overview.analysis.interest;
  const group = (g: string) => t(`sportGroup.${g as "ball"}`);
  const groups = (gs: string[]) => (gs.length ? gs.map(group).join(t("listSeparator")) : "—");
  const inWindow = new Set(b.window ?? []);
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader><CardTitle className="text-base">{t("analysis.branch.title")}</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm">
          {b.distances?.length ? (
            <>
              <Table>
                <THead><tr><TH>{t("analysis.branch.group")}</TH><TH>{t("analysis.branch.distance")}</TH><TH>{t("analysis.branch.inWindow")}</TH></tr></THead>
                <TBody>
                  {b.distances.map((d) => (
                    <TR key={d.group}>
                      <TD>{group(d.group)}</TD>
                      <TD className="tabular">{num(d.distance, 2)}</TD>
                      <TD>{b.status === "ok" && inWindow.has(d.group) ? <b>✓ {t("analysis.branch.near")}</b> : "—"}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
              <p>{t("cards.branch.spread", { spread: num(b.spread, 2), threshold: num(b.threshold, 2) })}</p>
              {b.status === "indistinguishable" ? <p className="font-semibold">{t("cards.branch.indistinguishable")}</p> : null}
              <p className="text-muted">{t("analysis.branch.method", { n: b.variables_used ?? 0 })}</p>
            </>
          ) : (
            <p>{b.status === "too_few_qualities"
              ? t("cards.branch.tooFew", { required: b.required_qualities, count: b.covered.length })
              : b.reason ? t(`cards.branch.reason.${b.reason}`, b.reason_args ?? {}) : t("cards.branch.unavailable")}</p>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle className="text-base">{t("analysis.interest.title")}</CardTitle></CardHeader>
        <CardContent className="text-sm">
          {interest ? (
            <dl className="grid gap-3 sm:grid-cols-3">
              <div><dt className="text-muted">{t("analysis.interest.likes")}</dt><dd className="font-medium">{groups(interest.likes)}</dd></div>
              <div><dt className="text-muted">{t("analysis.interest.physical")}</dt>
                <dd className="font-medium">{interest.physical_indistinguishable ? t("analysis.interest.indistinguishable") : groups(interest.physical)}</dd></div>
              <div><dt className="text-muted">{t("analysis.interest.both")}</dt><dd className="font-medium">{groups(interest.both)}</dd></div>
            </dl>
          ) : <p className="text-muted">{t("analysis.interest.none")}</p>}
          <p className="mt-3 text-muted">{t("cards.branch.windowNote")}</p>
        </CardContent>
      </Card>
    </div>
  );
}
