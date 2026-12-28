import Svg, { Circle, Path, Rect } from "react-native-svg";
import { useTheme } from "@/lib/theme";

/** Performetre işareti (web ile aynı çizim). */
export function LogoMark({ size = 32 }: { size?: number }) {
  const { c } = useTheme();
  return (
    <Svg width={size} height={size} viewBox="0 0 32 32" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Rect width={32} height={32} rx={8} fill={c.primary} />
      <Path d="M7 24.5h18M9 24.5v-2M13 24.5v-2M17 24.5v-2M21 24.5v-2" stroke={c.primaryText} strokeOpacity={0.35} strokeWidth={1.5} strokeLinecap="round" />
      <Path d="M7.5 19.5c3.2 0 4.3-1.6 6-5s3.4-6 9.5-6" fill="none" stroke={c.primaryText} strokeWidth={2.25} strokeLinecap="round" />
      <Circle cx={23} cy={8.5} r={2.6} fill={c.accent} stroke={c.primaryText} strokeWidth={1.5} />
    </Svg>
  );
}
