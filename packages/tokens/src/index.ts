/**
 * Performetre tasarım token'ları — tek kaynak.
 *
 * Web (CSS değişkenleri, `scripts/build.ts` üretir) ve ileride React Native
 * (doğrudan bu nesneler) aynı değerleri kullanır. Renk değiştirmeden önce
 * `pnpm --filter @performetre/tokens test` kontrast denetimini çalıştırın.
 *
 * Dil: "bilimsel-premium" — sıcak grafit nötrler, petrol yeşili marka rengi,
 * yalnız vurgu için kehribar. Renk hiçbir zaman tek başına anlam taşımaz
 * (durumlar her zaman simge + sözcükle birlikte gösterilir).
 */

export const palette = {
  graphite: {
    0: "#FFFFFF",
    25: "#FBFBFA",
    50: "#F6F6F4",
    100: "#EEEEEB",
    200: "#E2E2DE",
    300: "#CBCBC5",
    400: "#A3A39C",
    500: "#7A7A72",
    600: "#5B5B54",
    700: "#43433E",
    800: "#2C2C29",
    850: "#222220",
    900: "#1A1A18",
    925: "#151514",
    950: "#0F0F0E",
  },
  petrol: {
    50: "#EEF7F6",
    100: "#D3ECE9",
    200: "#A7D8D3",
    300: "#6FBDB5",
    400: "#4FB3A9",
    500: "#17837A",
    600: "#0D6B64",
    700: "#0B5651",
    800: "#0B4542",
    900: "#0A3936",
    950: "#04201F",
  },
  amber: { 100: "#FBF0D9", 400: "#E8A83A", 600: "#935808", 900: "#3D2604" },
  green: { 100: "#DDF3E4", 400: "#5CC285", 600: "#12703A", 900: "#0B2E17" },
  red: { 100: "#FBE1E1", 400: "#F27A7F", 600: "#BE2830", 900: "#3B0D10" },
  blue: { 100: "#DFE9FA", 400: "#7FA7EC", 600: "#1F5FBF", 900: "#0D2347" },
} as const;

/** Anlamsal renkler; bileşenler yalnız bunları kullanır. */
export type SemanticColors = {
  canvas: string; // sayfa zemini
  surface: string; // kart, panel
  surfaceSunken: string; // girdi zemini, tablo başlığı
  surfaceRaised: string; // açılır menü, iletişim kutusu
  border: string;
  borderStrong: string;
  text: string;
  textMuted: string;
  textSubtle: string;
  primary: string;
  primaryHover: string;
  primaryText: string; // primary zemin üzerindeki yazı
  primarySoft: string; // seçili satır, rozet zemini
  primarySoftText: string;
  focusRing: string;
  accent: string; // yalnız vurgu (yıldız, öne çıkan değer)
  success: string;
  successSoft: string;
  warning: string;
  warningSoft: string;
  danger: string;
  dangerHover: string;
  dangerSoft: string;
  info: string;
  infoSoft: string;
  overlay: string;
};

const g = palette.graphite;
const p = palette.petrol;

export const colors: { light: SemanticColors; dark: SemanticColors } = {
  light: {
    canvas: g[25],
    surface: g[0],
    surfaceSunken: g[50],
    surfaceRaised: g[0],
    border: g[200],
    borderStrong: g[300],
    text: g[900],
    textMuted: g[600],
    textSubtle: "#6B6B64",
    primary: p[600],
    primaryHover: p[700],
    primaryText: g[0],
    primarySoft: p[50],
    primarySoftText: p[800],
    focusRing: p[500],
    accent: palette.amber[600],
    success: palette.green[600],
    successSoft: palette.green[100],
    warning: palette.amber[600],
    warningSoft: palette.amber[100],
    danger: palette.red[600],
    dangerHover: "#A21F27",
    dangerSoft: palette.red[100],
    info: palette.blue[600],
    infoSoft: palette.blue[100],
    overlay: "rgb(15 15 14 / 0.45)",
  },
  dark: {
    canvas: g[950],
    surface: g[925],
    surfaceSunken: g[900],
    surfaceRaised: g[850],
    border: g[800],
    borderStrong: g[700],
    text: "#EDEDEA",
    textMuted: "#B0B0A9",
    textSubtle: "#93938C",
    primary: p[400],
    primaryHover: p[300],
    primaryText: p[950],
    primarySoft: "#0E2A28",
    primarySoftText: p[200],
    focusRing: p[300],
    accent: palette.amber[400],
    success: palette.green[400],
    successSoft: palette.green[900],
    warning: palette.amber[400],
    warningSoft: palette.amber[900],
    danger: palette.red[400],
    dangerHover: "#F59599",
    dangerSoft: palette.red[900],
    info: palette.blue[400],
    infoSoft: palette.blue[900],
    overlay: "rgb(0 0 0 / 0.6)",
  },
};

/** Vurgu rengi seçenekleri (Sistem → Marka). Yönetici yalnız bunlardan seçer: her biri kontrast testinden geçer. */
export type AccentColors = Pick<SemanticColors, "primary" | "primaryHover" | "primaryText" | "primarySoft" | "primarySoftText" | "focusRing">;

const pickAccent = ({ primary, primaryHover, primaryText, primarySoft, primarySoftText, focusRing }: SemanticColors): AccentColors =>
  ({ primary, primaryHover, primaryText, primarySoft, primarySoftText, focusRing });

export const accents = {
  petrol: {
    light: pickAccent(colors.light),
    dark: pickAccent(colors.dark),
  },
  ocean: {
    light: { primary: "#0B5C8A", primaryHover: "#094A70", primaryText: "#FFFFFF", primarySoft: "#EAF4FA", primarySoftText: "#083B59", focusRing: "#2A7FB0" },
    dark: { primary: "#5DB1E0", primaryHover: "#8CC8EA", primaryText: "#03202F", primarySoft: "#0D2735", primarySoftText: "#B5DCF1", focusRing: "#8CC8EA" },
  },
  indigo: {
    light: { primary: "#4A4FB0", primaryHover: "#3B3F92", primaryText: "#FFFFFF", primarySoft: "#F0F0FA", primarySoftText: "#2D3073", focusRing: "#6468C8" },
    dark: { primary: "#9DA1F0", primaryHover: "#B9BCF5", primaryText: "#12133A", primarySoft: "#1D1E3F", primarySoftText: "#D3D5FA", focusRing: "#B9BCF5" },
  },
  plum: {
    light: { primary: "#8A3A78", primaryHover: "#702E61", primaryText: "#FFFFFF", primarySoft: "#FAF0F7", primarySoftText: "#56234B", focusRing: "#A85594" },
    dark: { primary: "#DE93CB", primaryHover: "#E9B3DB", primaryText: "#33102B", primarySoft: "#33172D", primarySoftText: "#F3D2EA", focusRing: "#E9B3DB" },
  },
  graphite: {
    light: { primary: "#43433E", primaryHover: "#2C2C29", primaryText: "#FFFFFF", primarySoft: "#EEEEEB", primarySoftText: "#2C2C29", focusRing: "#7A7A72" },
    dark: { primary: "#CBCBC5", primaryHover: "#E2E2DE", primaryText: "#1A1A18", primarySoft: "#2C2C29", primarySoftText: "#E2E2DE", focusRing: "#CBCBC5" },
  },
} as const satisfies Record<string, { light: AccentColors; dark: AccentColors }>;

export type AccentName = keyof typeof accents;

/**
 * Grafik kategorik renkleri (sıra önemlidir; ilk iki seri en ayırt edici).
 * Renk körlüğünde de ayrışsın diye parlaklıkları farklıdır; yine de
 * grafikler seri adını doğrudan etiketler, yalnız renge güvenmez.
 */
export const chart = {
  light: ["#0D6B64", "#C27C0E", "#4B5BD6", "#C2416A", "#5E7F1F", "#5C6B7A"],
  dark: ["#4FB3A9", "#E8A83A", "#8C97F0", "#EE7FA0", "#A3C460", "#9AA8B6"],
} as const;

/** Norm konumu (aralığın altında / içinde / üstünde) — daima simgeyle birlikte. */
export const normBands = {
  light: { below: "#935808", within: "#0D6B64", above: "#1F5FBF" },
  dark: { below: "#E8A83A", within: "#4FB3A9", above: "#7FA7EC" },
} as const;

/**
 * Test görselleri (katalog SVG'leri, eski Ölçüt sahneleri): sunucudaki SVG `var(--tg-ad, açık yedek)` kullanır.
 * Değerler eski uygulamanın paletidir (olcut/tema.py); "ikinci" yalnız İKİNCİ KİŞİ (partner, rakip) içindir.
 * İkinci satır hareket eden insan figürünün renkleridir (ten, saç, giysi); "golge" = uzak kol/bacak ve kıvrım.
 * Açık temanın değerleri API'deki yedeklerle aynı olmalı (apps/api/performetre_api/engine/body.py; testli).
 */
export const testVisual = {
  light: { murekkep: "#1B2430", su: "#3E8FB8", ikincil: "#5A6472", yuzey: "#FFFFFF", cizgi: "#DEDBD2", ana: "#1D4E89", ikinci: "#9A5B3F",
    ten: "#E3AE88", tengolge: "#C98F69", sac: "#3A2A22", forma: "#0F8A7E", formagolge: "#0B6B62", sort: "#26344A", sortgolge: "#1A2536", ayakkabi: "#E8EBEF", taban: "#D9660F", rakip: "#B4552D", rakipgolge: "#8E4020" },
  dark: { murekkep: "#E4E7EB", su: "#4C9CC4", ikincil: "#A7B0BC", yuzey: "#1B2129", cizgi: "#353D49", ana: "#5590D6", ikinci: "#D6926F",
    ten: "#E3AE88", tengolge: "#BD835E", sac: "#7A5846", forma: "#1FA89A", formagolge: "#167D73", sort: "#6680AB", sortgolge: "#4F658A", ayakkabi: "#E8EBEF", taban: "#EF8534", rakip: "#D0703F", rakipgolge: "#A4532B" },
} as const;

export const typography = {
  fontFamily: {
    sans: '"Inter Variable", "Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    arabic: '"IBM Plex Sans Arabic", "Noto Sans Arabic", "Inter Variable", system-ui, sans-serif',
    mono: 'ui-monospace, "SF Mono", "Cascadia Mono", "Roboto Mono", Menlo, monospace',
  },
  /** px; en küçük yazı 14 px (erişilebilirlik kuralı). */
  fontSize: {
    xs: [14, 20],
    sm: [15, 22],
    base: [16, 24],
    lg: [18, 28],
    xl: [20, 28],
    "2xl": [24, 32],
    "3xl": [30, 38],
    "4xl": [36, 44],
    "5xl": [48, 56],
  },
  fontWeight: { regular: 400, medium: 500, semibold: 600, bold: 700 },
  letterSpacing: { tight: "-0.02em", snug: "-0.01em", normal: "0", wide: "0.04em" },
} as const;

/** 4 px tabanlı boşluk ölçeği. */
export const spacing = {
  0: 0, 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40, 12: 48, 16: 64, 20: 80, 24: 96,
} as const;

export const radius = { sm: 6, md: 8, lg: 12, xl: 16, "2xl": 20, full: 9999 } as const;

export const shadow = {
  light: {
    xs: "0 1px 2px rgb(26 26 24 / 0.05)",
    sm: "0 1px 3px rgb(26 26 24 / 0.08), 0 1px 2px rgb(26 26 24 / 0.04)",
    md: "0 4px 12px rgb(26 26 24 / 0.08), 0 1px 3px rgb(26 26 24 / 0.05)",
    lg: "0 12px 32px rgb(26 26 24 / 0.12), 0 2px 6px rgb(26 26 24 / 0.05)",
  },
  dark: {
    xs: "0 1px 2px rgb(0 0 0 / 0.4)",
    sm: "0 1px 3px rgb(0 0 0 / 0.5)",
    md: "0 4px 12px rgb(0 0 0 / 0.5)",
    lg: "0 12px 32px rgb(0 0 0 / 0.6)",
  },
} as const;

export const motion = {
  duration: { fast: 120, base: 180, slow: 280 },
  easing: {
    standard: "cubic-bezier(0.2, 0, 0, 1)",
    emphasized: "cubic-bezier(0.3, 0, 0, 1.2)",
    exit: "cubic-bezier(0.4, 0, 1, 1)",
  },
} as const;

/** Erişilebilirlik alt sınırları (CLAUDE.md çalışma kuralları). */
export const a11y = {
  minFontPx: 14,
  minTouchTargetPx: 44,
  minContrast: 4.5,
} as const;

export const breakpoints = { sm: 640, md: 768, lg: 1024, xl: 1280, "2xl": 1536 } as const;
