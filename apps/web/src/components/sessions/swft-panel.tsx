"use client";

import { Minus, Plus, TriangleAlert } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { useCatalogText } from "@/components/work/catalog-text";
import { cn } from "@/lib/cn";
import { parseEntry } from "./queue";

// Değişken adları kimliktir (Türkçe kalır); ekrana c.name() ile yazılır.
const PERIODS = [1, 2, 3].map((n) => `Periyot ${n} Atış Sayısı`);
const HR0 = "HR0 (bpm)";
const HR1 = "HR1-dk (bpm)";
const DUMMY = "Manken Ağırlığı (kg)";

/** Marković protokolü (katalogdaki protokol tablosu): < 75 kg → 22, 75–89,99 → 27, ≥ 90 → 32 kg. */
export function dummyWeight(kg: number): number {
  return kg < 75 ? 22 : kg < 90 ? 27 : 32;
}

type Phase = { kind: "work" | "rest" | "recovery"; n: number; seconds: number };
const PHASES: Phase[] = [
  { kind: "work", n: 1, seconds: 30 }, { kind: "rest", n: 1, seconds: 20 },
  { kind: "work", n: 2, seconds: 30 }, { kind: "rest", n: 2, seconds: 20 },
  { kind: "work", n: 3, seconds: 30 }, { kind: "recovery", n: 3, seconds: 60 },
];

/** Geçen süreye göre evre ve kalan saniye; bittiyse null. */
export function phaseAt(elapsed: number): { phase: Phase; left: number } | null {
  let t = elapsed;
  for (const phase of PHASES) {
    if (t < phase.seconds) return { phase, left: Math.ceil(phase.seconds - t) };
    t -= phase.seconds;
  }
  return null;
}

function Timer({ onPhase }: { onPhase: (p: Phase | null) => void }) {
  const t = useTranslations();
  const [elapsed, setElapsed] = useState<number | null>(null);
  const started = useRef(0);
  const running = elapsed !== null && phaseAt(elapsed) !== null;
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setElapsed((performance.now() - started.current) / 1000), 200);
    return () => window.clearInterval(id);
  }, [running]);
  const now = elapsed === null ? null : phaseAt(elapsed);
  const key = now ? `${now.phase.kind}${now.phase.n}` : "";
  useEffect(() => {
    onPhase(now?.phase ?? null);
    if (key && "vibrate" in navigator) navigator.vibrate(200); // evre değişti: sahada ekrana bakmadan anlaşılır
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const label = elapsed === null
    ? t("swft.phase.ready")
    : !now ? t("swft.phase.done")
    : now.phase.kind === "work" ? t("swft.phase.work", { n: now.phase.n })
    : t(`swft.phase.${now.phase.kind}`);
  return (
    <section aria-label={t("swft.timer")} className={cn("flex flex-wrap items-center gap-4 rounded-lg border p-4", now?.phase.kind === "work" ? "border-primary bg-primary-soft" : "border-border bg-sunken/50")}>
      <span className="min-w-20 font-mono text-4xl font-semibold tabular" role="timer" aria-live="off" dir="ltr">{now ? now.left : elapsed === null ? 30 : 0}</span>
      <div className="min-w-40 flex-1">
        <p className="font-semibold" role="status">{label}</p>
        <p className="text-sm text-muted">{t("swft.timerHint")}</p>
      </div>
      <Button
        variant={running ? "secondary" : "primary"}
        onClick={() => {
          if (elapsed !== null) return setElapsed(null);
          started.current = performance.now();
          setElapsed(0);
        }}
      >
        {elapsed === null ? t("sessions.start") : t("sessions.reset")}
      </Button>
    </section>
  );
}

/** SWFT özel girişi (eski Test Uygula ekranı): atış sayaçları, evre zamanlayıcısı, manken önerisi, iki nabız. */
export function SwftPanel({ values, setValue, weight, onEnter }: {
  values: Record<string, string>; setValue: (v: string, value: string) => void; weight: number | null; onEnter: () => void;
}) {
  const t = useTranslations();
  const f = useFormatter();
  const c = useCatalogText();
  const [phase, setPhase] = useState<Phase | null>(null);
  const suggested = weight ? dummyWeight(weight) : null;
  const complete = [...PERIODS, HR0, HR1].every((v) => values[v]?.trim());

  const box = "h-16 w-full rounded-lg border border-border bg-surface px-3 text-center text-3xl font-semibold tabular text-fg shadow-xs focus-visible:border-primary focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-primary/20 aria-[invalid=true]:border-danger";
  const input = (v: string) => (
    <input
      inputMode="decimal"
      autoComplete="off"
      aria-label={c.name(v)}
      value={values[v] ?? ""}
      onChange={(e) => setValue(v, e.target.value)}
      onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); onEnter(); } }}
      aria-invalid={Number.isNaN(parseEntry(values[v])) || undefined}
      className={box}
    />
  );
  const step = (v: string, d: 1 | -1) => {
    const n = parseEntry(values[v]);
    setValue(v, String(Math.max(0, (n === null || Number.isNaN(n) ? 0 : n) + d)));
  };

  return (
    <div className="flex flex-col gap-5">
      {suggested ? (
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-info-soft p-3 text-sm">
          <span className="min-w-0 flex-1">{t("swft.dummy", { weight: f.number(weight!), dummy: suggested })}</span>
          <Button variant="secondary" onClick={() => setValue(DUMMY, String(suggested))}>{t("swft.dummyUse")}</Button>
        </div>
      ) : (
        <p className="flex items-start gap-2 rounded-lg bg-warning-soft p-3 text-sm">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />{t("swft.dummyUnknown")}
        </p>
      )}
      <Timer onPhase={setPhase} />
      <fieldset>
        <legend className="pb-2 text-sm font-medium">{t("swft.throws")}</legend>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {PERIODS.map((v, i) => (
            <div key={v} className={cn("flex flex-col gap-2 rounded-lg border p-3", phase?.kind === "work" && phase.n === i + 1 ? "border-primary bg-primary-soft" : "border-border")}>
              <p className="text-sm font-medium">{t("swft.period", { n: i + 1 })}</p>
              <div className="flex items-center gap-2">
                <Button variant="secondary" size="icon" className="shrink-0" onClick={() => step(v, -1)} aria-label={t("swft.subtract", { n: i + 1 })}><Minus aria-hidden="true" /></Button>
                {input(v)}
              </div>
              <Button size="lg" className="h-16 w-full" onClick={() => step(v, 1)} aria-label={t("swft.add", { n: i + 1 })}><Plus aria-hidden="true" />1</Button>
            </div>
          ))}
        </div>
      </fieldset>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[HR0, HR1, DUMMY].map((v) => (
          <div key={v} className="flex flex-col gap-1.5">
            <span className="text-sm font-medium" aria-hidden="true">{c.name(v)}</span>
            {input(v)}
          </div>
        ))}
      </div>
      {complete ? null : <p className="text-sm text-muted">{t("swft.partial")}</p>}
    </div>
  );
}
