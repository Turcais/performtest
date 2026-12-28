import { accents, colors } from "@performetre/tokens";
import Svg, { Circle, Defs, G, Line, LinearGradient, Path, Polygon, Stop } from "react-native-svg";

/**
 * Giriş ekranı çizimi (web ile aynı): yaşa göre persentil eğrileri, P15–P85 bandı ve bir sporcunun oturumlar
 * boyunca ölçümleri. Dekoratif; veriler örnektir. Koyu zemin üzerinde, her iki temada aynı.
 */
const W = 560, H = 300;
const ages = Array.from({ length: 13 }, (_, i) => 6 + i);
const samples = Array.from({ length: 49 }, (_, i) => 6 + (12 * i) / 48);
function centile(age: number, z: number) {
  const t = (age - 6) / 12;
  return 0.18 + 0.62 * (1 - Math.pow(1 - t, 1.7)) + z * (0.06 + 0.05 * t);
}
const x = (age: number) => 12 + ((age - 6) / 12) * (W - 24);
const y = (v: number) => H - 16 - v * (H - 32);
const at = (a: number, z: number) => `${x(a).toFixed(1)},${y(centile(a, z)).toFixed(1)}`;
const path = (z: number) => samples.map((a, i) => `${i ? "L" : "M"}${at(a, z)}`).join(" ");
const athlete = [[9, -0.55], [9.5, -0.4], [10, -0.2], [10.6, 0.05], [11.2, 0.3], [11.9, 0.55], [12.5, 0.7]] as const;

export function CentileArt() {
  const line = accents.petrol.dark.primary, trace = colors.dark.accent, paper = accents.petrol.light.primaryText;
  const last = athlete.length - 1;
  return (
    <Svg width="100%" height="100%" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMax slice" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Defs>
        <LinearGradient id="band" x1="0" y1="0" x2="1" y2="0"><Stop offset="0" stopColor={line} stopOpacity={0.05} /><Stop offset="1" stopColor={line} stopOpacity={0.24} /></LinearGradient>
        <LinearGradient id="trace" x1="0" y1="0" x2="1" y2="0"><Stop offset="0" stopColor={trace} stopOpacity={0.25} /><Stop offset="1" stopColor={trace} /></LinearGradient>
      </Defs>
      {ages.map((a) => <Line key={a} x1={x(a)} x2={x(a)} y1={0} y2={H} stroke={paper} strokeOpacity={a % 2 ? 0.03 : 0.07} />)}
      <Polygon points={[...samples.map((a) => at(a, 1.04)), ...[...samples].reverse().map((a) => at(a, -1.04))].join(" ")} fill="url(#band)" />
      {[-1.88, -1.04, 0, 1.04, 1.88].map((z) => (
        <Path key={z} d={path(z)} fill="none" stroke={line} strokeOpacity={z === 0 ? 0.75 : 0.35} strokeWidth={z === 0 ? 1.75 : 1.25} strokeDasharray={z === 0 ? undefined : "3 5"} />
      ))}
      <Path d={athlete.map(([a, z], i) => `${i ? "L" : "M"}${at(a, z)}`).join(" ")} fill="none" stroke="url(#trace)" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" />
      <G>
        {athlete.map(([a, z], i) => (
          <Circle key={a} cx={x(a)} cy={y(centile(a, z))} r={i === last ? 6 : 3.5} fill={i === last ? trace : colors.dark.canvas} stroke={trace} strokeWidth={2} />
        ))}
        <Circle cx={x(12.5)} cy={y(centile(12.5, 0.7))} r={14} fill="none" stroke={trace} strokeOpacity={0.4} />
      </G>
    </Svg>
  );
}
