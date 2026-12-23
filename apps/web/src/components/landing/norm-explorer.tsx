"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { cn } from "@/lib/cn";
import norm from "./jump-norm.json";

/**
 * Tanıtım sayfasının açılışı: aynı atlama mesafesi, seçilen yaşa göre yaşıtların aralığında başka bir yere düşer.
 * jump-norm.json motordaki yayımlanmış normun kopyasıdır (P5, P50, P95); eşitliği test_catalog_texts.py denetler.
 */
type Sex = "girl" | "boy";
const W = 640;
const H = 340;
const MIN = 70;
const MAX = 270;
const FIRST = norm[0]!.age;
const LAST = norm[norm.length - 1]!.age;
const LEFT = 64;
/** Çizim telefonda yarı boyuta küçülür: yazı orada iki kat büyük birimle ≥14 px kalır. */
const LABEL = "tabular text-[30px] sm:text-[18px]";
const x = (age: number) => LEFT + ((age - FIRST) / (LAST - FIRST)) * (W - LEFT - 28);
const y = (cm: number) => H - 48 - ((cm - MIN) / (MAX - MIN)) * (H - 68);

export function NormExplorer() {
  const t = useTranslations("landing.explorer");
  const id = useId();
  const [age, setAge] = useState(10);
  const [cm, setCm] = useState(155);
  const [sex, setSex] = useState<Sex>("boy");
  const row = norm.find((r) => r.age === age) ?? norm[0]!;
  const low = Math.round(row[sex][0]!);
  const high = Math.round(row[sex][2]!);
  const pos = cm < low ? "below" : cm > high ? "above" : "within";
  const line = (i: number) => norm.map((r) => `${x(r.age).toFixed(1)},${y(r[sex][i]!).toFixed(1)}`);

  return (
    <div className="grid overflow-hidden rounded-2xl border border-border bg-surface lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
      <div dir="ltr" className="px-2 pt-4 sm:p-6">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={t("chartLabel")}>
          {[100, 150, 200, 250].map((v) => (
            <g key={v}>
              <line x1={LEFT} x2={W - 28} y1={y(v)} y2={y(v)} stroke="var(--pf-border)" />
              <text x={LEFT - 10} y={y(v)} dy="0.35em" textAnchor="end" fill="var(--pf-text-muted)" className={LABEL}>{v}</text>
            </g>
          ))}
          <polygon points={[...line(2), ...line(0).reverse()].join(" ")} fill="var(--pf-primary)" fillOpacity="0.16" />
          <polyline points={line(1).join(" ")} fill="none" stroke="var(--pf-primary)" strokeWidth="2" strokeDasharray="2 6" strokeLinecap="round" />
          {norm.map((r) => (
            <text key={r.age} x={x(r.age)} y={H - 10} textAnchor="middle" fontWeight={r.age === age ? 700 : 400}
              fill={r.age === age ? "var(--pf-text)" : "var(--pf-text-muted)"} className={LABEL}>{r.age}</text>
          ))}
          {/* seçilen yaşın aralığı */}
          <line x1={x(age)} x2={x(age)} y1={y(row[sex][0]!)} y2={y(row[sex][2]!)} stroke="var(--pf-primary)" strokeWidth="10" strokeLinecap="round" strokeOpacity="0.55" />
          <g className="transition-transform duration-200 ease-standard motion-reduce:transition-none" style={{ transform: `translate(${x(age)}px, ${y(cm)}px)` }}>
            <circle r="11" fill="var(--pf-accent)" stroke="var(--pf-surface)" strokeWidth="4" />
          </g>
        </svg>
      </div>
      <div className="flex flex-col gap-5 border-t border-border p-5 sm:p-7 lg:border-s lg:border-t-0">
        <fieldset>
          <legend className="sr-only">{t("sex")}</legend>
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-sunken p-1">
            {(["girl", "boy"] as const).map((s) => (
              <label key={s} className={cn("flex min-h-11 cursor-pointer items-center justify-center rounded-md text-sm font-medium has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ring",
                sex === s ? "bg-surface text-fg shadow-xs" : "text-muted hover:text-fg")}>
                <input type="radio" name={`${id}-sex`} value={s} checked={sex === s} onChange={() => setSex(s)} className="sr-only" />
                {t(s)}
              </label>
            ))}
          </div>
        </fieldset>
        <Range id={`${id}-age`} label={t("age")} shown={String(age)} min={FIRST} max={LAST} value={age} onChange={setAge} />
        <Range id={`${id}-cm`} label={t("distance")} shown={t("value", { value: cm })} min={80} max={260} step={5} value={cm} onChange={setCm} />
        <p aria-live="polite" className="text-lg font-medium leading-snug lg:mt-auto">
          {t("result", { age, sex, low, high, value: cm, pos })}
        </p>
      </div>
      <p className="border-t border-border px-5 py-4 text-sm text-muted sm:px-7 lg:col-span-2">{t("source")}</p>
    </div>
  );
}

function Range({ id, label, shown, onChange, ...input }: {
  id: string; label: string; shown: string; min: number; max: number; step?: number; value: number; onChange: (v: number) => void;
}) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm text-muted">{label}</label>
        <span className="tabular shrink-0 whitespace-nowrap text-2xl font-semibold tracking-[-0.02em]">{shown}</span>
      </div>
      {/* Grafik soldan sağa: kaydırıcı da öyle (Arapçada da aynı yön). */}
      <input id={id} dir="ltr" type="range" {...input} aria-valuetext={shown} onChange={(e) => onChange(Number(e.target.value))}
        className="h-11 w-full cursor-pointer accent-primary" />
    </div>
  );
}
