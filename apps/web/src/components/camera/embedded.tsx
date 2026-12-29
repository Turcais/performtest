"use client";

import type { CameraSpec } from "@performetre/field/camera";
import { useEffect } from "react";
import { CameraMeasure } from "./camera-measure";

type Bridge = { ReactNativeWebView?: { postMessage(s: string): void } };

/** Telefon uygulamasının içindeki sayfa: onaylanan sayı uygulamaya iletilir, sayfa hiçbir şey saklamaz. */
export function EmbeddedCamera({ spec, theme }: { spec: CameraSpec; theme: "light" | "dark" | null }) {
  useEffect(() => { if (theme) document.documentElement.dataset.theme = theme; }, [theme]);
  return <CameraMeasure spec={spec} onUse={(r) => (window as Bridge).ReactNativeWebView?.postMessage(JSON.stringify({ type: "camera-result", ...r }))} />;
}
