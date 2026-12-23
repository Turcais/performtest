"use client";

import { createApiClient } from "@performetre/api-client";

function readCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

/** Tarayıcı istemcisi: aynı köken (/api → Next vekili), HttpOnly oturum çerezi + CSRF başlığı. */
export const api = createApiClient({
  baseUrl: "",
  auth: { kind: "cookie", getCsrfToken: () => readCookie("__Host-pf_csrf") ?? readCookie("pf_csrf") },
  onUnauthorized: () => {
    // Oturum başka yerden kapatıldıysa (çıkış, parola değişimi, admin iptali) giriş sayfasına.
    const locale = window.location.pathname.split("/")[1] || "tr";
    if (!window.location.pathname.endsWith("/login")) {
      const next = window.location.pathname.split("/").slice(2).join("/");
      window.location.assign(`/${locale}/login${next ? `?next=/${encodeURIComponent(next)}` : ""}`);
    }
  },
  onImpersonationEnded: () => window.location.reload(),
});
