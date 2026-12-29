/**
 * Next.js 16 vekili (eski adıyla middleware):
 * 1) Dil öneki (/tr, /en, … /ar) — next-intl.
 * 2) Oturum çerezi yoksa dil kökünde tanıtım sayfası (/tr adresinde kalır), öbür sayfalarda giriş sayfasına yönlendirme (yalnız kullanıcı deneyimi;
 *    asıl doğrulama sunucu düzeninde API'ye sorularak yapılır).
 * 3) İçerik güvenliği politikası: betikler yalnız bu isteğe özel nonce ile çalışır. Next.js nonce'u istek
 *    başlığındaki politikadan okur ve kendi betiklerine ekler; araya sokulan bir <script> çalışmaz.
 */
import { isLocale } from "@performetre/i18n";
import createMiddleware from "next-intl/middleware";
import { type NextRequest, NextResponse } from "next/server";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);
const PUBLIC_PATHS = new Set(["/login", "/invite", "/welcome", "/camera", "/figure"]);
const SESSION_COOKIES = ["__Host-pf_session", "pf_session"];

const isDev = process.env.NODE_ENV !== "production";

function contentSecurityPolicy(nonce: string): string {
  return [
    "default-src 'self'",
    // 'wasm-unsafe-eval': kamera ölçümünün WebAssembly dosyası (yalnız derlenmiş modül; metinden betik çalıştırmaz).
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' 'wasm-unsafe-eval'${isDev ? " 'unsafe-eval'" : ""}`,
    // Grafik çubuklarının genişliği style özniteliğiyle verilir (yalnız sayı).
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "media-src 'self' blob:", // kullanıcının cihazından seçtiği video
    "font-src 'self' data:",
    `connect-src 'self'${isDev ? " ws:" : ""}`,
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "object-src 'none'",
  ].join("; ");
}

export default function proxy(request: NextRequest) {
  const csp = contentSecurityPolicy(btoa(crypto.randomUUID()));
  request.headers.set("Content-Security-Policy", csp);
  const response = route(request);
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

function route(request: NextRequest): NextResponse {
  const [, root, ...tail] = request.nextUrl.pathname.split("/");
  const signedIn = SESSION_COOKIES.some((c) => request.cookies.has(c));
  if (isLocale(root) && !tail.join("") && !signedIn) {
    request.headers.set("X-NEXT-INTL-LOCALE", root);
    return NextResponse.rewrite(new URL(`/${root}/welcome`, request.url), { request: { headers: request.headers } });
  }
  const response = intl(request);
  if (response.headers.get("location")) return response; // dil yönlendirmesi önce

  const [, maybeLocale, ...rest] = request.nextUrl.pathname.split("/");
  if (!isLocale(maybeLocale)) return response;
  const path = `/${rest.join("/")}`.replace(/\/$/, "") || "/";

  if (!PUBLIC_PATHS.has(path) && !signedIn) {
    const url = new URL(`/${maybeLocale}/login`, request.url);
    if (path !== "/") url.searchParams.set("next", path);
    return NextResponse.redirect(url);
  }
  return response;
}

export const config = {
  // API, Next iç dosyaları ve statik dosyalar hariç her şey.
  matcher: ["/((?!api|_next|_vercel|.*\\..*).*)"],
};
