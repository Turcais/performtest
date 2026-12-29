"use client";

import type { CatalogVisual } from "@performetre/api-client";
import { useEffect, useRef, useState } from "react";

type StageData = NonNullable<CatalogVisual["stage"]>;
type StageModule = typeof import("./stage");
type Stage = InstanceType<StageModule["Stage"]>;

/** Model bu sürede gelmezse (yavaş bağlantı) düz çizim gösterilir. */
const PATIENCE_MS = 12_000;

export function supports3d(): boolean {
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2", { failIfMajorPerformanceCaveat: false });
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
    return !!gl;
  } catch { return false; }
}

const LAYER = "[&_svg]:block [&_svg]:h-auto [&_svg]:w-full";

/**
 * Üç boyutlu test görseli: arka çizim, sporcu (tuval), ön çizim ve yazılar üst üste. Saat, arka çizimin kendi SVG
 * saatidir; eşya ile sporcu bu yüzden hep aynı andadır. Çizilemezse `onFail` ile düz SVG'ye dönülür.
 */
export function FigurePlayer({ stage, animated, run, onReady, onEnd, onFail }: { stage: StageData; animated: boolean; run: number; onReady?: () => void; onEnd?: () => void; onFail: () => void }) {
  const host = useRef<HTMLDivElement>(null);
  const back = useRef<HTMLDivElement>(null);
  const engine = useRef<Stage | null>(null);
  const [ready, setReady] = useState(false);
  const [theme, setTheme] = useState(0);
  const callbacks = useRef({ onReady, onEnd, onFail });
  useEffect(() => { callbacks.current = { onReady, onEnd, onFail }; });

  useEffect(() => {
    let alive = true;
    const fail = () => { if (alive) { alive = false; callbacks.current.onFail(); } };
    const timer = window.setTimeout(fail, PATIENCE_MS);
    const canvas = document.createElement("canvas");
    canvas.style.cssText = "display:block;width:100%;height:100%";
    canvas.addEventListener("webglcontextlost", fail);
    void (async () => {
      try {
        const m = await import("./stage");
        const model = await m.loadModel();
        if (!alive) return;
        window.clearTimeout(timer);
        engine.current = new m.Stage(canvas, model);
        host.current?.append(canvas);
        setReady(true);
        callbacks.current.onReady?.();
      } catch { fail(); }
    })();
    return () => {
      alive = false;
      window.clearTimeout(timer);
      engine.current?.dispose();
      engine.current = null;
      canvas.remove();
      setReady(false);
    };
  }, []);

  useEffect(() => {
    const bump = () => setTheme((n) => n + 1);
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const watch = new MutationObserver(bump);
    watch.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-theme", "style"] });
    media.addEventListener("change", bump);
    return () => { watch.disconnect(); media.removeEventListener("change", bump); };
  }, []);

  const moving = animated && ready;
  const scene = moving ? stage.moving : stage.still;
  const key = `${moving ? "m" : "s"}${run}`;

  useEffect(() => {
    const e = engine.current, box = host.current;
    if (!ready || !e || !box) return;
    const css = getComputedStyle(box);
    e.setFigures(scene.figures as Parameters<Stage["setFigures"]>[0], stage.duration, (n) => css.getPropertyValue(`--tg-${n}`).trim());
    const clock = back.current?.querySelector("svg");
    let frame = 0, last = -1;
    const draw = () => {
      const t = moving && clock ? Math.min(1, clock.getCurrentTime() / stage.duration) : 1;
      const { width, height } = box.getBoundingClientRect();
      if (width > 0) e.render(width, height, t);
      return t;
    };
    const loop = () => {
      const t = draw();
      if (t >= 1 && last < 1 && moving) { callbacks.current.onEnd?.(); last = 1; return; }
      last = t;
      frame = requestAnimationFrame(loop);
    };
    if (moving) frame = requestAnimationFrame(loop); else draw();
    const size = new ResizeObserver(() => { if (!moving || last >= 1) draw(); });
    size.observe(box);
    return () => { cancelAnimationFrame(frame); size.disconnect(); };
  }, [ready, scene, moving, run, theme, stage.duration]);

  return (
    <div className="relative" dir="ltr" aria-hidden="true" data-figure={ready ? "ready" : "loading"}>
      <div key={`b${key}`} ref={back} className={LAYER} dangerouslySetInnerHTML={{ __html: scene.back }} />
      <div ref={host} className="absolute inset-0" />
      <div key={`f${key}`} className={`absolute inset-0 ${LAYER}`} dangerouslySetInnerHTML={{ __html: scene.front }} />
    </div>
  );
}
