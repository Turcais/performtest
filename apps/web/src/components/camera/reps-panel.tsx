"use client";

import { BONES, CAMERA_VERSION, RepCounter, type CameraResult, type Pose, type RepMode, type RepState } from "@performetre/field/camera";
import type { PoseLandmarker } from "@mediapipe/tasks-vision";
import { CameraIcon, Minus, Plus, RotateCcw, SwitchCamera, Volume2, VolumeX } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/cn";
import { createLandmarker, detect } from "./landmarker";

type Stage = "idle" | "loading" | "preview" | "countdown" | "running" | "done";
type Fault = "denied" | "missing" | "busy" | "insecure" | "failed";
const COUNTDOWN = 3;
/** Bundan yavaş işlemede hızlı tekrar kaçabilir (kare/sn). */
const SLOW_FPS = 9;

const faultOf = (e: unknown): Fault => {
  const name = e instanceof DOMException ? e.name : "";
  return name === "NotAllowedError" || name === "SecurityError" ? "denied" : name === "NotFoundError" || name === "OverconstrainedError" ? "missing" : name === "NotReadableError" || name === "AbortError" ? "busy" : "failed";
};

/** Canlı tekrar sayımı (şınav, mekik, barfiks). Süreli testte 3-2-1'den sonra süre başlar ve kendiliğinden biter. */
export function RepsPanel({ mode, seconds, onUse }: { mode: RepMode; seconds: number | null; onUse: (r: CameraResult) => void }) {
  const t = useTranslations("camera");
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const lm = useRef<PoseLandmarker | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const counter = useRef(new RepCounter(mode));
  const alive = useRef(true);
  const stageRef = useRef<Stage>("idle");
  const zero = useRef(0);
  const audio = useRef<AudioContext | null>(null);
  const lost = useRef(0);
  const [stage, setStageState] = useState<Stage>("idle");
  const [fault, setFault] = useState<Fault | null>(null);
  const [state, setState] = useState<RepState>(counter.current.state);
  const [clock, setClock] = useState(0);
  const [fps, setFps] = useState<number | null>(null);
  const [gap, setGap] = useState(0);
  const [value, setValue] = useState(0);
  const [facing, setFacing] = useState<"environment" | "user">("environment");
  const [mirrored, setMirrored] = useState(false);
  const [sound, setSound] = useState(true);
  const soundRef = useRef(sound);
  soundRef.current = sound;

  const setStage = (s: Stage) => { stageRef.current = s; setStageState(s); };

  const beep = useCallback((freq: number, len: number) => {
    const a = audio.current;
    if (!a || !soundRef.current) return;
    const o = a.createOscillator(), g = a.createGain();
    o.frequency.value = freq;
    g.gain.setValueAtTime(0.25, a.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, a.currentTime + len);
    o.connect(g).connect(a.destination);
    o.start();
    o.stop(a.currentTime + len);
  }, []);

  const stopStream = () => {
    stream.current?.getTracks().forEach((x) => x.stop());
    stream.current = null;
  };

  const finish = useCallback(() => {
    if (stageRef.current !== "running") return;
    beep(440, 0.6);
    setValue(counter.current.state.count);
    setGap(lost.current);
    setStage("done");
    stopStream();
  }, [beep]);

  // İşleme döngüsü: her yeni kamera karesinde bir kez.
  const loop = useCallback(() => {
    const v = video.current, c = canvas.current;
    if (!alive.current || !v || !c || !lm.current || !stream.current) return;
    const css = getComputedStyle(c), bone = css.getPropertyValue("--pf-accent").trim(), joint = css.getPropertyValue("--pf-surface").trim();
    let last = -1, before = performance.now(), avg = 0, uiAt = 0, shown = -1;
    const draw = (pose: Pose | null) => {
      const g = c.getContext("2d")!;
      if (c.width !== v.videoWidth) { c.width = v.videoWidth; c.height = v.videoHeight; }
      g.clearRect(0, 0, c.width, c.height);
      if (!pose) return;
      const k = c.height; // x en-boy oranıyla çarpılı: iki eksen de yükseklik birimiyle
      g.strokeStyle = bone; g.lineWidth = Math.max(3, k / 120); g.lineCap = "round";
      for (const [a, b] of BONES) {
        const p = pose[a]!, q = pose[b]!;
        if (p.v < 0.5 || q.v < 0.5) continue;
        g.beginPath(); g.moveTo(p.x * k, p.y * k); g.lineTo(q.x * k, q.y * k); g.stroke();
      }
      g.fillStyle = joint;
      for (const i of new Set(BONES.flat())) if (pose[i]!.v >= 0.5) { g.beginPath(); g.arc(pose[i]!.x * k, pose[i]!.y * k, k / 130, 0, 7); g.fill(); }
    };
    const step = () => {
      if (!alive.current || !stream.current || !lm.current || stageRef.current === "done") return;
      if (v.readyState >= 2 && v.currentTime !== last) {
        last = v.currentTime;
        const now = performance.now();
        let pose: Pose | null = null;
        try {
          pose = detect(lm.current, v, now);
        } catch {
          setFault("failed");
          stopStream();
          setStage("idle");
          return;
        }
        draw(pose);
        const dt = (now - before) / 1000;
        before = now;
        avg = avg ? avg * 0.92 + dt * 0.08 : dt;
        const s = counter.current.push(now / 1000, pose);
        if (stageRef.current === "running") {
          if (s.status === "no-person") lost.current += dt;
          if (s.count !== shown && s.count > 0) beep(880, 0.12);
          shown = s.count;
        }
        if (stageRef.current === "running" || now - uiAt > 150) { uiAt = now; setState(s); setFps(1 / avg); }
      }
      // Süre gerçek saatten; kamera yavaşlasa da test süresi değişmez.
      if (stageRef.current === "running") {
        const passed = (performance.now() - zero.current) / 1000;
        setClock(passed);
        if (seconds && passed >= seconds) return finish();
      }
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }, [beep, finish, seconds]);

  const open = useCallback(async (want: "environment" | "user") => {
    setFault(null);
    if (!navigator.mediaDevices?.getUserMedia) return setFault("insecure");
    setStage("loading");
    try {
      audio.current ??= new AudioContext();
      void audio.current.resume();
    } catch { /* ses olmadan sürer */ }
    stopStream();
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: want }, width: { ideal: 960 }, height: { ideal: 540 }, frameRate: { ideal: 30 } } });
      if (!alive.current) return s.getTracks().forEach((x) => x.stop());
      stream.current = s;
      s.getVideoTracks()[0]!.onended = () => { if (alive.current && stageRef.current !== "done") { stopStream(); setFault("busy"); setStage("idle"); } };
      setMirrored(s.getVideoTracks()[0]!.getSettings().facingMode === "user");
      const v = video.current!;
      v.srcObject = s;
      await v.play();
      lm.current ??= await createLandmarker("VIDEO");
      if (!alive.current) return;
      counter.current = new RepCounter(mode);
      setStage("preview");
      loop();
    } catch (e) {
      if (!alive.current) return;
      stopStream();
      setFault(faultOf(e));
      setStage("idle");
    }
  }, [loop, mode]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      stopStream();
      lm.current?.close();
      lm.current = null;
      void audio.current?.close();
      audio.current = null;
    };
  }, []);

  // Ekran ölçüm sırasında kapanmasın.
  const active = stage === "preview" || stage === "countdown" || stage === "running";
  useEffect(() => {
    if (!active || !("wakeLock" in navigator)) return;
    let lock: WakeLockSentinel | null = null, gone = false;
    void navigator.wakeLock.request("screen").then((l) => { if (gone) void l.release(); else lock = l; }).catch(() => undefined);
    return () => { gone = true; void lock?.release(); };
  }, [active]);

  const start = () => {
    counter.current = new RepCounter(mode);
    lost.current = 0;
    setState(counter.current.state);
    setClock(0);
    const go = () => {
      if (!alive.current || !stream.current) return;
      if (stageRef.current !== "countdown" && stageRef.current !== "preview") return;
      zero.current = performance.now();
      // Geri sayımda yatıp hazırlanırken yapılan hareket sayılmasın.
      counter.current = new RepCounter(mode);
      beep(1200, 0.35);
      setStage("running");
    };
    if (!seconds) return go();
    setStage("countdown");
    let n = COUNTDOWN;
    setClock(n);
    beep(660, 0.12);
    const id = window.setInterval(() => {
      if (!alive.current || stageRef.current !== "countdown") return window.clearInterval(id);
      n--;
      if (n > 0) { setClock(n); beep(660, 0.12); return; }
      window.clearInterval(id);
      go();
    }, 1000);
  };

  const flip = () => {
    const next = facing === "environment" ? "user" : "environment";
    setFacing(next);
    void open(next);
  };

  if (stage === "done")
    return (
      <div className="flex flex-col gap-5">
        <div className="flex items-center justify-center gap-4" role="group" aria-label={t("reps.count")}>
          <Button variant="secondary" size="icon" aria-label={t("reps.less")} disabled={value <= 0} onClick={() => setValue(value - 1)}><Minus aria-hidden="true" /></Button>
          <p className="min-w-32 text-center" role="status">
            <span className="block text-6xl font-semibold tabular">{value}</span>
            <span className="text-sm text-muted">{t("reps.unit", { count: value })}</span>
          </p>
          <Button variant="secondary" size="icon" aria-label={t("reps.more")} onClick={() => setValue(value + 1)}><Plus aria-hidden="true" /></Button>
        </div>
        {state.incomplete ? <Notice tone="info">{t("reps.incomplete", { count: state.incomplete })} {t(`reps.rule.${mode}`)}</Notice> : null}
        {gap > 1 ? <Notice tone="warning">{t("reps.gap", { seconds: Math.round(gap) })}</Notice> : null}
        {fps && fps < SLOW_FPS ? <Notice tone="warning">{t("reps.slow")}</Notice> : null}
        <p className="text-sm text-muted">{t("reps.confirm")}</p>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="secondary" size="lg" onClick={() => void open(facing)}><RotateCcw aria-hidden="true" />{t("again")}</Button>
          <Button size="lg" onClick={() => onUse({ value, method: { by: "camera", version: CAMERA_VERSION, fps: fps ? Math.round(fps) : null, error: null, adjusted: value !== state.count } })}>{t("use", { value })}</Button>
        </div>
      </div>
    );

  const left = seconds ? Math.max(0, seconds - clock) : clock;
  return (
    <div className="flex flex-col gap-4">
      <div className={cn("relative aspect-[4/3] max-h-[60dvh] w-full overflow-hidden rounded-xl bg-black", !active && stage !== "loading" && "hidden")}>
        <video ref={video} muted playsInline className={cn("absolute inset-0 size-full object-contain", mirrored && "-scale-x-100")} aria-label={t("preview")} />
        <canvas ref={canvas} className={cn("absolute inset-0 size-full object-contain", mirrored && "-scale-x-100")} aria-hidden="true" />
        {stage === "loading" ? <p className="absolute inset-0 flex items-center justify-center gap-3 bg-black/70 text-white" role="status"><Spinner className="size-5" />{t("loading")}</p> : null}
        {stage === "countdown" ? <p className="absolute inset-0 flex items-center justify-center bg-black/40 text-8xl font-semibold text-white tabular" role="timer">{clock}</p> : null}
        {stage === "running" ? (
          <div className="absolute inset-x-3 top-3 flex items-start justify-between gap-3">
            <p className="rounded-xl bg-black/75 px-5 py-2 text-6xl font-semibold leading-none text-white tabular" aria-label={t("reps.count")}>{state.count}</p>
            <p className="rounded-xl bg-black/75 px-4 py-2 text-2xl font-semibold text-white tabular" role="timer" dir="ltr">{Math.floor(left / 60)}:{String(Math.floor(seconds ? Math.ceil(left) % 60 : left % 60)).padStart(2, "0")}</p>
          </div>
        ) : null}
        {active && stage !== "countdown" ? (
          <p className="absolute inset-x-3 bottom-3 rounded-lg bg-black/75 px-3 py-2 text-center text-sm font-medium text-white" role="status">
            {state.status === "ok" ? t("status.ok") : state.status === "no-person" ? t("status.no-person") : t(`status.position.${mode}`)}
          </p>
        ) : null}
      </div>
      {active && fps && fps < SLOW_FPS ? <Notice tone="warning">{t("reps.slow")}</Notice> : null}
      {stage === "idle" ? (
        <>
          <ol className="flex list-decimal flex-col gap-1.5 ps-5 text-sm">
            <li>{t(`setup.${mode}`)}</li>
            <li>{t("setup.steady")}</li>
            <li>{seconds ? t("setup.timed", { seconds }) : t("setup.untimed")}</li>
          </ol>
          <p className="text-sm text-muted">{t(`reps.rule.${mode}`)}</p>
          {fault ? <Notice tone="danger">{t(`fault.${fault}`)}</Notice> : null}
          <Button size="lg" onClick={() => void open(facing)}><CameraIcon aria-hidden="true" />{t("open")}</Button>
        </>
      ) : null}
      {active ? (
        <div className="flex flex-wrap items-center gap-2">
          {stage === "running"
            ? <Button size="lg" variant="danger" className="grow" onClick={finish}>{t("finish")}</Button>
            : <Button size="lg" className="grow" disabled={stage === "countdown"} onClick={start}>{seconds ? t("startTimed", { seconds }) : t("start")}</Button>}
          <Button variant="secondary" size="icon" className="size-12" aria-pressed={sound} aria-label={t("sound")} onClick={() => setSound(!sound)}>{sound ? <Volume2 aria-hidden="true" /> : <VolumeX aria-hidden="true" />}</Button>
          {stage === "preview" ? <Button variant="secondary" size="icon" className="size-12" aria-label={t("flip")} onClick={flip}><SwitchCamera aria-hidden="true" /></Button> : null}
        </div>
      ) : null}
    </div>
  );
}
