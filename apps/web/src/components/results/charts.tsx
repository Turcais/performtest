"use client";

import type { ResultPair, Strength } from "@performetre/api-client";
import { useFormatter, useTranslations } from "next-intl";
import { useId } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { cn } from "@/lib/cn";

/**
 * Erişilebilir grafikler (Faz 3). Kurallar:
 * - renk tek başına anlam taşımaz: her işaretin yanında sayı ya da simge + sözcük var; bant desenli,
 * - ekran okuyucu için grafiğin altında gizli tablo (değer + tarih),
 * - renkler yalnız token'lardan (CSS değişkeni sınıfları); açık/koyu temada aynı anlam,
 * - sayı ekseni soldan sağa (Arapçada da; svg dir="ltr"), yazılar kullanıcının dilinde.
 */

export function useNum() {
  const f = useFormatter();
  return (v: number | null | undefined, digits = 2) =>
    v == null ? "—" : f.number(v, { maximumFractionDigits: Math.abs(v) >= 1000 ? 0 : digits });
}

export function useShortDate() {
  const f = useFormatter();
  return (iso: string | null | undefined, style: "short" | "medium" = "medium") =>
    iso
      ? style === "short"
        ? f.dateTime(new Date(`${iso}T00:00:00`), { month: "short", year: "2-digit" })
        : f.dateTime(new Date(`${iso}T00:00:00`), { dateStyle: "medium" })
      : "—";
}

/** Gelişim: gerçek değerli çizgi (eksen TERSLENMEZ; büyük değer yukarıda), her noktada değer, altında ay. */
export function DevelopmentChart({ pair, className }: { pair: ResultPair; className?: string }) {
  const t = useTranslations("results.chart");
  const c = useCatalogText();
  const num = useNum();
  const date = useShortDate();
  const pts = pair.measurements;
  if (pts.length < 2) return null;
  const W = 320, H = 132, L = 24, R = 24, T = 26, B = 34;
  const ys = pts.map((p) => p.value);
  const lo = Math.min(...ys), hi = Math.max(...ys);
  const span = hi - lo || Math.abs(hi) || 1;
  const x = (i: number) => L + (i / (pts.length - 1)) * (W - L - R);
  const y = (v: number) => T + (1 - (v - lo) / span) * (H - T - B);
  const unit = c.suffix(pair.unit);
  const label = t("development", {
    test: c.name(pair.test), count: pts.length,
    first: `${num(ys[0])}${unit}`, last: `${num(ys[ys.length - 1])}${unit}`,
  });
  return (
    <figure className={cn("m-0", className)}>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full max-w-md" role="img" aria-label={label} style={{ direction: "ltr" }}>
        <line x1={L} x2={W - R} y1={H - B + 6} y2={H - B + 6} className="stroke-border" strokeWidth={1} />
        <polyline points={pts.map((p, i) => `${x(i)},${y(p.value)}`).join(" ")} fill="none"
          className="stroke-chart-1" strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />
        {pts.map((p, i) => (
          <g key={i}>
            <circle cx={x(i)} cy={y(p.value)} r={i === pts.length - 1 ? 5.5 : 4}
              className={i === pts.length - 1 ? "fill-chart-1" : "fill-surface stroke-chart-1"} strokeWidth={2} />
            <text x={x(i)} y={y(p.value) - 10} textAnchor="middle" className="fill-fg text-[13px] font-semibold tabular">
              {num(p.value)}
            </text>
            {/* uçtaki tarih kenara hizalanır: uzun ay adları (ru "авг. 26 г.") kesilmez */}
            <text x={i === 0 ? 4 : i === pts.length - 1 ? W - 4 : x(i)} y={H - 8}
              textAnchor={i === 0 ? "start" : i === pts.length - 1 ? "end" : "middle"} className="fill-muted text-[12px]">
              {date(p.date, "short")}
            </text>
          </g>
        ))}
      </svg>
      {/* sr-only bir tabloyu daraltmaz (tablo 1px genişliği yok sayar): sarmalayıcı div gizlenir */}
      <div className="sr-only"><table>
        <caption>{label}</caption>
        <thead><tr><th scope="col">{t("date")}</th><th scope="col">{t("value")}</th></tr></thead>
        <tbody>
          {pts.map((p, i) => <tr key={i}><td>{date(p.date)}</td><td>{num(p.value)}{unit}</td></tr>)}
        </tbody>
      </table></div>
    </figure>
  );
}

/**
 * Yaşıt aralığı şeridi (eski konum_seridi_veli_svg): YALNIZ P10–P90 bandı (desenli) ve sporcunun yeri;
 * havuzdaki öbür sporcular çizilmez. Ölçek bandı ve sporcunun değerini kapsar.
 */
export function RangeStrip({ low, high, value, unit }: { low: number; high: number; value: number; unit: string }) {
  const t = useTranslations("results.chart");
  const c = useCatalogText();
  const num = useNum();
  const pid = useId().replace(/:/g, "");
  const W = 320;
  let lo = Math.min(low, value), hi = Math.max(high, value);
  const pad = ((hi - lo) || 1) * 0.15;
  lo -= pad; hi += pad;
  const x = (v: number) => 12 + ((v - lo) / (hi - lo)) * (W - 24);
  const xa = x(low), xb = x(high), xv = x(value);
  const near = xb - xa < 48;
  const u = c.suffix(unit);
  return (
    <svg viewBox={`0 0 ${W} 64`} className="h-auto w-full max-w-md" role="img" style={{ direction: "ltr" }}
      aria-label={t("range", { low: `${num(low, 1)}${u}`, high: `${num(high, 1)}${u}`, value: `${num(value)}${u}` })}>
      <defs>
        <pattern id={`band-${pid}`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="6" height="6" className="fill-sunken" />
          <line x1="0" y1="0" x2="0" y2="6" className="stroke-border-strong" strokeWidth="2" />
        </pattern>
      </defs>
      <line x1={12} x2={W - 12} y1={24} y2={24} className="stroke-border-strong" strokeWidth={2} />
      <rect x={xa} y={14} width={Math.max(2, xb - xa)} height={20} rx={3} fill={`url(#band-${pid})`}
        className="stroke-border-strong" strokeWidth={1} />
      <path d={`M ${xv} 8 L ${xv + 7} 0 L ${xv - 7} 0 Z`} className="fill-primary" />
      <circle cx={xv} cy={24} r={7} className="fill-primary stroke-surface" strokeWidth={2} />
      <text x={xa} y={54} textAnchor={near ? "end" : "middle"} className="fill-fg text-[13px] tabular">{num(low, 1)}</text>
      <text x={xb} y={54} textAnchor={near ? "start" : "middle"} className="fill-fg text-[13px] tabular">{num(high, 1)}</text>
    </svg>
  );
}

export const STRENGTH_MARK = { strong: "✓", middle: "≈", develop: "!" } as const;
const STRENGTH_FILL = { strong: "bg-norm-above", middle: "bg-norm-within", develop: "bg-norm-below" } as const;

/** Nitelik çubukları: çubuk = normatif seviye ortalaması (1–6); durum her satırda simge + sözcükle. */
export function StrengthBars({ items }: { items: Strength[] }) {
  const t = useTranslations("results");
  const tq = useTranslations("catalog.card");
  const num = useNum();
  return (
    <ul className="flex flex-col gap-2.5" role="list">
      {items.map((s) => {
        const state = t(`cards.strengths.state.${s.state}`);
        const quality = tq(s.quality);
        const desc = t("cards.strengths.barLabel", { quality, state, level: num(s.level, 1), tests: s.tests });
        return (
          <li key={s.quality} className="grid grid-cols-[minmax(7rem,1fr)_2fr_auto] items-center gap-3 text-sm"
            aria-label={desc}>
            <span aria-hidden="true">{quality}</span>
            <span className="block h-3.5 rounded-full bg-sunken ring-1 ring-border ring-inset" aria-hidden="true">
              <span className={cn("block h-3.5 rounded-full", STRENGTH_FILL[s.state])}
                style={{ width: `${Math.max(4, (s.level / 6) * 100)}%` }} />
            </span>
            <b className="whitespace-nowrap" aria-hidden="true">{STRENGTH_MARK[s.state]} {state}</b>
          </li>
        );
      })}
    </ul>
  );
}

export function usePairLabel() {
  const c = useCatalogText();
  return (p: Pick<ResultPair, "test" | "variable">) =>
    p.variable && p.variable !== p.test ? `${c.name(p.test)} › ${c.name(p.variable)}` : c.name(p.test);
}

/** Son iki ölçümün farkı: "7 cm arttı — daha iyi" (eski sonuc_karti_cumlesi); ok ▲ ▼ = sözcükle birlikte. */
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
