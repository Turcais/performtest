"use client";

import { TriangleAlert } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/misc";

/** Beklenmeyen hata: ham hata sayfası yerine kullanıcının dilinde açıklama. Ayrıntı sunucu günlüğündedir. */
export default function ErrorPage() {
  const t = useTranslations();
  return (
    <div className="flex min-h-[60dvh] items-center justify-center">
      <EmptyState
        icon={<TriangleAlert />}
        title={t("errors.unexpectedTitle")}
        description={t("errors.common_internal")}
        action={<Button variant="secondary" onClick={() => window.location.reload()}>{t("common.retry")}</Button>}
      />
    </div>
  );
}
