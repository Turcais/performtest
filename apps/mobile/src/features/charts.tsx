import type { Curve, ResultPair, Strength } from "@performetre/api-client";
import { curveLayout } from "@performetre/field";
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

const CURVE_BOX = { width: 340, height: 256, left: 42, right: 10, top: 28, bottom: 54 };

/** Gelişim eğrisi (web `growth-curve.tsx`): ölçümler, basamaklı P10–P90 norm bandının üstünde; yatay eksen yaş. */
export function GrowthChart({ curve, test, picked, onPick }: { curve: Curve; test: string; picked: number; onPick: (i: number) => void }) {
  const t = useTranslations("results.cards.curve");
  const { c } = useTheme();
  const cat = useCatalogText();
  const num = useNum();
  const font = useFont();
  const B = CURVE_BOX;
  const l = curveLayout(curve, B, { minLabelGap: 46, minAgeGap: 28 });
  const p = l.points[picked]!;
  const floor = B.height - B.bottom;
  return (
    <View accessible accessibilityRole="image" style={{ direction: "ltr" }} accessibilityLabel={t("label", { test: cat.name(test), count: l.points.length })}>
      <Svg width="100%" style={{ aspectRatio: B.width / B.height, maxWidth: 620 }} viewBox={`0 0 ${B.width} ${B.height}`}>
        {l.ticks.map((k) => (
          <G key={k.value}>
            <Line x1={B.left} x2={B.width - B.right} y1={k.y} y2={k.y} stroke={c.border} />
            <SvgText x={B.left - 6} y={k.y + 5} textAnchor="end" fontSize={14} fontFamily={font()} fill={c.textMuted}>{num(k.value)}</SvgText>
          </G>
        ))}
        {l.areas.map((d) => <Path key={d} d={d} fill={c.primary} fillOpacity={0.14} />)}
        {l.edges.map((d) => <Path key={d} d={d} fill="none" stroke={c.primary} strokeOpacity={0.55} strokeWidth={1.25} />)}
        {l.middles.map((d) => <Path key={d} d={d} fill="none" stroke={c.primary} strokeWidth={1.5} strokeDasharray="5 4" />)}
        <Line x1={B.left} x2={B.width - B.right} y1={floor} y2={floor} stroke={c.borderStrong} />
        {l.ages.map((a) => <SvgText key={a.age} x={a.x} y={floor + 20} textAnchor="middle" fontSize={14} fontFamily={font()} fill={c.textMuted}>{num(a.age)}</SvgText>)}
        <SvgText x={(B.left + B.width - B.right) / 2} y={B.height - 8} textAnchor="middle" fontSize={14} fontFamily={font()} fill={c.textMuted}>{t("ageAxis")}</SvgText>
        <Line x1={p.x} x2={p.x} y1={p.y} y2={floor} stroke={c.text} strokeDasharray="2 4" />
        {l.line ? <Polyline points={l.line} fill="none" stroke={c.text} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" /> : null}
        {l.points.map((q, i) => (
          <G key={i} onPress={() => onPick(i)}>
            <Circle cx={q.x} cy={q.y} r={22} fill="transparent" />
            <Circle cx={q.x} cy={q.y} r={i === picked ? 6.5 : 4.5} fill={i === picked ? c.accent : c.surface} stroke={c.text} strokeWidth={2} />
            {i === picked || (q.labelled && Math.abs(q.x - p.x) >= 46) ? <SvgText x={q.x} y={q.y - 12} textAnchor={q.x > B.width - 32 ? "end" : "middle"} fontSize={14} fontFamily={font("semibold")} fill={c.text}>{num(q.value)}</SvgText> : null}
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
