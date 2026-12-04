import path from "node:path";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

// Tarayıcı API'ye aynı kökenden (/api/*) ulaşır; Next.js isteği API sunucusuna iletir.
// Böylece oturum çerezi birinci taraf kalır ve CORS gerekmez.
const API_INTERNAL_URL = process.env.PERFORMETRE_API_INTERNAL_URL ?? "http://127.0.0.1:8000";
const isDev = process.env.NODE_ENV !== "production";

const csp = [
  "default-src 'self'",
  // Next.js satır içi başlatma betikleri için 'unsafe-inline' gerekir (nonce tabanlı CSP Faz 6'da).
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self'${isDev ? " ws:" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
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
  transpilePackages: ["@performetre/api-client", "@performetre/i18n", "@performetre/tokens"],
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_INTERNAL_URL}/api/:path*` }];
  },
};

export default withNextIntl(config);
