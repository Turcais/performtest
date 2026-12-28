import { typography } from "@performetre/tokens";
import type { ReactNode } from "react";
import {
  ActivityIndicator, Platform, Pressable, StyleSheet, Text as RNText, TextInput, View,
  type PressableProps, type StyleProp, type TextInputProps, type TextProps, type TextStyle, type ViewStyle,
} from "react-native";
import { useLang } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";

/**
 * Temel bileşenler. Kurallar (CLAUDE.md): yazı ≥ 14, dokunma alanı ≥ 44, renk yalnız token'dan, durum rengi her
 * zaman sözcük ya da simgeyle birlikte, kenar boşlukları mantıksal (start/end) — Arapçada kendiliğinden döner.
 */
export type Weight = keyof typeof typography.fontWeight;
type Size = keyof typeof typography.fontSize;
export type Tone = "text" | "muted" | "subtle" | "primary" | "danger" | "warning" | "success" | "info" | "onPrimary" | "onSoft";

const INTER: Record<Weight, string> = { regular: "Inter-Regular", medium: "Inter-Medium", semibold: "Inter-SemiBold", bold: "Inter-Bold" };
const ARABIC: Record<Weight, string> = { regular: "Plex-Regular", medium: "Plex-Medium", semibold: "Plex-SemiBold", bold: "Plex-Bold" };

export function useFont() {
  const { lang } = useLang();
  return (w: Weight = "regular"): string => (lang === "ar" ? ARABIC : INTER)[w];
}
export function useTone() {
  const { c } = useTheme();
  return (t: Tone): string => ({
    text: c.text, muted: c.textMuted, subtle: c.textSubtle, primary: c.primary, danger: c.danger, warning: c.warning,
    success: c.success, info: c.info, onPrimary: c.primaryText, onSoft: c.primarySoftText,
  })[t];
}

export function T({ size = "sm", weight = "regular", tone = "text", tabular, center, style, ...props }: TextProps & {
  size?: Size; weight?: Weight; tone?: Tone; tabular?: boolean; center?: boolean;
}) {
  const font = useFont();
  const color = useTone();
  const { lang } = useLang();
  const [fontSize, lineHeight] = typography.fontSize[size];
  // Latin harfli ad Arapça ekranda da satır başında durur. Telefonda "left" yazım yönüyle kendisi döner, tarayıcıda dönmez.
  const start = Platform.OS === "web" && lang === "ar" ? "right" : "left";
  return (
    <RNText
      maxFontSizeMultiplier={size === "xs" || size === "sm" || size === "base" ? 1.6 : 1.3}
      {...props}
      style={[
        { fontFamily: font(weight), fontSize, lineHeight, color: color(tone), textAlign: start },
        tabular ? styles.tabular : null, center ? styles.center : null, style,
      ]}
    />
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";
type IconType = React.ComponentType<{ size?: number; color?: string; strokeWidth?: number }>;

export function Icon({ of: Of, size = 20, tone = "muted", flip }: { of: IconType; size?: number; tone?: Tone; flip?: boolean }) {
  const color = useTone();
  const { lang } = useLang();
  // Yön bildiren simgeler (ok, geri) sağdan sola yazımda aynalanır.
  return (
    <View style={flip && lang === "ar" ? styles.mirror : null} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Of size={size} color={color(tone)} strokeWidth={2} />
    </View>
  );
}

export function Button({ title, icon, iconEnd, variant = "primary", size = "md", loading, disabled, flipIcon, style, ...props }: Omit<PressableProps, "style" | "children"> & {
  title: string; icon?: IconType; iconEnd?: IconType; variant?: Variant; size?: "md" | "lg"; loading?: boolean; flipIcon?: boolean; style?: StyleProp<ViewStyle>;
}) {
  const { c } = useTheme();
  const off = disabled || loading;
  const tone: Tone = variant === "primary" ? "onPrimary" : variant === "danger" ? "danger" : variant === "ghost" ? "primary" : "text";
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityState={{ disabled: !!off, busy: !!loading }}
      disabled={off}
      {...props}
      style={({ pressed }) => [
        styles.button, size === "lg" ? styles.buttonLg : null,
        variant === "primary" ? { backgroundColor: pressed ? c.primaryHover : c.primary }
          : variant === "ghost" ? { backgroundColor: pressed ? c.surfaceSunken : "transparent" }
          : { backgroundColor: pressed ? c.surfaceSunken : c.surface, borderWidth: 1, borderColor: variant === "danger" ? c.danger : c.borderStrong },
        disabled ? styles.disabled : null, style,
      ]}
    >
      {loading ? <ActivityIndicator size="small" color={variant === "primary" ? c.primaryText : c.textMuted} /> : icon ? <Icon of={icon} tone={tone} flip={flipIcon} /> : null}
      <T weight="semibold" tone={tone} size={size === "lg" ? "base" : "sm"} center style={styles.shrink}>{title}</T>
      {iconEnd && !loading ? <Icon of={iconEnd} tone={tone} flip /> : null}
    </Pressable>
  );
}

export function IconButton({ icon, label, tone = "text", flip, disabled, onPress, style }: {
  icon: IconType; label: string; tone?: Tone; flip?: boolean; disabled?: boolean; onPress: () => void; style?: StyleProp<ViewStyle>;
}) {
  const { c } = useTheme();
  return (
    <Pressable
      accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [styles.iconButton, { backgroundColor: pressed ? c.surfaceSunken : "transparent" }, disabled ? styles.disabled : null, style]}
    >
      <Icon of={icon} tone={tone} size={22} flip={flip} />
    </Pressable>
  );
}

export function Card({ children, style, padded = true }: { children: ReactNode; style?: StyleProp<ViewStyle>; padded?: boolean }) {
  const { c } = useTheme();
  return <View style={[styles.card, { backgroundColor: c.surface, borderColor: c.border }, padded ? styles.cardPad : null, style]}>{children}</View>;
}

/** Bölüm başlığı + içerik. */
export function Section({ title, action, children, gap = 12 }: { title: string; action?: ReactNode; children: ReactNode; gap?: number }) {
  return (
    <View style={{ gap }}>
      <View style={styles.sectionHead}>
        <T size="lg" weight="semibold" accessibilityRole="header" style={styles.flex}>{title}</T>
        {action}
      </View>
      {children}
    </View>
  );
}

export function Field({ label, hint, error, required, children }: { label: string; hint?: string; error?: string; required?: boolean; children: ReactNode }) {
  return (
    <View style={styles.field}>
      <T weight="medium">{label}{required ? <T weight="medium" tone="danger"> *</T> : null}</T>
      {children}
      {error ? <T size="xs" tone="danger" accessibilityLiveRegion="polite" role="alert">{error}</T> : hint ? <T size="xs" tone="muted">{hint}</T> : null}
    </View>
  );
}

export function useInputStyle(invalid?: boolean): TextStyle {
  const { c } = useTheme();
  const font = useFont();
  const { lang } = useLang();
  return {
    minHeight: 48, borderWidth: 1, borderColor: invalid ? c.danger : c.borderStrong, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10,
    backgroundColor: c.surface, color: c.text, fontFamily: font("regular"), fontSize: 16, textAlign: lang === "ar" ? "right" : "left",
  };
}

export function Input({ invalid, ltr, style, ...props }: TextInputProps & { invalid?: boolean; ltr?: boolean }) {
  const { c, scheme } = useTheme();
  const base = useInputStyle(invalid);
  return (
    <TextInput
      placeholderTextColor={c.textSubtle} selectionColor={c.primary} keyboardAppearance={scheme} maxFontSizeMultiplier={1.6}
      aria-invalid={invalid || undefined}
      {...props}
      style={[base, ltr ? styles.ltr : null, style]}
    />
  );
}

export function Badge({ children, tone = "neutral", icon }: { children: string; tone?: "neutral" | "primary" | "warning" | "success" | "danger" | "info"; icon?: IconType }) {
  const { c } = useTheme();
  const bg = { neutral: c.surfaceSunken, primary: c.primarySoft, warning: c.warningSoft, success: c.successSoft, danger: c.dangerSoft, info: c.infoSoft }[tone];
  const fg: Tone = { neutral: "muted", primary: "onSoft", warning: "warning", success: "success", danger: "danger", info: "info" }[tone] as Tone;
  return (
    <View style={[styles.badge, { backgroundColor: bg }]}>
      {icon ? <Icon of={icon} size={14} tone={fg} /> : null}
      <T size="xs" weight="medium" tone={fg} style={styles.shrink}>{children}</T>
    </View>
  );
}

export function Banner({ tone, icon, children, actions }: { tone: "warning" | "danger" | "info" | "success"; icon: IconType; children: ReactNode; actions?: ReactNode }) {
  const { c } = useTheme();
  const bg = { warning: c.warningSoft, danger: c.dangerSoft, info: c.infoSoft, success: c.successSoft }[tone];
  return (
    <View style={[styles.banner, { backgroundColor: bg }]} role={tone === "danger" ? "alert" : undefined} accessibilityLiveRegion="polite">
      <View style={styles.bannerRow}>
        <Icon of={icon} tone={tone} />
        <View style={styles.flex}>{typeof children === "string" ? <T>{children}</T> : children}</View>
      </View>
      {actions ? <View style={styles.actions}>{actions}</View> : null}
    </View>
  );
}

export function Empty({ icon, title, body, action }: { icon?: IconType; title: string; body?: string; action?: ReactNode }) {
  return (
    <View style={styles.empty}>
      {icon ? <Icon of={icon} size={32} tone="subtle" /> : null}
      <T size="base" weight="semibold" center>{title}</T>
      {body ? <T tone="muted" center style={styles.emptyBody}>{body}</T> : null}
      {action}
    </View>
  );
}

/** Seçilebilir hap: seçili olan hem dolgu hem kalın yazı hem erişilebilirlik durumuyla belli. */
export function Chip({ label, selected, onPress, disabled, role = "button" }: { label: string; selected?: boolean; onPress: () => void; disabled?: boolean; role?: "button" | "radio" | "tab" | "checkbox" }) {
  const { c } = useTheme();
  return (
    <Pressable
      accessibilityRole={role} accessibilityLabel={label} disabled={disabled} onPress={onPress}
      accessibilityState={role === "radio" || role === "checkbox" ? { checked: !!selected, disabled: !!disabled } : { selected: !!selected, disabled: !!disabled }}
      style={({ pressed }) => [styles.chip, {
        borderColor: selected ? c.primary : c.borderStrong,
        backgroundColor: selected ? c.primarySoft : pressed ? c.surfaceSunken : c.surface,
      }, disabled ? styles.disabled : null]}
    >
      <T weight={selected ? "semibold" : "regular"} tone={selected ? "onSoft" : "text"}>{label}</T>
    </Pressable>
  );
}

/** Dokunulabilir liste satırı (en az 56 yüksek). */
export function Row({ title, subtitle, start, end, onPress, label, first }: {
  title: string; subtitle?: string | null; start?: ReactNode; end?: ReactNode; onPress?: () => void; label?: string; first?: boolean;
}) {
  const { c } = useTheme();
  const body = (
    <>
      {start}
      <View style={styles.flex}>
        <T size="base" weight="medium">{title}</T>
        {subtitle ? <T tone="muted">{subtitle}</T> : null}
      </View>
      {end}
    </>
  );
  const line = first ? null : { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: c.borderStrong };
  if (!onPress) return <View style={[styles.row, line]}>{body}</View>;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label ?? [title, subtitle].filter(Boolean).join(", ")} onPress={onPress}
      style={({ pressed }) => [styles.row, line, pressed ? { backgroundColor: c.surfaceSunken } : null]}>
      {body}
    </Pressable>
  );
}

export function Loading({ label }: { label?: string }) {
  const { c } = useTheme();
  return <View style={styles.loading} accessibilityLabel={label} accessibilityRole="progressbar"><ActivityIndicator size="large" color={c.primary} /></View>;
}

/** Ad baş harfleri. */
export function Avatar({ name }: { name: string }) {
  const { c } = useTheme();
  const letters = name.split(/\s+/).filter(Boolean).map((w) => w[0]!).filter((_, i, a) => i === 0 || i === a.length - 1).join("").toLocaleUpperCase("tr");
  return <View style={[styles.avatar, { backgroundColor: c.primarySoft }]} accessibilityElementsHidden importantForAccessibility="no-hide-descendants"><T weight="semibold" tone="onSoft" size="xs">{letters}</T></View>;
}

const styles = StyleSheet.create({
  tabular: { fontVariant: ["tabular-nums"] },
  center: { textAlign: "center" },
  mirror: { transform: [{ scaleX: -1 }] },
  flex: { flex: 1, minWidth: 0 },
  shrink: { flexShrink: 1 },
  disabled: { opacity: 0.45 },
  ltr: { textAlign: "left", writingDirection: "ltr" },
  button: { minHeight: 48, borderRadius: 10, paddingHorizontal: 16, paddingVertical: 8, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  buttonLg: { minHeight: 56, borderRadius: 12 },
  iconButton: { width: 48, height: 48, borderRadius: 10, alignItems: "center", justifyContent: "center" },
  card: { borderWidth: 1, borderRadius: 14, overflow: "hidden" },
  cardPad: { padding: 16, gap: 12 },
  sectionHead: { flexDirection: "row", alignItems: "center", gap: 12 },
  field: { gap: 6 },
  badge: { flexDirection: "row", alignItems: "center", gap: 4, borderRadius: 6, paddingHorizontal: 8, paddingVertical: 2, alignSelf: "flex-start" },
  banner: { borderRadius: 12, padding: 14, gap: 12 },
  bannerRow: { flexDirection: "row", gap: 10 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  empty: { alignItems: "center", gap: 10, paddingVertical: 36, paddingHorizontal: 20 },
  emptyBody: { maxWidth: 360 },
  chip: { minHeight: 44, borderRadius: 22, borderWidth: 1, paddingHorizontal: 16, alignItems: "center", justifyContent: "center" },
  row: { minHeight: 60, paddingHorizontal: 16, paddingVertical: 10, flexDirection: "row", alignItems: "center", gap: 12 },
  loading: { flex: 1, minHeight: 160, alignItems: "center", justifyContent: "center" },
  avatar: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
});
