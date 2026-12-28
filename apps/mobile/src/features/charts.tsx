import type { ResultPair, Strength } from "@performetre/api-client";
import { View } from "react-native";
import Svg, { Circle, Defs, G, Line, Path, Pattern, Polyline, Rect, Text as SvgText } from "react-native-svg";
import { useTranslations } from "use-intl";
import { useCatalogText, useDay, useNum } from "@/features/text";
import { useTheme } from "@/lib/theme";
import { T, useFont } from "@/ui/base";

/**
 * Web'deki grafiklerin aynısı (`results/charts.tsx`): renk tek başına anlam taşımaz, her nokta sayısıyla yazılır,
 * ekran okuyucu özet cümleyi okur. Sayı ekseni Arapçada da soldan sağa.
 */
export function DevelopmentChart({ pair }: { pair: ResultPair }) {
  const t = useTranslations("results.chart");
  const { c, chart } = useTheme();
  const cat = useCatalogText();
  const num = useNum();
  const day = useDay();
  const font = useFont();
  const pts = pair.measurements;
  if (pts.length < 2) return null;
  const W = 320, H = 140, L = 28, R = 28, TOP = 28, B = 36;
  const ys = pts.map((p) => p.value);
  const lo = Math.min(...ys), hi = Math.max(...ys);
  const span = hi - lo || Math.abs(hi) || 1;
  const x = (i: number) => L + (i / (pts.length - 1)) * (W - L - R);
  const y = (v: number) => TOP + (1 - (v - lo) / span) * (H - TOP - B);
  const unit = cat.suffix(pair.unit);
  const last = pts.length - 1;
  // Dar ekranda çok ölçümde yazılar üst üste binmesin: ilk, son ve seyrek ara noktalar yazılır.
  const every = Math.ceil(pts.length / 6);
  const labelled = (i: number) => i === 0 || i === last || (i % every === 0 && last - i >= every);
  return (
    <View accessible accessibilityRole="image" style={{ direction: "ltr" }}
      accessibilityLabel={t("development", { test: cat.name(pair.test), count: pts.length, first: `${num(ys[0])}${unit}`, last: `${num(ys[last])}${unit}` })}>
      <Svg width="100%" style={{ aspectRatio: W / H, maxWidth: 520 }} viewBox={`0 0 ${W} ${H}`}>
        <Line x1={L} x2={W - R} y1={H - B + 8} y2={H - B + 8} stroke={c.border} />
        <Polyline points={pts.map((p, i) => `${x(i)},${y(p.value)}`).join(" ")} fill="none" stroke={chart[0]} strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />
        {pts.map((p, i) => (
          <G key={i}>
            <Circle cx={x(i)} cy={y(p.value)} r={i === last ? 5.5 : 4} fill={i === last ? chart[0] : c.surface} stroke={chart[0]} strokeWidth={2} />
            {labelled(i) ? <SvgText x={x(i)} y={y(p.value) - 11} textAnchor="middle" fontSize={14} fontFamily={font("semibold")} fill={c.text}>{num(p.value)}</SvgText> : null}
            {i === 0 || i === last ? <SvgText x={i === 0 ? 2 : W - 2} y={H - 8} textAnchor={i === 0 ? "start" : "end"} fontSize={14} fontFamily={font()} fill={c.textMuted}>{day(p.date, "month")}</SvgText> : null}
          </G>
        ))}
      </Svg>
    </View>
  );
}

/** Yaşıt aralığı: yalnız P10–P90 bandı (çizgili) ve sporcunun yeri; öbür sporcular çizilmez. */
export function RangeStrip({ low, high, value, unit }: { low: number; high: number; value: number; unit: string }) {
  const t = useTranslations("results.chart");
  const { c } = useTheme();
  const cat = useCatalogText();
  const num = useNum();
  const font = useFont();
  const W = 320;
  const pad = ((Math.max(high, value) - Math.min(low, value)) || 1) * 0.15;
  const lo = Math.min(low, value) - pad, hi = Math.max(high, value) + pad;
  const x = (v: number) => 12 + ((v - lo) / (hi - lo)) * (W - 24);
  const xa = x(low), xb = x(high), xv = x(value);
  const near = xb - xa < 56;
  const u = cat.suffix(unit);
  return (
    <View accessible accessibilityRole="image" style={{ direction: "ltr" }}
      accessibilityLabel={t("range", { low: `${num(low, 1)}${u}`, high: `${num(high, 1)}${u}`, value: `${num(value)}${u}` })}>
      <Svg width="100%" style={{ aspectRatio: W / 64, maxWidth: 520 }} viewBox={`0 0 ${W} 64`}>
        <Defs>
          <Pattern id="band" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <Rect width={6} height={6} fill={c.surfaceSunken} /><Line x1={0} y1={0} x2={0} y2={6} stroke={c.borderStrong} strokeWidth={2} />
          </Pattern>
        </Defs>
        <Line x1={12} x2={W - 12} y1={24} y2={24} stroke={c.borderStrong} strokeWidth={2} />
        <Rect x={xa} y={14} width={Math.max(2, xb - xa)} height={20} rx={3} fill="url(#band)" stroke={c.borderStrong} />
        <Path d={`M ${xv} 8 L ${xv + 7} 0 L ${xv - 7} 0 Z`} fill={c.primary} />
        <Circle cx={xv} cy={24} r={7} fill={c.primary} stroke={c.surface} strokeWidth={2} />
        <SvgText x={xa} y={56} textAnchor={near ? "end" : "middle"} fontSize={14} fontFamily={font()} fill={c.text}>{num(low, 1)}</SvgText>
        <SvgText x={xb} y={56} textAnchor={near ? "start" : "middle"} fontSize={14} fontFamily={font()} fill={c.text}>{num(high, 1)}</SvgText>
      </Svg>
    </View>
  );
}

const MARK = { strong: "✓", middle: "≈", develop: "!" } as const;

/** Nitelik çubukları: uzunluk = normatif seviye ortalaması (1–6); durum simge + sözcükle. */
export function StrengthBars({ items }: { items: Strength[] }) {
  const t = useTranslations("results.cards.strengths");
  const tq = useTranslations("catalog.card");
  const { c, norm } = useTheme();
  const num = useNum();
  const fill = { strong: norm.above, middle: norm.within, develop: norm.below };
  return (
    <View style={{ gap: 12 }}>
      {items.map((s) => (
        <View key={s.quality} accessible accessibilityLabel={t("barLabel", { quality: tq(s.quality), state: t(`state.${s.state}`), level: num(s.level, 1), tests: s.tests })} style={{ gap: 4 }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
            <T style={{ flex: 1 }}>{tq(s.quality)}</T><T weight="semibold">{MARK[s.state]} {t(`state.${s.state}`)}</T>
          </View>
          <View style={{ height: 10, borderRadius: 5, backgroundColor: c.surfaceSunken, borderWidth: 1, borderColor: c.border }}>
            <View style={{ height: 8, borderRadius: 4, backgroundColor: fill[s.state], width: `${Math.max(4, (s.level / 6) * 100)}%` }} />
          </View>
        </View>
      ))}
    </View>
  );
}
