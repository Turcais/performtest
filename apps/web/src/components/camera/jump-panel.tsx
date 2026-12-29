"use client";

import {
  CAMERA_VERSION, GOOD_JUMP_FPS, J, MIN_JUMP_FPS, findFlight, gravityCheck, jumpError, jumpHeight, median, readVideoTiming, refineEdge,
  type CameraResult, type Flight, type PoseSample,
} from "@performetre/field/camera";
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, FileVideo, Maximize, RotateCcw, ZoomIn } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { createLandmarker, detect } from "./landmarker";

/** Bundan uzun video işlenmez (sn; ağır çekimde videonun kendi süresi). */
const MAX_SECONDS = 90;
const SPEEDS = [1, 2, 4, 8] as const;
type Edge = "takeoff" | "landing";
type Focus = { x: number; y: number; size: number };
type Clip = { url: string; times: number[]; slow: number | null; frames: Record<Edge, number>; found: boolean; focus: Record<Edge, Focus> | null };

const once = (el: HTMLElement, ev: string, ms: number) => new Promise<void>((ok, no) => {
  const id = setTimeout(() => done(new Error("timeout")), ms);
  const yes = () => done(), bad = () => done(new Error("media"));
  const done = (e?: Error) => { clearTimeout(id); el.removeEventListener(ev, yes); el.removeEventListener("error", bad); if (e) no(e); else ok(); };
  el.addEventListener(ev, yes);
  el.addEventListener("error", bad);
});

/** Kareye gider ve o karenin gerçekten çizilmesini bekler. */
async function seek(v: HTMLVideoElement, t: number) {
  const target = Math.min(Math.max(0, t), Math.max(0, v.duration - 1e-4));
  if (Math.abs(v.currentTime - target) < 1e-6 && v.readyState >= 2) return;
  const wait = once(v, "seeked", 8000);
  v.currentTime = target;
  await wait;
}

/** Dosya başlığı okunamazsa kare aralığı kısa bir oynatmayla ölçülür. */
async function measureTimes(v: HTMLVideoElement): Promise<number[] | null> {
  if (!("requestVideoFrameCallback" in v)) return null;
  const at: number[] = [];
  let on = true;
  const next = () => v.requestVideoFrameCallback((_, m) => { at.push(m.mediaTime); if (on) next(); });
  next();
  v.playbackRate = 0.25;
  await v.play();
  await new Promise((r) => setTimeout(r, 1500));
  on = false;
  v.pause();
  v.playbackRate = 1;
  const gaps = at.slice(1).map((x, i) => x - at[i]!).filter((x) => x > 1e-4);
  if (gaps.length < 8) return null;
  const step = median(gaps);
  return Array.from({ length: Math.floor(v.duration / step) }, (_, i) => i * step);
}

/** Uçuş süresinden sıçrama yüksekliği: ağır çekim video seçilir, kalkış ve iniş kareleri önerilir, antrenör onaylar. */
export function JumpPanel({ onUse }: { onUse: (r: CameraResult) => void }) {
  const t = useTranslations("camera");
  const f = useFormatter();
  const video = useRef<HTMLVideoElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const alive = useRef(true);
  const job = useRef(0);
  const [progress, setProgress] = useState<number | null>(null);
  const [fault, setFault] = useState<"open" | "long" | "timing" | null>(null);
  const [clip, setClip] = useState<Clip | null>(null);
  const [suggested, setSuggested] = useState<Record<Edge, number> | null>(null);
  const [zoom, setZoom] = useState(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  useEffect(() => () => { if (clip) URL.revokeObjectURL(clip.url); }, [clip?.url]); // eslint-disable-line react-hooks/exhaustive-deps

  const pick = async (file: File) => {
    const mine = ++job.current, stale = () => !alive.current || job.current !== mine;
    const v = video.current!, url = URL.createObjectURL(file);
    const fail = (x: typeof fault) => { URL.revokeObjectURL(url); if (!stale()) { setFault(x); setProgress(null); } };
    setFault(null);
    setClip(null);
    setProgress(0);
    try {
      const ready = once(v, "loadeddata", 20_000);
      v.src = url;
      v.load();
      await ready;
      if (!Number.isFinite(v.duration) || !v.videoWidth) return fail("open");
    } catch {
      return fail("open");
    }
    if (v.duration > MAX_SECONDS) return fail("long");
    const header = await readVideoTiming(file);
    let times: number[] | null = header?.times ?? null;
    try {
      times ??= await measureTimes(v);
    } catch {
      times = null;
    }
    if (!times || times.length < 10) return fail("timing");
    if (stale()) return URL.revokeObjectURL(url);
    const all = times, frame = median(all.slice(1).map((x, i) => x - all[i]!));
    const near = (x: number) => { let a = 0, b = all.length - 1; while (a < b) { const m = (a + b) >> 1; if (all[m]! < x) a = m + 1; else b = m; } return a; };
    let found: { flight: Flight; frames: Record<Edge, number>; focus: Record<Edge, Focus>; slow: number | null } | null = null;
    let lm: Awaited<ReturnType<typeof createLandmarker>> | null = null;
    try {
      lm = await createLandmarker("IMAGE");
      const read = async (i: number): Promise<PoseSample> => {
        await seek(v, all[i]! + frame / 2);
        if (stale()) throw new Error("stale");
        return { t: all[i]!, pose: detect(lm!, v) };
      };
      const series = async (from: number, to: number, count: number, a: number, b: number) => {
        const n = Math.max(1, Math.min(count, to - from + 1)), out: PoseSample[] = [];
        for (let q = 0; q < n; q++) {
          out.push(await read(Math.round(from + ((to - from) * q) / Math.max(1, n - 1))));
          setProgress(a + ((b - a) * (q + 1)) / n);
        }
        return out;
      };
      const last = all.length - 1;
      // 1) Bütün video seyrek; 2) havadaki bölüm (yer çekimi denetimi); 3) iki kenar kare kare.
      const flight = findFlight(await series(0, last, Math.min(240, Math.max(60, Math.round(v.duration * 25))), 0, 0.55));
      if (flight) {
        const a = near(flight.from), b = near(flight.to);
        const gravity = gravityCheck(await series(a, b, 20, 0.55, 0.65), flight);
        const real = header?.captureFps && header.captureFps * frame > 1.3 ? Math.round(header.captureFps * frame) : null;
        const slow = real && (SPEEDS as readonly number[]).includes(real) ? real : (gravity?.slowdown ?? (1 / frame >= GOOD_JUMP_FPS ? 1 : null));
        // Kenarın çevresinde gerçek zamanda ±0,1 sn; seyrek örnek aralığından dar olamaz.
        const half = Math.min(45, Math.max(Math.ceil((0.09 * (slow ?? 1)) / frame), Math.ceil(last / 240) + 3));
        const edge = async (e: Edge, c: number, p: number) => {
          const from = Math.max(0, c - half), to = Math.min(last, c + half), s = await series(from, to, to - from + 1, p, p + 0.17);
          const i = refineEdge(s, e, flight) ?? Math.min(half, s.length - 1), pose = s[i]?.pose;
          const l = pose?.[J.toeL]?.x ?? 0.5, r = pose?.[J.toeR]?.x ?? 0.5, x = (l + r) / 2, size = Math.min(1, Math.max(flight.body * 0.55, Math.abs(l - r) * 1.3));
          return { frame: from + i, focus: { x, y: flight.ground - size * 0.25, size } };
        };
        const up = await edge("takeoff", a, 0.65), down = await edge("landing", b, 0.82);
        if (down.frame > up.frame) found = { flight, frames: { takeoff: up.frame, landing: down.frame }, focus: { takeoff: up.focus, landing: down.focus }, slow };
      }
    } catch {
      if (stale()) return URL.revokeObjectURL(url);
      // Model açılamadı ya da kare okunamadı: kareler elle seçilir, ölçüm yine yapılabilir.
    } finally {
      lm?.close();
    }
    if (stale()) return URL.revokeObjectURL(url);
    const frames = found?.frames ?? { takeoff: Math.round(all.length / 3), landing: Math.round((2 * all.length) / 3) };
    setSuggested(found ? frames : null);
    setZoom(!!found);
    setClip({ url, times: all, slow: found?.slow ?? (1 / frame >= GOOD_JUMP_FPS ? 1 : null), frames, found: !!found, focus: found?.focus ?? null });
    setProgress(null);
  };

  const ask = () => picker.current?.click();
  let body;
  if (progress !== null)
    body = (
      <div className="flex flex-col gap-3 py-8" role="status">
        <p className="text-center font-medium">{t("jump.analysing")}</p>
        <div className="h-2 overflow-hidden rounded-full bg-sunken" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)} aria-label={t("jump.analysing")}>
          <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${Math.round(progress * 100)}%` }} />
        </div>
      </div>
    );
  else if (clip) {
    const frame = median(clip.times.slice(1).map((x, i) => x - clip.times[i]!)), base = 1 / frame;
    const fps = clip.slow ? base * clip.slow : null;
    const flight = clip.slow ? (clip.times[clip.frames.landing]! - clip.times[clip.frames.takeoff]!) / clip.slow : 0;
    const h = jumpHeight(flight), err = fps ? jumpError(flight, 1 / fps) : 0;
    const problem = !fps ? "speed" : fps < MIN_JUMP_FPS - 1 ? "tooSlow" : flight <= 0 ? "order" : h > 120 || h < 2 ? "range" : null;
    const move = (e: Edge, i: number) => setClip({ ...clip, frames: { ...clip.frames, [e]: Math.max(0, Math.min(clip.times.length - 1, i)) } });
    const value = Math.round(h * 10) / 10;
    body = (
      <div className="flex flex-col gap-5">
        <p className="text-sm">{clip.found ? t("jump.review") : t("jump.manual")}</p>
        <Frames clip={clip} video={video} zoom={zoom && !!clip.focus} onMove={move} />
        {clip.focus ? <Button variant="ghost" className="self-start" onClick={() => setZoom(!zoom)}>{zoom ? <Maximize aria-hidden="true" /> : <ZoomIn aria-hidden="true" />}{t(zoom ? "jump.whole" : "jump.feet")}</Button> : null}
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("jump.speed")}
          <select value={clip.slow ?? ""} onChange={(e) => setClip({ ...clip, slow: Number(e.target.value) || null })} className="h-12 rounded-md border border-border bg-surface px-3 text-base font-normal">
            {clip.slow ? null : <option value="">{t("jump.speedAsk")}</option>}
            {SPEEDS.map((k) => <option key={k} value={k}>{t(k === 1 ? "jump.speedReal" : "jump.speedSlow", { fps: f.number(Math.round(base * k)), times: k })}</option>)}
          </select>
          <span className="font-normal text-muted">{t("jump.speedHint")}</span>
        </label>
        {problem ? <Notice tone={problem === "speed" ? "info" : "danger"}>{t(`jump.problem.${problem}`)}</Notice> : (
          <div className="rounded-xl bg-sunken p-4 text-center" role="status">
            <p className="text-5xl font-semibold tabular">{f.number(value, { minimumFractionDigits: 1 })} <span className="text-2xl">cm</span></p>
            <p className="mt-1 text-sm text-muted">{t("jump.detail", { error: f.number(err, { maximumFractionDigits: 1, minimumFractionDigits: 1 }), ms: f.number(Math.round(flight * 1000)), fps: f.number(Math.round(fps!)) })}</p>
          </div>
        )}
        {!problem && fps! < GOOD_JUMP_FPS - 5 ? <Notice tone="warning">{t("jump.coarse")}</Notice> : null}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="secondary" size="lg" onClick={ask}><RotateCcw aria-hidden="true" />{t("jump.other")}</Button>
          <Button size="lg" disabled={!!problem} onClick={() => onUse({
            value, method: {
              by: "camera", version: CAMERA_VERSION, fps: Math.round(fps!), error: Math.round(err * 10) / 10,
              adjusted: !suggested || suggested.takeoff !== clip.frames.takeoff || suggested.landing !== clip.frames.landing,
            },
          })}>{t("use", { value: `${f.number(value, { minimumFractionDigits: 1 })} cm` })}</Button>
        </div>
      </div>
    );
  } else
    body = (
      <div className="flex flex-col gap-4">
        <ol className="flex list-decimal flex-col gap-1.5 ps-5 text-sm">
          <li>{t("jump.step1")}</li>
          <li>{t("jump.step2")}</li>
          <li>{t("jump.step3")}</li>
          <li>{t("jump.step4")}</li>
        </ol>
        <p className="text-sm text-muted">{t("jump.why")}</p>
        {fault ? <Notice tone="danger">{t(`jump.fault.${fault}`)}</Notice> : null}
        <Button size="lg" onClick={ask}><FileVideo aria-hidden="true" />{t("jump.pick")}</Button>
      </div>
    );
  return (
    <>
      <input ref={picker} type="file" accept="video/*" className="sr-only" tabIndex={-1} aria-hidden="true"
        onChange={(e) => { const x = e.target.files?.[0]; e.target.value = ""; if (x) void pick(x); }} />
      {/* Kareler bu videodan çizilir; bazı telefonlar gizli videoda kare çözmediği için ekranda 1 px olarak durur. */}
      <video ref={video} muted playsInline preload="auto" className="pointer-events-none absolute size-px opacity-0" aria-hidden="true" tabIndex={-1} />
      {body}
    </>
  );
}

/** Kalkış ve iniş kareleri yan yana; altlarındaki düğmelerle bir ya da on kare ileri-geri. */
function Frames({ clip, video, zoom, onMove }: { clip: Clip; video: React.RefObject<HTMLVideoElement | null>; zoom: boolean; onMove: (e: Edge, i: number) => void }) {
  const t = useTranslations("camera.jump");
  const left = useRef<HTMLCanvasElement>(null), right = useRef<HTMLCanvasElement>(null);
  const shown = useRef("");
  const busy = useRef(false);
  const want = useRef({ clip, zoom });
  want.current = { clip, zoom };

  // Tek video iki kareyi sırayla çizer; art arda basışta yalnız son istenen kareler çizilir.
  const paint = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      for (let guard = 0; guard < 400; guard++) {
        const { clip: c, zoom: z } = want.current, v = video.current;
        const key = `${c.url}|${z}|${c.frames.takeoff}|${c.frames.landing}`;
        if (!v || !left.current || key === shown.current) break;
        const [, , a, b] = shown.current.split("|"), same = shown.current.startsWith(`${c.url}|${z}|`);
        for (const [e, el, old] of [["takeoff", left.current, a], ["landing", right.current, b]] as const) {
          if (!el || (same && old === String(c.frames[e]))) continue;
          const half = ((c.times[1] ?? 0.03) - (c.times[0] ?? 0)) / 2;
          await seek(v, c.times[c.frames[e]]! + half);
          const w = v.videoWidth, h = v.videoHeight, foc = z ? c.focus?.[e] : null, g = el.getContext("2d")!;
          const s = foc ? foc.size * h : Math.max(w, h);
          const sx = foc ? foc.x * h - s / 2 : (w - s) / 2, sy = foc ? foc.y * h - s / 2 : (h - s) / 2;
          g.fillStyle = "#000";
          g.fillRect(0, 0, el.width, el.height);
          g.drawImage(v, sx, sy, s, s, 0, 0, el.width, el.height);
        }
        shown.current = key;
      }
    } catch {
      // Kare çözülemedi: bir sonraki basışta yeniden denenir.
    } finally {
      busy.current = false;
    }
  }, [video]);
  useEffect(() => { void paint(); }, [paint, clip, zoom]);

  return (
    <div className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2">
      {(["takeoff", "landing"] as const).map((e) => {
        const i = clip.frames[e], step = Math.max(1, Math.round(clip.times.length / 60));
        return (
          <figure key={e} className="flex flex-col gap-2">
            <figcaption className="text-sm font-medium">{t(e)}</figcaption>
            <canvas ref={e === "takeoff" ? left : right} width={480} height={480} role="img" aria-label={t(`${e}Frame`, { frame: i + 1 })} className="aspect-square w-full rounded-lg bg-black" data-frame={i} />
            <div className="flex items-center justify-between gap-1" dir="ltr">
              <Button variant="secondary" size="icon" aria-label={t("back10")} onClick={() => onMove(e, i - 10)}><ChevronsLeft aria-hidden="true" /></Button>
              <Button variant="secondary" size="icon" aria-label={t("back1")} onClick={() => onMove(e, i - 1)}><ChevronLeft aria-hidden="true" /></Button>
              <Button variant="secondary" size="icon" aria-label={t("next1")} onClick={() => onMove(e, i + 1)}><ChevronRight aria-hidden="true" /></Button>
              <Button variant="secondary" size="icon" aria-label={t("next10")} onClick={() => onMove(e, i + 10)}><ChevronsRight aria-hidden="true" /></Button>
            </div>
            <input type="range" min={0} max={clip.times.length - 1} step={clip.found ? 1 : step} value={i} aria-label={t("slider")} dir="ltr" className="h-11 w-full accent-[var(--pf-primary)]" onChange={(ev) => onMove(e, Number(ev.target.value))} />
          </figure>
        );
      })}
    </div>
  );
}
