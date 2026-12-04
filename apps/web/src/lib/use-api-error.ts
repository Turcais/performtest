"use client";

import { ApiError } from "@performetre/api-client";
import { useTranslations } from "next-intl";
import { useCallback } from "react";
import { toast } from "sonner";
import { errorKey } from "./errors";

/** Hata bildirimini kullanıcının dilinde gösterir; destek için istek kimliğini ekler. */
export function useApiErrorToast() {
  const t = useTranslations("errors");
  return useCallback(
    (e: unknown) => {
      const description = e instanceof ApiError && e.requestId ? t("requestId", { id: e.requestId }) : undefined;
      toast.error(t(errorKey(e)), { description });
    },
    [t],
  );
}
