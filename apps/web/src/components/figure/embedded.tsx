"use client";

import type { CatalogVisual } from "@performetre/api-client";
import { useEffect, useState } from "react";
import { FigurePlayer, supports3d } from "./figure-player";

interface Command { stage: NonNullable<CatalogVisual["stage"]>; animated: boolean; run: number }
type Bridge = { ReactNativeWebView?: { postMessage(s: string): void }; performetreFigure?: (c: Command) => void };

const tell = (type: "ready" | "shown" | "ended" | "failed") => (window as Bridge).ReactNativeWebView?.postMessage(JSON.stringify({ type: `figure-${type}` }));

/**
 * Sahne yalnız uygulamanın sayfa içinde çağırdığı işlevle gelir. `message` olayı bilerek dinlenmez: başka bir sitenin
 * açtığı pencereye ileti yollayıp buraya işaretleme sokması mümkün olmasın.
 */
export function EmbeddedFigure({ theme }: { theme: "light" | "dark" | null }) {
  const [command, setCommand] = useState<Command | null>(null);
  useEffect(() => { if (theme) document.documentElement.dataset.theme = theme; }, [theme]);
  useEffect(() => {
    if (!supports3d()) { tell("failed"); return; }
    (window as Bridge).performetreFigure = setCommand;
    tell("ready");
    return () => { delete (window as Bridge).performetreFigure; };
  }, []);
  return (
    <main className="min-h-dvh bg-[var(--tg-yuzey)]">
      {command ? <FigurePlayer {...command} onReady={() => tell("shown")} onEnd={() => tell("ended")} onFail={() => tell("failed")} /> : null}
    </main>
  );
}
