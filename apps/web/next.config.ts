import path from "node:path";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

// Tarayıcı API'ye aynı kökenden (/api/*) ulaşır; Next.js isteği API sunucusuna iletir.
// Böylece oturum çerezi birinci taraf kalır ve CORS gerekmez.
const API_INTERNAL_URL = process.env.PERFORMETRE_API_INTERNAL_URL ?? "http://127.0.0.1:8000";
const isDev = process.env.NODE_ENV !== "production";

// Sayfaların CSP'si istek başına nonce ile `src/proxy.ts`'te verilir. Vekilin dışında kalan yollar (noktalı adresler:
// statik dosyalar, bulunamayan dosya sayfası) için betiğe hiç izin vermeyen sabit politika.
const STATIC_CSP = "default-src 'self'; script-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
  + "font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(self), microphone=(), geolocation=(), payment=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  ...(isDev ? [] : [{ key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" }]),
];

// Monorepo kökü: standalone çıktısı paylaşılan paketleri (packages/*) de izlesin.
const workspaceRoot = path.join(import.meta.dirname, "../..");

const config: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: workspaceRoot,
  turbopack: { root: workspaceRoot },
  poweredByHeader: false,
  // Next.js 16'nın uygulama klasörüne AGENTS.md yazmasını kapat.
  agentRules: false,
  experimental: { agentUpgrade: false },
  reactStrictMode: true,
  transpilePackages: ["@performetre/api-client", "@performetre/field", "@performetre/i18n", "@performetre/tokens"],
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      { source: "/:file(.*\\..*)", headers: [{ key: "Content-Security-Policy", value: STATIC_CSP }] },
      { source: "/figure/:file(.*\\.(?:bin|webp))", headers: [{ key: "Cache-Control", value: "public, max-age=604800, stale-while-revalidate=2592000" }] },
      // Kamera modeli ve çalıştırma dosyası büyüktür (~20 MB): bir kez iner, haftada bir denetlenir.
      { source: "/camera/:file(.*\\.(?:task|wasm|js))", headers: [{ key: "Cache-Control", value: "public, max-age=604800, stale-while-revalidate=2592000" }] },
    ];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_INTERNAL_URL}/api/:path*` }];
  },
};

export default withNextIntl(config);
