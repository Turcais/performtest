"use client";

import type { Athlete, Branch, Peers, ResultPair, ResultsOverview } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, ChartSpline, ChevronDown, Compass, FileText, Search, Sprout, TrendingUp, TriangleAlert, Users, UserRound,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import type { WorkClub } from "@/components/shell/club-context";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { ageOf, fullName, WithClub } from "@/components/work/common";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { AnalysisTabs } from "./analysis";
import { DevelopmentChart, usePairLabel, RangeStrip, StrengthBars, useChangeText, useNum, useShortDate } from "./charts";
import { GrowthCurve } from "./growth-curve";

export function ResultsScreen() {
  return <WithClub>{(club) => <Results key={club.id} club={club} />}</WithClub>;
}

/** Sporcu ve oturum seçimi adres satırında (?athlete=&session=): paylaşılabilir, geri tuşu çalışır. */
function useSelection() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const set = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) (v ? next.set(k, v) : next.delete(k));
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  };
  return { athlete: params.get("athlete") ?? "", session: params.get("session") ?? "", set };
}

function Results({ club }: { club: WorkClub }) {
  const t = useTranslations("results");
  const sel = useSelection();
  const [q, setQ] = useState("");
  const athletes = useQuery({ queryKey: ["athletes", club.id, "all"], queryFn: () => api.athletes.list(club.id, { limit: 500 }) });
  const sessions = useQuery({ queryKey: ["sessions", club.id], queryFn: () => api.sessions.list(club.id) });
  const list = useMemo(() => {
    const needle = q.trim().toLocaleLowerCase();
    const all = athletes.data?.items ?? [];
    return needle ? all.filter((a) => fullName(a).toLocaleLowerCase().includes(needle) || a.id === sel.athlete) : all;
  }, [athletes.data, q, sel.athlete]);
  const current = athletes.data?.items.find((a) => a.id === sel.athlete);

  return (
    <>
      <PageHeader eyebrow={club.name} title={t("title")} description={t("subtitle")} />
      <Card className="mb-6">
        <CardContent className="grid gap-4 pt-5 md:grid-cols-[1fr_1.4fr_1.2fr]">
          <Field label={t("search")}>
            <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("searchPlaceholder")} />
          </Field>
          <Field label={t("athlete")}>
            <Select value={sel.athlete} onChange={(e) => sel.set({ athlete: e.target.value || null })}>
              <option value="">{t("athletePlaceholder")}</option>
              {list.map((a) => <option key={a.id} value={a.id}>{fullName(a)}</option>)}
            </Select>
          </Field>
          <Field label={t("session")}>
            <Select value={sel.session} onChange={(e) => sel.set({ session: e.target.value || null })}>
              <option value="">{t("allSessions")}</option>
              {(sessions.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
          </Field>
        </CardContent>
      </Card>
      {!sel.athlete ? (
        <Card><EmptyState icon={<Search />} title={t("pickTitle")} description={t("pickBody")} /></Card>
      ) : current ? (
        <AthleteResults athlete={current} session={sel.session} />
      ) : athletes.isLoading ? (
        <Skeleton className="h-64" />
      ) : (
        <Card><EmptyState title={t("notFound")} /></Card>
      )}
    </>
  );
}

function AthleteResults({ athlete, session }: { athlete: Athlete; session: string }) {
  const label = usePairLabel();
  const t = useTranslations("results");
  const tc = useTranslations();
  const date = useShortDate();
  const q = useQuery({
    queryKey: ["results-overview", athlete.id, session],
    queryFn: () => api.athletes.resultsOverview(athlete.id, session || undefined),
  });
  const [picked, setPicked] = useState<number | null>(null);
  if (q.isLoading) return <Skeleton className="h-96" />;
  if (!q.data) return <Card><EmptyState icon={<TriangleAlert />} title={tc("errors.common_http_error")} /></Card>;
  const o = q.data;
  const idx = picked != null && picked < o.pairs.length ? picked : o.default_pair;
  const pair = idx != null ? o.pairs[idx] : undefined;
  const name = fullName(athlete);
  const age = ageOf(athlete);

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-5">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold">{name}</h2>
            <p className="text-sm text-muted">
              {[age != null ? t("ageValue", { age }) : null, tc(`athletes.sexValue.${athlete.sex as "female" | "male"}`),
                athlete.group_name || null].filter(Boolean).join(" · ")}
              {" · "}
              {t("lastMeasured", { date: date(o.summary.last_measured_on) })}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" asChild>
              <Link href={`/athletes/${athlete.id}`}><UserRound aria-hidden="true" />{t("openProfile")}</Link>
            </Button>
            <Button variant="secondary" asChild>
              <Link href={`/reports?athlete=${athlete.id}`}><FileText aria-hidden="true" />{t("openReports")}</Link>
            </Button>
          </div>
        </CardContent>
      </Card>

      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {([
          ["tests", o.summary.tests], ["measurements", o.summary.measurements],
          ["improving", o.summary.improving_tests], ["noted", o.summary.noted_measurements],
        ] as const).map(([k, v]) => (
          <div key={k} className="rounded-xl border border-border bg-surface px-4 py-3">
            <dt className="text-sm text-muted">{t(`summary.${k}`)}</dt>
            <dd className="text-2xl font-semibold tabular">{v}</dd>
          </div>
        ))}
      </dl>

      {o.pairs.length ? (
        <Field label={t("testPicker")} className="max-w-xl">
          <Select value={String(idx ?? "")} onChange={(e) => setPicked(Number(e.target.value))}>
            {o.pairs.map((p, i) => <option key={i} value={i}>{label(p)}</option>)}
          </Select>
        </Field>
      ) : null}

      {pair ? (
        <QuestionCard icon={<ChartSpline />} title={t("cards.curve.title")}>
          <GrowthCurve key={`${pair.test} ${pair.variable}`} curve={pair.curve} test={pair.test} unit={pair.unit} name={athlete.first_name} athleteId={athlete.id} />
        </QuestionCard>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <QuestionCard icon={<TrendingUp />} title={t("cards.development.title")}>
          <DevelopmentCard pair={pair} />
        </QuestionCard>
        <QuestionCard icon={<Users />} title={t("cards.peers.title")}>
          <PeersCard pair={pair} name={athlete.first_name} />
        </QuestionCard>
        <QuestionCard icon={<BarChart3 />} title={t("cards.strengths.title")}>
          {o.strengths.length ? (
            <>
              <StrengthBars items={o.strengths} />
              <p className="mt-3 text-sm text-muted">{t("cards.strengths.note")}</p>
            </>
          ) : <p className="text-sm text-muted">{t("cards.strengths.empty")}</p>}
        </QuestionCard>
        <QuestionCard icon={<Compass />} title={t("cards.branch.title")}>
          <BranchCard branch={o.branch} />
        </QuestionCard>
      </div>

      <AnalysisTabs overview={o} athleteId={athlete.id} />
    </div>
  );
}


function QuestionCard({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <span className="text-primary [&>svg]:size-5" aria-hidden="true">{icon}</span>{title}
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">{children}</CardContent>
    </Card>
  );
}


function DevelopmentCard({ pair }: { pair?: ResultPair }) {
  const names = useCatalogText();
  const t = useTranslations("results.cards.development");
  const num = useNum();
  const date = useShortDate();
  const change = useChangeText();
  if (!pair) return <p className="text-sm text-muted">{t("empty")}</p>;
  const last = pair.measurements[pair.measurements.length - 1];
  const c = change(pair);
  return (
    <>
      <p className="text-sm">
        {t.rich("lastValue", {
          value: `${num(last?.value)}${names.suffix(pair.unit)}`, date: date(last?.date ?? null),
          b: (chunks) => <b className="tabular">{chunks}</b>,
        })}
      </p>
      {pair.measurements.length >= 2 ? (
        <>
          {c ? <p className="font-semibold"><span aria-hidden="true">{c.arrow} </span>{c.text}</p> : null}
          {/* Üstteki gelişim eğrisi aynı ölçümleri zaten çiziyorsa ikinci kez çizilmez. */}
          {pair.curve.available ? null : <DevelopmentChart pair={pair} />}
        </>
      ) : <p className="text-sm text-muted">{t("firstOnly")}</p>}
      {pair.direction === "lower_better" ? <p className="text-sm text-muted">{t("lowerBetter")}</p> : null}
    </>
  );
}

function PeersCard({ pair, name }: { pair?: ResultPair; name: string }) {
  const c = useCatalogText();
  const t = useTranslations("results.cards.peers");
  const num = useNum();
  if (!pair) return <p className="text-sm text-muted">{t("noData")}</p>;
  const p: Peers = pair.peers;
  if (!p.available || p.low == null || p.high == null || p.value == null || !p.position) {
    return (
      <>
        <p className="font-semibold">{t("noData")}</p>
        {p.reason ? <p className="text-sm text-muted">{t(`reason.${p.reason}`, p.reason_args ?? {})}</p> : null}
      </>
    );
  }
  const far = p.position.endsWith("_cok");
  return (
    <>
      <p className="text-sm">
        {t("range", { n: p.n ?? 0, low: num(p.low, 1), high: num(p.high, 1), unit: c.suffix(p.unit) })}{" "}
        <b>{t(`position.${p.position}`, { name })}</b>
      </p>
      <RangeStrip low={p.low} high={p.high} value={p.value} unit={p.unit ?? ""} />
      {far ? (
        <p className="flex items-start gap-2 rounded-lg bg-warning-soft px-3 py-2 text-sm">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
          <span><b>{t("checkTitle")}</b> {t("checkBody")}</span>
        </p>
      ) : null}
      <p className="text-sm text-muted">
        {p.percentile != null ? t("coachNotePercentile", { p: p.percentile, n: p.n ?? 0 }) : t("coachNote", { n: p.n ?? 0 })}
      </p>
    </>
  );
}

function BranchCard({ branch: b }: { branch: Branch }) {
  const t = useTranslations("results");
  const tq = useTranslations("catalog.card");
  const num = useNum();
  const [suggest, setSuggest] = useState(false);
  const groups = (codes: string[] | null | undefined) =>
    (codes ?? []).map((g) => t(`sportGroup.${g as "ball"}`)).join(t("listSeparator"));
  if (b.status === "too_few_qualities") {
    return (
      <>
        <p className="rounded-lg border-2 border-dashed border-border-strong px-3 py-2.5 text-sm">
          {t("cards.branch.tooFew", { required: b.required_qualities, count: b.covered.length })}
        </p>
        <Button variant="ghost" className="self-start" aria-expanded={suggest} onClick={() => setSuggest((v) => !v)}>
          <Sprout aria-hidden="true" />{t("cards.branch.suggest")}
          <ChevronDown className={cn("transition-transform", suggest && "rotate-180")} aria-hidden="true" />
        </Button>
        {suggest ? (
          <ul className="flex flex-wrap gap-2" role="list">
            {(b.missing ?? []).map((m) => (
              <li key={m}>
                <Button variant="secondary" size="sm" asChild>
                  <Link href={`/catalog?card=${m}`}>{t("cards.branch.missingTests", { quality: tq(m) })}</Link>
                </Button>
              </li>
            ))}
          </ul>
        ) : null}
      </>
    );
  }
  if (b.status === "unavailable") {
    return <p className="text-sm">{b.reason ? t(`cards.branch.reason.${b.reason}`, b.reason_args ?? {}) : t("cards.branch.unavailable")}</p>;
  }
  const spread = t("cards.branch.spread", { spread: num(b.spread, 2), threshold: num(b.threshold, 2) });
  if (b.status === "indistinguishable") {
    return (
      <>
        <p className="text-sm">{t("cards.branch.indistinguishable")}</p>
        <p className="text-sm text-muted">{spread}</p>
      </>
    );
  }
  return (
    <>
      <p className="text-sm">{t("cards.branch.window")} <b>{groups(b.window)}</b></p>
      <p className="text-sm text-muted">{t("cards.branch.windowNote")}</p>
    </>
  );
}

export type { ResultsOverview };
