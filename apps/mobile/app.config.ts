import type { ExpoConfig } from "expo/config";
import { colors } from "@performetre/tokens";

/**
 * Sunucu adresi DERLEME anında verilir (`PERFORMETRE_API_URL`); kullanıcı değiştiremez.
 * Verilmezse müşteri demosu. Üretimde yalnız https.
 */
const apiUrl = (process.env.PERFORMETRE_API_URL ?? "https://performetre.vercel.app").replace(/\/$/, "");
const local = /^http:\/\/(localhost|127\.0\.0\.1|10\.0\.2\.2|192\.168\.)/.test(apiUrl);
if (!apiUrl.startsWith("https://") && !local) throw new Error("PERFORMETRE_API_URL https ile başlamalı");

const config: ExpoConfig = {
  name: "Performetre",
  slug: "performetre",
  scheme: "performetre",
  version: "0.1.0",
  orientation: "default",
  icon: "./assets/icon.png",
  userInterfaceStyle: "automatic",
  backgroundColor: colors.light.canvas,
  android: {
    // Mağazaya ilk yüklemeden sonra DEĞİŞTİRİLEMEZ; müşteri onaylamadan mağazaya yükleme yapılmaz.
    package: "com.performetre.app",
    versionCode: 1,
    // Sporcu verisi telefon yedeğine (Google Drive) gitmesin.
    allowBackup: false,
    // Kamerayla ölçüm: izin ancak ölçüm açılınca sorulur; görüntü telefonda işlenir (docs/MOBIL.md).
    permissions: ["android.permission.CAMERA"],
    blockedPermissions: ["android.permission.SYSTEM_ALERT_WINDOW", "android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE"],
    adaptiveIcon: { foregroundImage: "./assets/icon-foreground.png", monochromeImage: "./assets/icon-foreground.png", backgroundColor: colors.light.primary },
  },
  ios: {
    bundleIdentifier: "com.performetre.app",
    supportsTablet: true,
    infoPlist: {
      ITSAppUsesNonExemptEncryption: false,
      NSCameraUsageDescription: "Kamera yalnız sizin başlattığınız ölçümde kullanılır. Görüntü bu cihazda işlenir, kaydedilmez ve gönderilmez.",
    },
  },
  web: { bundler: "metro", output: "single" },
  plugins: [
    "expo-router",
    "expo-localization",
    "expo-secure-store",
    "expo-sqlite",
    "expo-sharing",
    ["expo-splash-screen", {
      image: "./assets/icon-foreground.png", imageWidth: 180, backgroundColor: colors.light.primary,
      dark: { image: "./assets/icon-foreground.png", backgroundColor: colors.dark.canvas },
    }],
    ["expo-build-properties", { android: { usesCleartextTraffic: local } }],
  ],
  experiments: { typedRoutes: false },
  extra: { apiUrl, supportsRTL: true },
};

export default config;
