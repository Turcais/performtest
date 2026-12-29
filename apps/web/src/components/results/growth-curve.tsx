"use client";

import type { Curve } from "@performetre/api-client";
import { curveLayout } from "@performetre/field";
import { CalendarPlus, TriangleAlert } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { useCatalogText } from "@/components/work/catalog-text";
import { Link } from "@/i18n/navigation";
import { cn } from "@/lib/cn";
import { useNum, useShortDate } from "./charts";

/** Aynı grafiğin iki boyu: telefonda dar ve daha yüksek (yazılar iki boyda da ≥ 14 px). */
const BOXES = {
  wide: { width: 880, height: 370, left: 52, right: 14, top: 34, bottom: 58, labelGap: 60, ageGap: 40 },
  narrow: { width: 320, height: 270, left: 38, right: 12, top: 30, bottom: 52, labelGap: 46, ageGap: 28 },
};

/**
 * Gelişim eğrisi: bütün ölçümler, yaş/cinsiyet normunun basamaklı P10–P90 bandı üstünde (hesap API'de
 * `engine/growth.py`, çizim `packages/field`). Seçilen ölçüm altta cümleyle okunur; grafik fareyle, liste klavyeyle.
 */
export function GrowthCurve({ curve, test, unit: rawUnit, name, athleteId }: {
  curve: Curve; test: string; unit: string; name: string; athleteId: string;
}) {
  const t = useTranslations("results.cards.curve");
  const tp = useTranslations("results.cards.peers");
  const tc = useTranslations("results.chart");
  const c = useCatalogText();
  const num = useNum();
  const date = useShortDate();
  const id = useId();
  const [picked, setPicked] = useState<number | null>(null);

  if (!curve.available) {
    return (
      <>
        <p className="text-sm text-muted">{t(`reason.${curve.reason ?? "no_norm"}`)}</p>
        {curve.reason === "no_birth_date" ? (
          <Button variant="secondary" className="self-start" asChild>
            <Link href={`/athletes/${athleteId}`}><CalendarPlus aria-hidden="true" />{t("openProfile")}</Link>
          </Button>
        ) : null}
      </>
    );
  }

  const points = curve.points ?? [];
  const unit = c.suffix(rawUnit);
  const idx = picked != null && picked < points.length ? picked : points.length - 1;
  const p = points[idx]!;
  const range = (x: { low?: number | null; high?: number | null }) => x.low != null && x.high != null
    ? `${num(x.low, 1)}–${num(x.high, 1)}${unit}` : "—";
  const label = t("label", { test: c.name(test), count: points.length });
  const plot = { curve, label, idx, onPick: setPicked };

  return (
    <figure className="m-0 flex flex-col gap-4">
      <p className="text-sm text-muted">{t("intro")}</p>
      <Plot {...plot} size="wide" className="max-sm:hidden" />
      <Plot {...plot} size="narrow" className="sm:hidden" />
      <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted" role="list">
        <Key swatch={<span className="h-3.5 w-7 rounded-xs border-y border-primary bg-primary/15" />}>{t("band")}</Key>
        {curve.bands?.every((b) => b.mid != null) ? <Key swatch={<span className="w-7 border-t-2 border-dashed border-primary" />}>{t("median")}</Key> : null}
        <Key swatch={<span className="size-3 rounded-full border-2 border-fg bg-surface" />}>{name}</Key>
      </ul>

      {points.length > 1 ? (
        <fieldset>
          <legend className="sr-only">{t("pick")}</legend>
          <div className="flex flex-wrap gap-2">
            {points.map((q, i) => (
              <label key={i} className={cn("flex min-h-11 cursor-pointer items-center rounded-lg border px-3 text-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ring",
                i === idx ? "border-fg bg-sunken font-semibold" : "border-border text-muted hover:text-fg")}>
                <input type="radio" name={`${id}-point`} checked={i === idx} onChange={() => setPicked(i)} className="sr-only" />
                {date(q.date)}
              </label>
            ))}
          </div>
        </fieldset>
      ) : null}

      <figcaption className="flex flex-col gap-2" aria-live="polite">
        <p>
          {t.rich("point", { value: `${num(p.value)}${unit}`, age: num(p.age, 1), date: date(p.date), b: (x) => <b className="tabular">{x}</b> })}{" "}
          {p.position && p.low != null && p.high != null ? (
            <>
              {t("range", { approx: String(!curve.exact), low: num(p.low, 1), high: num(p.high, 1), unit })}{" "}
              <b>{tp(`position.${p.position}`, { name })}</b>
            </>
          ) : t("noNormAtAge")}
        </p>
        {p.position?.endsWith("_cok") ? (
          <p className="flex items-start gap-2 rounded-lg bg-warning-soft px-3 py-2 text-sm">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
            <span><b>{tp("checkTitle")}</b> {tp("checkBody")}</span>
          </p>
        ) : null}
        {points.length === 1 ? <p className="text-sm text-muted">{t("single")}</p> : null}
        {curve.by_birth_year ? <p className="text-sm text-muted">{t("birthYear")}</p> : null}
        {curve.source ? <p className="text-sm text-muted">{t("source", { source: curve.source })}</p> : null}
      </figcaption>

      <div className="sr-only"><table>
        <caption>{label}</caption>
        <thead><tr><th scope="col">{tc("date")}</th><th scope="col">{t("ageAxis")}</th><th scope="col">{tc("value")}</th><th scope="col">{t("rangeColumn")}</th></tr></thead>
        <tbody>
          {points.map((q, i) => <tr key={i}><td>{date(q.date)}</td><td>{num(q.age, 1)}</td><td>{num(q.value)}{unit}</td><td>{range(q)}</td></tr>)}
        </tbody>
      </table></div>
    </figure>
  );
}

function Plot({ curve, label, idx, onPick, size, className }: {
  curve: Curve; label: string; idx: number; onPick: (i: number) => void; size: keyof typeof BOXES; className: string;
}) {
  const t = useTranslations("results.cards.curve");
  const num = useNum();
  const box = BOXES[size];
  const l = curveLayout(curve, box, { minLabelGap: box.labelGap, minAgeGap: box.ageGap });
  const p = l.points[idx]!;
  const floor = box.height - box.bottom;
  return (
    <svg viewBox={`0 0 ${box.width} ${box.height}`} className={cn("h-auto w-full", className)} role="img" aria-label={label} style={{ direction: "ltr" }}>
      {l.ticks.map((k) => (
        <g key={k.value}>
          <line x1={box.left} x2={box.width - box.right} y1={k.y} y2={k.y} className="stroke-border" strokeWidth={1} />
          <text x={box.left - 10} y={k.y} dy="0.35em" textAnchor="end" className="fill-muted text-[14px] tabular">{num(k.value)}</text>
        </g>
      ))}
      {l.areas.map((d) => <path key={d} d={d} className="fill-primary" fillOpacity={0.14} />)}
      {l.edges.map((d) => <path key={d} d={d} className="stroke-primary" strokeOpacity={0.55} strokeWidth={1.5} fill="none" />)}
      {l.middles.map((d) => <path key={d} d={d} className="stroke-primary" strokeWidth={1.75} strokeDasharray="6 5" fill="none" />)}
      <line x1={box.left} x2={box.width - box.right} y1={floor} y2={floor} className="stroke-border-strong" strokeWidth={1.5} />
      {l.ages.map((a) => (
        <g key={a.age}>
          <line x1={a.x} x2={a.x} y1={floor} y2={floor + 6} className="stroke-border-strong" strokeWidth={1.5} />
          <text x={a.x} y={floor + 22} textAnchor="middle" className="fill-muted text-[14px] tabular">{num(a.age)}</text>
        </g>
      ))}
      <text x={(box.left + box.width - box.right) / 2} y={box.height - 8} textAnchor="middle" className="fill-muted text-[14px]">{t("ageAxis")}</text>
      <line x1={p.x} x2={p.x} y1={p.y} y2={floor} className="stroke-fg" strokeWidth={1} strokeDasharray="2 4" />
      {l.line ? <polyline points={l.line} fill="none" className="stroke-fg" strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" /> : null}
      {l.points.map((q, i) => (
        <g key={i} onClick={() => onPick(i)} className="cursor-pointer">
          <circle cx={q.x} cy={q.y} r={22} fill="transparent" />
          <circle cx={q.x} cy={q.y} r={i === idx ? 7.5 : 5} strokeWidth={2.5}
            className={i === idx ? "fill-accent stroke-fg" : "fill-surface stroke-fg"} />
          {/* Seçili ölçümün değeri her zaman yazılır; komşusununki üstüne binecekse o susar. */}
          {i === idx || (q.labelled && Math.abs(q.x - p.x) >= box.labelGap) ? (
            <text x={q.x} y={q.y - 14} textAnchor={q.x > box.width - 32 ? "end" : "middle"} strokeWidth={4} paintOrder="stroke"
              className="fill-fg stroke-surface text-[15px] font-semibold tabular">{num(q.value)}</text>
          ) : null}
        </g>
      ))}
    </svg>
  );
}

function Key({ swatch, children }: { swatch: React.ReactNode; children: React.ReactNode }) {
  return <li className="flex items-center gap-2"><span aria-hidden="true" className="flex">{swatch}</span>{children}</li>;
}
