/**
 * Next.js 16 vekili (eski adıyla middleware):
 * 1) Dil öneki (/tr, /en, … /ar) — next-intl.
 * 2) Oturum çerezi yoksa giriş sayfasına yönlendirme (yalnız kullanıcı deneyimi;
 *    asıl doğrulama sunucu düzeninde API'ye sorularak yapılır).
 */
import { isLocale } from "@performetre/i18n";
import createMiddleware from "next-intl/middleware";
import { type NextRequest, NextResponse } from "next/server";
import { routing } from "./i18n/routing";

const intl = createMiddleware(routing);
const PUBLIC_PATHS = new Set(["/login", "/invite"]);
const SESSION_COOKIES = ["__Host-pf_session", "pf_session"];

export default function proxy(request: NextRequest) {
  const response = intl(request);
  if (response.headers.get("location")) return response; // dil yönlendirmesi önce

  const [, maybeLocale, ...rest] = request.nextUrl.pathname.split("/");
  if (!isLocale(maybeLocale)) return response;
  const path = `/${rest.join("/")}`.replace(/\/$/, "") || "/";
  const hasSession = SESSION_COOKIES.some((c) => request.cookies.has(c));

  if (!PUBLIC_PATHS.has(path) && !hasSession) {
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
