"use client";

import { RefreshCw } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";

/** Sunucuya (API) ulaşılamıyor: 500 sayfası yerine ne olduğu ve ne yapılacağı. */
export function ServiceDown() {
  const t = useTranslations();
  return (
    <div className="flex flex-col gap-5">
      <Notice tone="warning">
        <p className="font-semibold">{t("errors.serviceDownTitle")}</p>
        <p className="mt-1">{t("errors.serviceDownBody")}</p>
      </Notice>
      <Button onClick={() => window.location.reload()}><RefreshCw aria-hidden="true" />{t("common.retry")}</Button>
    </div>
  );
}

export function ServiceDownPage() {
  return (
    <main className="flex min-h-dvh items-center justify-center p-6">
      <div className="w-full max-w-md"><ServiceDown /></div>
    </main>
  );
}
