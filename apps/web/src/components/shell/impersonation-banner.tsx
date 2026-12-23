"use client";

import { Eye } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";
import { useSessionUser } from "./session-context";

/** "Bu kullanıcı gibi gör" sürerken her sayfanın üstünde duran şerit: kimin gözü, kalan süre, bitirme. Kapatılamaz. */
export function ImpersonationBanner() {
  const t = useTranslations("impersonation");
  const user = useSessionUser();
  const showError = useApiErrorToast();
  const [busy, setBusy] = useState(false);
  const expires = user.impersonation ? new Date(user.impersonation.expires_at).getTime() : 0;
  const [now, setNow] = useState<number | null>(null); // sunucu ile tarayıcı saati farkı ilk çizimi bozmasın

  useEffect(() => {
    if (!expires) return;
    const tick = () => {
      setNow(Date.now());
      if (Date.now() >= expires) window.location.reload();
    };
    tick();
    const timer = setInterval(tick, 15_000);
    return () => clearInterval(timer);
  }, [expires]);

  if (!user.impersonation) return null;

  async function stop() {
    setBusy(true);
    try {
      await api.auth.stopImpersonation();
      // Önbellekte öbür kullanıcının görünümü kalmasın: tam yeniden yükleme.
      window.location.assign(`/${window.location.pathname.split("/")[1]}/admin/users`);
    } catch (e) {
      showError(e);
      setBusy(false);
    }
  }

  return (
    <section aria-label={t("label")} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b-2 border-warning bg-warning-soft px-4 py-2 text-sm text-warning sm:px-6">
      <Eye className="size-5 shrink-0" aria-hidden="true" />
      <p className="min-w-0 flex-1 basis-60">
        <strong className="font-semibold">{t.rich("title", { name: () => <bdi>{user.full_name}</bdi> })}</strong>{" "}
        {t("body", { admin: user.impersonation.admin_name })}
        {now !== null ? <> {t("remaining", { minutes: Math.max(1, Math.ceil((expires - now) / 60_000)) })}</> : null}
      </p>
      <Button variant="secondary" loading={busy} onClick={stop}>{t("stop")}</Button>
    </section>
  );
}
