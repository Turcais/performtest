"use client";

import type { CameraResult, CameraSpec } from "@performetre/field/camera";
import { ShieldCheck } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { JumpPanel } from "./jump-panel";
import { RepsPanel } from "./reps-panel";

/** Kamerayla ölçüm: web'de pencere içinde, telefonda uygulamanın açtığı sayfada aynı bileşen. Sporcu bilgisi almaz. */
export function CameraMeasure({ spec, onUse }: { spec: CameraSpec; onUse: (r: CameraResult) => void }) {
  const t = useTranslations("camera");
  // Sunucudan gelen sayfada betik yüklenmeden basılan düğme boşa gider: hazır olana kadar pasif.
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  return (
    <div className="relative flex flex-col gap-5">
      <fieldset disabled={!ready} className="contents">
        {spec.mode === "jump" ? <JumpPanel onUse={onUse} /> : <RepsPanel mode={spec.mode} seconds={spec.seconds} onUse={onUse} />}
      </fieldset>
      <div className="flex flex-col gap-1.5 border-t border-border pt-4 text-sm text-muted">
        <p className="flex items-start gap-2"><ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{t("privacy")}</p>
        <p>{t("trial")}</p>
      </div>
    </div>
  );
}
