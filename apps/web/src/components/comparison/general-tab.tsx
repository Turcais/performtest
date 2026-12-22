"use client";

import type { CompareAthletes, CompareAthletesInput } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { Baby, Info, TriangleAlert } from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import type { WorkClub } from "@/components/shell/club-context";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { fullName } from "@/components/work/common";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { useNum, useShortDate } from "@/components/results/charts";
import { ExportButtons, Notice, PickList, resolvePick, ResultFrame, ResultTitle, TestVariablePicker } from "./shared";

/** Genel (eski "Sporcular arası"): Grup A / B, oturum süzgeci, ortak testler, sporcu başına son ölçüm. */
export function GeneralTab({ club }: { club: WorkClub }) {
  const t = useTranslations("comparison");
  const tg = useTranslations("comparison.general");
  const athletes = useQuery({ queryKey: ["athletes", club.id, "all"], queryFn: () => api.athletes.list(club.id, { limit: 500 }) });
  const sessions = useQuery({ queryKey: ["sessions", club.id], queryFn: () => api.sessions.list(club.id) });
  const items = useMemo(() => (athletes.data?.items ?? [])
    .map((a) => ({ id: a.id, label: fullName(a) }))
    .sort((x, y) => x.label.localeCompare(y.label)), [athletes.data]);
  const label = useMemo(() => Object.fromEntries(items.map((i) => [i.id, i.label])), [items]);

  const [a, setA] = useState<string[]>([]);
  const [b, setB] = useState<string[]>([]);
  const [sess, setSess] = useState<string[]>([]);
  const [pick, setPick] = useState({ test: "", variable: "" });
  const [z, setZ] = useState(false);
  const [submitted, setSubmitted] = useState<CompareAthletesInput | null>(null);

  const selection = { group_a: a, group_b: b, session_ids: sess };
  const opts = useQuery({
    queryKey: ["cmp-ath-opts", club.id, selection],
    queryFn: () => api.comparison.athletesOptions(club.id, selection),
    enabled: a.length + b.length > 0,
  });
  const { test, variable } = resolvePick(opts.data?.tests, pick.test, pick.variable);
  const mixed = opts.data?.mixed ?? false;
  const params: CompareAthletesInput = { ...selection, test, variable, z: mixed && z };
  const ready = a.length > 0 && !!test && !!variable && !opts.isFetching;
  const stale = submitted != null && JSON.stringify(submitted) !== JSON.stringify(params);
  const result = useQuery({
    queryKey: ["cmp-ath", club.id, submitted],
    queryFn: () => api.comparison.athletes(club.id, submitted!),
    enabled: submitted != null,
  });
  const both = (opts.data?.both_groups ?? []).map((id) => label[id] ?? "").filter(Boolean);
  const sessionList = sessions.data ?? [];

  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-4 md:grid-cols-2">
        <PickList title={tg("groupA")} items={items} selected={a} onChange={setA} />
        <PickList title={tg("groupB")} hint={tg("groupBHint")} items={items} selected={b} onChange={setB} />
      </div>
      {both.length ? <Notice icon={<Info />}>{tg("inBoth", { names: both.join(t("listSeparator")) })}</Notice> : null}

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{tg("sessions")}</legend>
        <div className="flex flex-wrap gap-2">
          <Chip checked={sess.length === 0} onChange={() => setSess([])}>{tg("allSessions")}</Chip>
          {sessionList.map((s) => (
            <Chip key={s.id} checked={sess.includes(s.id)}
              onChange={(on) => setSess(on ? [...sess, s.id] : sess.filter((x) => x !== s.id))}>
              {s.name}
            </Chip>
          ))}
        </div>
      </fieldset>

      <TestVariablePicker label={tg("testLabel")} tests={opts.data?.tests ?? []} test={test} variable={variable}
        onChange={(te, va) => setPick({ test: te, variable: va })} />
      {a.length + b.length > 0 && opts.data && !opts.data.tests.length ? (
        <p className="text-sm text-muted">{tg("noCommonTest")}</p>
      ) : null}
      {mixed ? (
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <Switch checked={z} onCheckedChange={setZ} />
          <span>{tg("z")}<span className="block text-xs text-muted">{tg("zHint")}</span></span>
        </label>
      ) : null}
      <div>
        <Button type="button" disabled={!ready} onClick={() => setSubmitted(params)}>{t("compare")}</Button>
        {!ready && !opts.isFetching ? <p className="mt-2 text-sm text-muted">{tg("needA")}</p> : null}
      </div>

      <ResultFrame pending={submitted ? null : tg("pending")} stale={stale} loading={result.isLoading}>
        {result.data && submitted ? (
          <GeneralResult r={result.data} label={label}
            run={(format, lang) => api.comparison.athletesExport(club.id, submitted, format, lang)} />
        ) : null}
      </ResultFrame>
    </div>
  );
}

function Chip({ checked, onChange, children }: { checked: boolean; onChange: (on: boolean) => void; children: React.ReactNode }) {
  return (
    <label className={cn("flex min-h-11 cursor-pointer items-center gap-2 rounded-full border px-3 text-sm",
      checked ? "border-primary bg-primary-soft text-on-primary-soft font-medium" : "border-border hover:bg-sunken")}>
      <input type="checkbox" className="size-4 accent-[var(--pf-primary)]" checked={checked}
        onChange={(e) => onChange(e.target.checked)} />
      {children}
    </label>
  );
}

function GeneralResult({ r, label, run }: {
  r: CompareAthletes; label: Record<string, string>; run: Parameters<typeof ExportButtons>[0]["run"];
}) {
  const t = useTranslations("comparison");
  const tg = useTranslations("comparison.general");
  const ta = useTranslations("athletes");
  const num = useNum();
  const date = useShortDate();
  const c = useCatalogText();
  const u = c.suffix(r.unit);
  const groups = (["A", "B"] as const).filter((g) => r.summary[g]);
  const noPct = groups.some((g) => (r.summary[g]?.n ?? 0) > 0 && r.summary[g]?.p25 == null);
  return (
    <>
      <ResultTitle test={r.test} variable={r.variable} unit={r.unit} />
      {r.mixed ? <Notice icon={<TriangleAlert />}>{tg("mixed")}{r.z_shown ? "" : ` ${tg("mixedZHint")}`}</Notice> : null}
      {r.young ? <Notice icon={<Baby />}>{tg("young")}</Notice> : null}
      {r.unmeasured.length ? (
        <p className="text-sm text-muted">
          {tg("unmeasured", { names: r.unmeasured.map((i) => label[i] ?? "").join(t("listSeparator")) })}
        </p>
      ) : null}
      {!r.rows.length ? <p className="text-muted">{tg("empty")}</p> : (
        <>
          <Table>
            <THead>
              <tr>
                <TH>{tg("col.group")}</TH><TH>{tg("col.athlete")}</TH><TH>{tg("col.age")}</TH><TH>{tg("col.sex")}</TH>
                <TH>{tg("col.measuredOn")}</TH><TH className="text-end">{tg("col.value")}</TH>
                {r.z_shown ? <TH className="text-end">{tg("col.z")}</TH> : null}
              </tr>
            </THead>
            <TBody>
              {r.rows.map((x, i) => (
                <TR key={`${x.group}-${x.athlete_id}-${i}`}>
                  <TD className="font-semibold">{x.group}</TD>
                  <TD>{x.name}</TD>
                  <TD className="tabular">{x.age != null ? Math.round(x.age) : "—"}</TD>
                  <TD>{x.sex ? ta(`sexValue.${x.sex}`) : "—"}</TD>
                  <TD className="whitespace-nowrap">{date(x.measured_on)}</TD>
                  <TD className="text-end tabular">{num(x.value)}{u}</TD>
                  {r.z_shown ? <TD className="text-end tabular">{num(x.z)}</TD> : null}
                </TR>
              ))}
            </TBody>
          </Table>
          <ul className="flex flex-col gap-1 text-sm">
            {groups.map((g) => {
              const s = r.summary[g]!;
              return (
                <li key={g}>
                  {s.n ? (
                    <>
                      <b>{tg("groupLabel", { group: g })}</b>{" · "}
                      {tg("summary", { n: s.n, mean: `${num(s.mean)}${u}`, min: num(s.min), max: `${num(s.max)}${u}` })}
                      {s.p25 != null ? ` · ${tg("quartiles", { p25: num(s.p25), p75: num(s.p75) })}` : ""}
                    </>
                  ) : tg("noMeasurement", { group: tg("groupLabel", { group: g }) })}
                </li>
              );
            })}
          </ul>
          {noPct ? <p className="text-sm text-muted">{tg("noPercentile")}</p> : null}
          <GroupBars r={r} />
          <p className="text-sm text-muted">{tg("chartCaption")}{r.ranked ? ` ${tg("rankedNote")}` : ""}</p>
        </>
      )}
      <ExportButtons run={run} />
    </>
  );
}

/**
 * Çubuk grafik (eski plotly çubukları): her satırda grup harfi + ad + değer yazılı; grup ortalaması çizgisi
 * A kesikli, B noktalı (renk tek başına anlam taşımaz). Sayı ekseni her dilde soldan sağa.
 */
function GroupBars({ r }: { r: CompareAthletes }) {
  const c = useCatalogText();
  const tg = useTranslations("comparison.general");
  const num = useNum();
  const vals = r.rows.map((x) => x.value ?? 0);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals, ...(["A", "B"] as const).map((g) => r.summary[g]?.mean ?? 0));
  const pct = (v: number) => ((v - lo) / (hi - lo || 1)) * 100;
  const zero = pct(0);
  const means = (["A", "B"] as const).flatMap((g) => (r.summary[g]?.mean != null ? [[g, r.summary[g]!.mean!] as const] : []));
  return (
    <figure className="m-0 flex flex-col gap-2" aria-label={tg("chartLabel", { test: c.name(r.test), variable: c.name(r.variable) })}>
      <ul className="flex flex-col gap-1.5" role="list">
        {r.rows.map((x, i) => {
          const v = x.value ?? 0;
          const left = Math.min(pct(v), zero);
          const width = Math.max(0.8, Math.abs(pct(v) - zero));
          return (
            <li key={i} className="grid grid-cols-[minmax(6rem,11rem)_1fr_auto] items-center gap-3 text-sm">
              <span className="truncate"><b>{x.group}</b> · {x.name}</span>
              <span className="relative block h-4 rounded bg-sunken" style={{ direction: "ltr" }} aria-hidden="true">
                <span className={cn("absolute inset-y-0 rounded", x.group === "A" ? "bg-chart-1" : "bg-chart-2")}
                  style={{ left: `${left}%`, width: `${width}%` }} />
                {means.map(([g, m]) => (
                  <span key={g} className={cn("absolute -inset-y-1 border-s-2 border-fg",
                    g === "A" ? "border-dashed" : "border-dotted")} style={{ left: `${pct(m)}%` }} />
                ))}
              </span>
              <span className="tabular whitespace-nowrap">{x.group} · {num(x.value)}</span>
            </li>
          );
        })}
      </ul>
      <figcaption className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
        {means.map(([g, m]) => (
          <span key={g} className="flex items-center gap-2">
            <span aria-hidden="true" className={cn("inline-block h-4 border-s-2 border-fg", g === "A" ? "border-dashed" : "border-dotted")} />
            {tg("meanLine", { group: g, mean: num(m) })}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
