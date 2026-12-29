import type { Branch, ResultPair } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import TriangleAlert from "lucide-react-native/icons/triangle-alert";
import { useState, type ReactNode } from "react";
import { View } from "react-native";
import { useTranslations } from "use-intl";
import { DevelopmentChart, GrowthChart, RangeStrip, StrengthBars } from "@/features/charts";
import { useCatalogText, useChangeText, useDay, useNum, usePairLabel } from "@/features/text";
import { api } from "@/lib/api";
import { useTheme } from "@/lib/theme";
import { Banner, Card, T } from "@/ui/base";
import { Select } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

/** Sonuçlar: web'deki dört soru kartı. Kurallar (11 yaş altı, n sınırları, aralık dili) sunucudan gelir. */
export function Results({ athleteId, firstName }: { athleteId: string; firstName: string }) {
  const t = useTranslations("results");
  const m = useTranslations("mobile");
  const day = useDay();
  const label = usePairLabel();
  const { c } = useTheme();
  const [picked, setPicked] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["results-overview", athleteId], queryFn: () => api.athletes.resultsOverview(athleteId) });
  return (
    <QueryView query={q}>
      {(o) => {
        const idx = picked != null && picked < o.pairs.length ? picked : o.default_pair;
        const pair = idx != null ? o.pairs[idx] : undefined;
        const facts = [["tests", o.summary.tests], ["measurements", o.summary.measurements], ["improving", o.summary.improving_tests], ["noted", o.summary.noted_measurements]] as const;
        return (
          <View style={{ gap: 16 }}>
            <View style={{ flexDirection: "row", flexWrap: "wrap", columnGap: 24, rowGap: 8 }}>
              {facts.map(([k, v]) => <T key={k} tone="muted">{t(`summary.${k}`)}: <T weight="semibold" tabular>{v}</T></T>)}
              <T tone="muted">{t("lastMeasured", { date: day(o.summary.last_measured_on) })}</T>
            </View>
            {o.pairs.length ? <Select label={t("testPicker")} value={String(idx ?? "")} onChange={(v) => setPicked(Number(v))} options={o.pairs.map((p, i) => ({ value: String(i), label: label(p) }))} /> : null}
            {pair ? <Question title={t("cards.curve.title")}><GrowthCurve key={`${pair.test} ${pair.variable}`} pair={pair} name={firstName} /></Question> : null}
            <Question title={t("cards.development.title")}><Development pair={pair} /></Question>
            <Question title={t("cards.peers.title")}><Peers pair={pair} name={firstName} /></Question>
            <Question title={t("cards.strengths.title")}>
              {o.strengths.length ? <><StrengthBars items={o.strengths} /><T tone="muted">{t("cards.strengths.note")}</T></> : <T tone="muted">{t("cards.strengths.empty")}</T>}
            </Question>
            <Question title={t("cards.branch.title")}><BranchCard b={o.branch} /></Question>
            <View style={{ height: 1, backgroundColor: c.border }} />
            <T tone="muted">{m("resultsMore")}</T>
          </View>
        );
      }}
    </QueryView>
  );
}

function Question({ title, children }: { title: string; children: ReactNode }) {
  return <Card><T size="base" weight="semibold" accessibilityRole="header">{title}</T>{children}</Card>;
}

function GrowthCurve({ pair, name }: { pair: ResultPair; name: string }) {
  const t = useTranslations("results.cards.curve");
  const tp = useTranslations("results.cards.peers");
  const cat = useCatalogText();
  const num = useNum();
  const day = useDay();
  const { c } = useTheme();
  const [picked, setPicked] = useState<number | null>(null);
  const curve = pair.curve;
  const points = curve.points ?? [];
  if (!curve.available || !points.length) return <T tone="muted">{t(`reason.${curve.reason ?? "no_norm"}`)}</T>;
  const idx = picked != null && picked < points.length ? picked : points.length - 1;
  const p = points[idx]!;
  const unit = cat.suffix(pair.unit);
  return (
    <>
      <GrowthChart curve={curve} test={pair.test} picked={idx} onPick={setPicked} />
      <View style={{ gap: 6 }}>
        <Key swatch={<View style={{ width: 24, height: 12, backgroundColor: c.primarySoft, borderTopWidth: 1, borderBottomWidth: 1, borderColor: c.primary }} />}>{t("band")}</Key>
        {curve.bands?.every((b) => b.mid != null) ? <Key swatch={<View style={{ width: 24, borderTopWidth: 2, borderStyle: "dashed", borderColor: c.primary }} />}>{t("median")}</Key> : null}
      </View>
      {points.length > 1 ? <Select label={t("pick")} value={String(idx)} onChange={(v) => setPicked(Number(v))} options={points.map((q, i) => ({ value: String(i), label: `${day(q.date)} · ${num(q.value)}${unit}` }))} /> : null}
      <T>
        {t.rich("point", { value: `${num(p.value)}${unit}`, age: num(p.age, 1), date: day(p.date), b: (x) => <T key="b" weight="bold" tabular>{x}</T> })}{" "}
        {p.position && p.low != null && p.high != null
          ? <>{t("range", { approx: String(!curve.exact), low: num(p.low, 1), high: num(p.high, 1), unit })} <T weight="semibold">{tp(`position.${p.position}`, { name })}</T></>
          : t("noNormAtAge")}
      </T>
      {p.position?.endsWith("_cok") ? <Banner tone="warning" icon={TriangleAlert}><T weight="semibold">{tp("checkTitle")}</T><T>{tp("checkBody")}</T></Banner> : null}
      {points.length === 1 ? <T tone="muted">{t("single")}</T> : null}
      {curve.by_birth_year ? <T tone="muted">{t("birthYear")}</T> : null}
      {curve.source ? <T tone="muted">{t("source", { source: curve.source })}</T> : null}
    </>
  );
}

function Key({ swatch, children }: { swatch: ReactNode; children: ReactNode }) {
  return <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>{swatch}<T tone="muted" style={{ flex: 1 }}>{children}</T></View>;
}

function Development({ pair }: { pair?: ResultPair }) {
  const t = useTranslations("results.cards.development");
  const cat = useCatalogText();
  const num = useNum();
  const day = useDay();
  const change = useChangeText();
  if (!pair) return <T tone="muted">{t("empty")}</T>;
  const last = pair.measurements[pair.measurements.length - 1];
  const c = change(pair);
  return (
    <>
      <T>{t.rich("lastValue", { value: `${num(last?.value)}${cat.suffix(pair.unit)}`, date: day(last?.date), b: (x) => <T key="b" weight="bold" tabular>{x}</T> })}</T>
      {pair.measurements.length >= 2 ? (
        <>{c ? <T weight="semibold">{[c.arrow, c.text].filter(Boolean).join(" ")}</T> : null}{pair.curve.available ? null : <DevelopmentChart pair={pair} />}</>
      ) : <T tone="muted">{t("firstOnly")}</T>}
      {pair.direction === "lower_better" ? <T tone="muted">{t("lowerBetter")}</T> : null}
    </>
  );
}

function Peers({ pair, name }: { pair?: ResultPair; name: string }) {
  const t = useTranslations("results.cards.peers");
  const c = useCatalogText();
  const num = useNum();
  const p = pair?.peers;
  if (!p) return <T tone="muted">{t("noData")}</T>;
  if (!p.available || p.low == null || p.high == null || p.value == null || !p.position)
    return <><T weight="semibold">{t("noData")}</T>{p.reason ? <T tone="muted">{t(`reason.${p.reason}`, p.reason_args ?? {})}</T> : null}</>;
  return (
    <>
      <T>{t("range", { n: p.n ?? 0, low: num(p.low, 1), high: num(p.high, 1), unit: c.suffix(p.unit) })} <T weight="semibold">{t(`position.${p.position}`, { name })}</T></T>
      <RangeStrip low={p.low} high={p.high} value={p.value} unit={p.unit ?? ""} />
      {p.position.endsWith("_cok") ? <Banner tone="warning" icon={TriangleAlert}><T weight="semibold">{t("checkTitle")}</T><T>{t("checkBody")}</T></Banner> : null}
      <T tone="muted">{p.percentile != null ? t("coachNotePercentile", { p: p.percentile, n: p.n ?? 0 }) : t("coachNote", { n: p.n ?? 0 })}</T>
    </>
  );
}

function BranchCard({ b }: { b: Branch }) {
  const t = useTranslations("results");
  const tq = useTranslations("catalog.card");
  const num = useNum();
  if (b.status === "too_few_qualities") {
    return (
      <>
        <T>{t("cards.branch.tooFew", { required: b.required_qualities, count: b.covered.length })}</T>
        {b.missing?.length ? <T tone="muted">{b.missing.map((m) => tq(m)).join(t("listSeparator"))}</T> : null}
      </>
    );
  }
  if (b.status === "unavailable") return <T>{b.reason ? t(`cards.branch.reason.${b.reason}`, b.reason_args ?? {}) : t("cards.branch.unavailable")}</T>;
  if (b.status === "indistinguishable")
    return <><T>{t("cards.branch.indistinguishable")}</T><T tone="muted">{t("cards.branch.spread", { spread: num(b.spread, 2), threshold: num(b.threshold, 2) })}</T></>;
  return (
    <>
      <T>{t("cards.branch.window")} <T weight="semibold">{(b.window ?? []).map((g) => t(`sportGroup.${g}`)).join(t("listSeparator"))}</T></T>
      <T tone="muted">{t("cards.branch.windowNote")}</T>
    </>
  );
}
