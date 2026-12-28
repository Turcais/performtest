import type { PlausibilityWarning, ResultPair } from "@performetre/api-client";
import { catalogText } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useFormatter, useTranslations } from "use-intl";
import { api } from "@/lib/api";
import { useLang } from "@/lib/i18n";

/** Katalog adları ekranda çevrilir, istek ve kayıtta Türkçe kalır (kimlik). */
export function useCatalogText() {
  const { lang } = useLang();
  const { data } = useQuery({ queryKey: ["catalog-labels", lang], queryFn: () => api.catalog.labels(lang), enabled: lang !== "tr", staleTime: 60 * 60_000 });
  return useMemo(() => catalogText(data, lang), [data, lang]);
}

export function useDay() {
  const f = useFormatter();
  return (iso?: string | null, style: "medium" | "month" = "medium") => {
    if (!iso) return "—";
    const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
    if (Number.isNaN(d.getTime())) return iso;
    return f.dateTime(d, style === "month" ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short", year: "numeric" });
  };
}
export function useWhen() {
  const f = useFormatter();
  return (iso: string) => f.dateTime(new Date(iso), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function useNum() {
  const f = useFormatter();
  return (v: number | null | undefined, digits = 2) => (v == null ? "—" : f.number(v, { maximumFractionDigits: Math.abs(v) >= 1000 ? 0 : digits }));
}

/** Ölçüm değeri: en çok 4 ondalık; sözcük değer ("Sağ", "✅ Simetrik") katalog çevirisinden. */
export function useMeasure() {
  const f = useFormatter();
  const c = useCatalogText();
  return (v: unknown): string => {
    if (v === null || v === undefined || v === "") return "—";
    if (typeof v === "number") return f.number(v, { maximumFractionDigits: 4 });
    if (typeof v === "object") return (v as { name?: string }).name ?? "—";
    return c.name(String(v));
  };
}

/** Olağandışı değer uyarısı — kaydı engellemez (web `useWarningText` ile aynı metinler). */
export function useWarningText() {
  const t = useTranslations("warnings");
  const num = useMeasure();
  const c = useCatalogText();
  const f = useFormatter();
  const bound = (v: number | null | undefined) => (v == null ? "—" : f.number(v, { maximumFractionDigits: Math.abs(v) < 1000 ? 1 : 0 }));
  return (w: PlausibilityWarning, athlete?: string): string => {
    const unit = c.suffix(w.unit);
    const head = t("head", { test: c.name(w.test), variable: c.name(w.variable), value: num(w.value), unit });
    const body =
      w.kind === "norm" ? t("norm", { low: bound(w.low), high: bound(w.high), unit, age: num(w.norm_age), sex: w.sex ?? "other" })
      : w.kind === "world_record" ? t("worldRecord", { record: bound(w.record), unit, holder: w.record_holder ?? "", sex: w.sex ?? "other" })
      : t(w.direction === "above" ? "previousAbove" : "previousBelow", { previous: num(w.previous), unit, date: w.previous_date ?? "" });
    return `${athlete ? `${athlete}: ` : ""}${head} ${body}`;
  };
}

export function usePairLabel() {
  const c = useCatalogText();
  return (p: Pick<ResultPair, "test" | "variable">) => (p.variable && p.variable !== p.test ? `${c.name(p.test)} › ${c.name(p.variable)}` : c.name(p.test));
}

/** Son iki ölçümün farkı: "7 cm arttı — daha iyi"; ok sözcükle birlikte. Yön ve hüküm API'den gelir (11 yaş altında hüküm yok). */
export function useChangeText() {
  const t = useTranslations("results.change");
  const c = useCatalogText();
  const num = useNum();
  return (p: ResultPair): { arrow: string; text: string } | null => {
    if (p.first) return { arrow: "", text: t("first") };
    if (p.diff == null) return null;
    if (p.diff === 0) return { arrow: "=", text: t("same") };
    const time = p.unit === "sn" || p.unit === "dk";
    const kind = time ? (p.diff < 0 ? "shorter" : "longer") : p.diff < 0 ? "decreased" : "increased";
    const amount = [num(Math.abs(p.diff)), p.unit && c.unit(p.unit)].filter(Boolean).join(" ");
    const verdict = p.good_direction === true ? ` — ${t("better")}` : p.good_direction === false ? ` — ${t("worse")}` : "";
    return { arrow: p.diff > 0 ? "▲" : "▼", text: `${t("sentence", { kind, amount })}${verdict}` };
  };
}

export function useOptionLabel() {
  const t = useTranslations("athleteOptions");
  const { data: options } = useQuery({ queryKey: ["athlete-options"], queryFn: api.athletes.options, staleTime: 60 * 60_000 });
  return {
    options,
    label: (kind: "sports" | "levels" | "training", value: string): string => {
      const o = options?.[kind].find((x) => x.value === value);
      return o ? t(`${kind}.${o.code}` as "levels.amateur") : value || "—";
    },
  };
}
