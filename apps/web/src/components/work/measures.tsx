"use client";

import type { AthleteResult } from "@performetre/api-client";
import { Camera } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCatalogText } from "./catalog-text";
import { useMeasureFormat } from "./common";

export function CameraBadge() {
  const t = useTranslations("camera");
  return (
    <span title={t("badgeHint")} className="ms-1.5 inline-flex items-center gap-1 rounded-full bg-sunken px-2 py-0.5 align-middle text-xs font-medium text-muted">
      <Camera className="size-3.5" aria-hidden="true" />{t("badge")}
    </span>
  );
}

/** Kaydın değerleri; kamerayla ölçülen değerin yanında kamera işareti. */
export function MeasureList({ measures, methods }: { measures: Record<string, unknown>; methods?: AthleteResult["methods"] }) {
  const c = useCatalogText();
  const num = useMeasureFormat();
  return (
    <ul className="flex flex-col gap-0.5 text-sm">
      {Object.entries(measures).map(([k, v]) => (
        <li key={k}><span className="text-muted">{c.name(k)}:</span> <span className="tabular">{num(v)}</span>{methods?.[k] ? <CameraBadge /> : null}</li>
      ))}
    </ul>
  );
}
