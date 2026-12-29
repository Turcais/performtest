"use client";

import type { Athlete, CatalogTest, NoteTag, PlausibilityWarning } from "@performetre/api-client";
import { ArrowLeft, ArrowRight, Camera, ChevronDown, CircleCheck, CircleDot, CircleMinus, Circle, Flag, RotateCcw, SkipForward, TimerReset, TriangleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { CameraBadge } from "@/components/work/measures";
import { fullName, useMeasureFormat, useWarningText } from "@/components/work/common";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import {
  NOTE_TAGS, advance, cellMethods, cellState, cellValues, currentCell, parseEntry, queue, stepBack, textOptions, toApiValues,
  withMeasured, withNote, withState, withValues, type Cell, type Payload,
} from "@performetre/field";
import { cameraSpec, type CameraResult } from "@performetre/field/camera";
import { CameraMeasure } from "@/components/camera/camera-measure";
import { useSessionUser } from "@/components/shell/session-context";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { SwftPanel } from "./swft-panel";

type Update = (fn: (p: Payload) => Payload) => void;
type Ctx = {
  payload: Payload; update: Update; tests: Record<string, CatalogTest>; athletes: Record<string, Athlete>; measuredOn: string;
};

function decimalSep(locale: string) {
  return (1.5).toLocaleString(locale).includes(",") ? "," : ".";
}

/** Kamerayla ölçüm penceresi: `variable` doluyken açık. */
function CameraDialog({ test, variable, person, onUse, onClose }: { test: string; variable: string | null; person: string; onUse: (r: CameraResult) => void; onClose: () => void }) {
  const t = useTranslations();
  const c = useCatalogText();
  const spec = variable ? cameraSpec(test, variable) : null;
  return (
    <Dialog open={!!spec} onOpenChange={(open) => { if (!open) onClose(); }}>
      {spec && variable ? (
        <DialogContent persistent className="max-h-[96dvh] max-w-2xl" closeLabel={t("common.close")} title={t(`camera.title.${spec.mode}`)} description={`${person}, ${c.name(variable)}`}>
          <CameraMeasure spec={spec} onUse={onUse} />
        </DialogContent>
      ) : null}
    </Dialog>
  );
}

/** Kronometre: başlat/durdur/sıfırla; "Değere aktar" süreyi (sn, 2 ondalık) seçili alana yazar. */
function Stopwatch({ onUse }: { onUse: (seconds: string) => void }) {
  const t = useTranslations("sessions");
  const locale = useLocale();
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const started = useRef(0);
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setElapsed(performance.now() - started.current), 31);
    return () => window.clearInterval(id);
  }, [running]);
  const toggle = () => {
    if (running) {
      setElapsed(performance.now() - started.current);
      setRunning(false);
    } else {
      started.current = performance.now() - elapsed;
      setRunning(true);
    }
  };
  const secs = elapsed / 1000;
  const shown = `${Math.floor(secs / 60)}:${(secs % 60).toFixed(2).padStart(5, "0")}`;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-sunken/50 p-2">
      <span className="min-w-28 px-2 font-mono text-2xl tabular" role="timer" aria-live="off" dir="ltr">{shown}</span>
      <Button variant={running ? "danger" : "primary"} onClick={toggle} className="min-w-24">{running ? t("stop") : t("start")}</Button>
      <Button variant="ghost" size="icon" disabled={running || !elapsed} onClick={() => setElapsed(0)} aria-label={t("reset")}><TimerReset aria-hidden="true" /></Button>
      <Button variant="secondary" disabled={running || !elapsed} onClick={() => onUse(secs.toFixed(2).replace(".", decimalSep(locale)))}>{t("useTime")}</Button>
    </div>
  );
}

function NoteEditor({ payload, update, cell }: { payload: Payload; update: Update; cell: Cell }) {
  const t = useTranslations("sessions");
  const note = payload.notes?.[cell.athlete]?.[cell.test] ?? { tags: [], text: "" };
  const tags = (note.tags ?? []) as NoteTag[];
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="pb-1 text-sm font-medium">{t("note")} <span className="font-normal text-muted">({t("optional")})</span></legend>
      <div className="flex flex-wrap gap-2">
        {NOTE_TAGS.map((tag) => {
          const on = tags.includes(tag);
          return (
            <button
              key={tag}
              type="button"
              aria-pressed={on}
              onClick={() => update((p) => withNote(p, cell, { tags: on ? tags.filter((x) => x !== tag) : NOTE_TAGS.filter((x) => x === tag || tags.includes(x)), text: note.text ?? "" }))}
              className={cn("min-h-11 rounded-full border px-4 text-sm", on ? "border-primary bg-primary-soft font-medium text-on-primary-soft" : "border-border bg-surface hover:bg-sunken")}
            >
              {t(`noteTag.${tag}`)}
            </button>
          );
        })}
      </div>
      <Input
        value={note.text ?? ""}
        maxLength={500}
        placeholder={t("notePlaceholder")}
        aria-label={t("noteText")}
        onChange={(e) => update((p) => withNote(p, cell, { tags, text: e.target.value }))}
      />
    </fieldset>
  );
}

/** Sıradaki kipi (eski 38b): ekranda tek sporcu, tek test; büyük alanlar; karşılaştırma gösterilmez. */
export function NextMode({ payload, update, tests, athletes, measuredOn, onFinish }: Ctx & { onFinish: () => void }) {
  const c = useCatalogText();
  const t = useTranslations();
  const num = useMeasureFormat();
  const warnText = useWarningText();
  const cell = currentCell(payload);
  const [message, setMessage] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<PlausibilityWarning[] | null>(null);
  const [derived, setDerived] = useState<Record<string, unknown>>({});
  const [checking, setChecking] = useState(false);
  const features = useSessionUser().features;
  const locale = useLocale();
  const [camera, setCamera] = useState<string | null>(null);
  const focused = useRef<string | null>(null);
  const firstInput = useRef<HTMLInputElement>(null);
  const cellKey = cell ? `${cell.test}::${cell.athlete}` : "";

  useEffect(() => {
    setMessage(null);
    setWarnings(null);
    setDerived({});
    setCamera(null);
    focused.current = null;
    firstInput.current?.focus();
  }, [cellKey]);

  const variables = cell ? (tests[cell.test]?.variables ?? []) : [];
  const values = cell ? cellValues(payload, cell) : {};

  // Otomatik (türetilen) değerler: yazmayı bırakınca sunucudan; ağ yoksa gösterilmez, kayıt etkilenmez.
  const valuesKey = JSON.stringify(values);
  useEffect(() => {
    if (!cell) return;
    const parsed = toApiValues(values, variables);
    if (!parsed) return setDerived({});
    const id = window.setTimeout(() => {
      api.athletes.evaluate(cell.athlete, { test_name: cell.test, measured_on: measuredOn, values: parsed })
        .then((r) => setDerived(r.derived ?? {}))
        .catch(() => setDerived({}));
    }, 600);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cellKey, valuesKey, measuredOn]);

  if (!cell) {
    const absent = queue(payload).filter((c) => cellState(payload, c) === "absent").length;
    return (
      <Card>
        <CardContent className="flex flex-col items-center gap-4 py-12 text-center">
          <CircleCheck className="size-10 text-success" aria-hidden="true" />
          <p className="text-lg font-semibold">{t("sessions.allDone")}</p>
          {absent ? <p className="text-sm text-muted">{t("sessions.absentCount", { count: absent })}</p> : null}
          <p className="max-w-md text-sm text-muted">{t("sessions.allDoneHint")}</p>
          <Button size="lg" onClick={onFinish}><Flag aria-hidden="true" />{t("sessions.checkAndSave")}</Button>
        </CardContent>
      </Card>
    );
  }

  const here: Cell = cell;
  const athlete = athletes[cell.athlete];
  const testIndex = payload.tests.indexOf(cell.test);
  const doneHere = payload.athletes.filter((a) => cellState(payload, { test: cell.test, athlete: a })).length;
  const q = queue(payload);
  const qi = q.findIndex((c) => c.test === cell.test && c.athlete === cell.athlete);
  const setValue = (v: string, value: string) => update((p) => withValues(p, here, { ...cellValues(p, here), [v]: value }));
  const methods = cellMethods(payload, here);
  const measured = (v: string, r: CameraResult) => {
    update((p) => withMeasured(p, here, v, String(r.value).replace(".", decimalSep(locale)), r.method));
    setMessage(null);
    setWarnings(null);
    setCamera(null);
  };
  const numeric = variables.filter((v) => !textOptions(v));
  const choice = variables.filter((v) => textOptions(v));

  const special = tests[cell.test]?.entry === "swft";

  const complete = () => update((p) => advance(p, here, "done"));

  async function next() {
    setMessage(null);
    if (numeric.some((v) => Number.isNaN(parseEntry(values[v])))) return setMessage(t("sessions.notANumber"));
    if (!variables.some((v) => values[v]?.trim())) return setMessage(t("sessions.enterOrSkip"));
    setChecking(true);
    try {
      const r = await api.athletes.evaluate(here.athlete, { test_name: here.test, measured_on: measuredOn, values: toApiValues(values, variables) ?? {} });
      if (r.warnings.length) return setWarnings(r.warnings);
    } catch {
      // Çevrimdışı: uyarı denetimi gönderimde yeniden yapılır; ölçüm durmaz.
    } finally {
      setChecking(false);
    }
    complete();
  }

  const back = () => update((p) => stepBack(p, here));
  const skip = () => update((p) => advance(p, here, "absent"));

  const orderList = (
    <ul className="flex max-h-80 flex-col gap-1 overflow-y-auto text-sm">
      {payload.athletes.map((id) => {
        const s = cellState(payload, { test: cell.test, athlete: id });
        const now = id === cell.athlete;
        const Icon = now ? CircleDot : s === "done" ? CircleCheck : s === "absent" ? CircleMinus : Circle;
        return (
          <li key={id} className={cn("flex items-center gap-2 rounded px-2 py-1", now && "bg-primary-soft font-semibold text-on-primary-soft")}>
            <Icon className={cn("size-4 shrink-0", s === "done" ? "text-success" : "text-muted")} aria-hidden="true" />
            <span className="truncate">{athletes[id] ? fullName(athletes[id]) : "—"}</span>
            <span className="sr-only">{now ? t("sessions.stateNow") : s ? t(`sessions.state.${s}`) : t("sessions.statePending")}</span>
          </li>
        );
      })}
    </ul>
  );

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="flex flex-col gap-3" aria-label={t("sessions.orderLabel")}>
        <p className="text-sm font-semibold">{t("sessions.testOf", { index: testIndex + 1, total: payload.tests.length })}</p>
        <p className="text-sm">{c.name(cell.test)}</p>
        <div role="progressbar" aria-valuemin={0} aria-valuemax={payload.athletes.length} aria-valuenow={doneHere}
          aria-label={t("sessions.progress", { done: doneHere, total: payload.athletes.length })}
          className="h-2 overflow-hidden rounded-full bg-sunken">
          <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${payload.athletes.length ? (100 * doneHere) / payload.athletes.length : 0}%` }} />
        </div>
        <p className="text-xs text-muted">{t("sessions.progress", { done: doneHere, total: payload.athletes.length })}</p>
        {/* Telefonda giriş kartı ekranın üstünde kalsın: sıra listesi açılır bölümde; geniş ekranda her zaman açık. */}
        <details className="group rounded-lg border border-border lg:hidden">
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 px-3 text-sm font-medium [&::-webkit-details-marker]:hidden">
            {t("sessions.orderLabel")}
            <ChevronDown className="ms-auto size-4 text-muted transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <div className="px-1 pb-2">{orderList}</div>
        </details>
        <div className="hidden lg:block">{orderList}</div>
      </aside>

      <Card>
        <CardContent className="flex flex-col gap-5 pt-6">
          <h2 className="text-2xl font-semibold tracking-[-0.01em] sm:text-3xl">{athlete ? fullName(athlete) : "—"}</h2>
          {special ? (
            <SwftPanel key={cellKey} values={values} setValue={setValue} weight={athlete?.weight_kg ?? null} onEnter={() => void next()} />
          ) : null}
          <div className={cn("grid grid-cols-1 gap-4 sm:grid-cols-2", special && "hidden")}>
            {special ? null : numeric.map((v, i) => {
              const bad = Number.isNaN(parseEntry(values[v]));
              return (
                <div key={v} className="flex flex-col gap-2">
                <label className="flex flex-col gap-1.5">
                  <span className="text-sm font-medium">{c.name(v)}{methods[v] ? <CameraBadge /> : null}</span>
                  <input
                    ref={i === 0 ? firstInput : undefined}
                    inputMode="decimal"
                    autoComplete="off"
                    value={values[v] ?? ""}
                    onFocus={() => (focused.current = v)}
                    onChange={(e) => setValue(v, e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void next(); } }}
                    aria-invalid={bad || undefined}
                    className="h-16 w-full rounded-lg border border-border bg-surface px-4 text-3xl font-semibold tabular text-fg shadow-xs focus-visible:border-primary focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-primary/20 aria-[invalid=true]:border-danger"
                  />
                  {bad ? <span className="text-xs text-danger" role="alert">{t("sessions.notANumberField")}</span> : null}
                </label>
                {features.camera_measurement && cameraSpec(cell.test, v) ? (
                  <Button variant="secondary" className="self-start" aria-label={t("camera.measureFor", { variable: c.name(v) })} onClick={() => setCamera(v)}>
                    <Camera aria-hidden="true" />{t("camera.measure")}
                  </Button>
                ) : null}
                </div>
              );
            })}
          </div>
          {choice.map((v) => (
            <fieldset key={v} className="flex flex-col gap-1.5">
              <legend className="pb-1 text-sm font-medium">{c.name(v)}</legend>
              <div className="flex flex-wrap gap-2">
                {textOptions(v)!.map((o) => (
                  <button key={o} type="button" aria-pressed={values[v] === o} onClick={() => setValue(v, values[v] === o ? "" : o)}
                    className={cn("min-h-12 min-w-20 rounded-lg border px-4 text-base font-medium", values[v] === o ? "border-primary bg-primary-soft text-on-primary-soft" : "border-border bg-surface hover:bg-sunken")}>
                    {c.option(v, textOptions(v)!, o)}
                  </button>
                ))}
              </div>
            </fieldset>
          ))}
          {numeric.length && !special ? (
            <Stopwatch onUse={(s) => setValue(focused.current && numeric.includes(focused.current) ? focused.current : (numeric.find((v) => !values[v]?.trim()) ?? numeric[0]!), s)} />
          ) : null}
          {Object.keys(derived).length ? (
            <div className="flex flex-wrap gap-3" role="status">
              {Object.entries(derived).map(([k, v]) => (
                <div key={k} className="rounded-lg bg-sunken px-3 py-2">
                  <p className="text-xs text-muted">{c.name(k)} · {t("sessions.automatic")}</p>
                  <p className="text-lg font-semibold tabular">{num(v)}</p>
                </div>
              ))}
            </div>
          ) : null}
          <CameraDialog test={cell.test} variable={camera} person={athlete ? fullName(athlete) : "—"} onClose={() => setCamera(null)} onUse={(r) => measured(camera!, r)} />
          <NoteEditor payload={payload} update={update} cell={cell} />
          {message ? <p className="text-sm font-medium text-danger" role="alert">{message}</p> : null}
          {warnings ? (
            <div className="flex flex-col gap-3 rounded-lg border border-warning/40 bg-warning-soft p-4" role="alert">
              <p className="flex items-center gap-2 font-semibold"><TriangleAlert className="size-5 text-warning" aria-hidden="true" />{t("sessions.checkValue")}</p>
              <ul className="list-disc ps-5 text-sm">{warnings.map((w, i) => <li key={i}>{warnText(w)}</li>)}</ul>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => { setWarnings(null); firstInput.current?.focus(); }}>{t("sessions.fix")}</Button>
                <Button onClick={() => { setWarnings(null); complete(); }}>{t("sessions.yesSave")}</Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col-reverse gap-2 border-t border-border pt-4 sm:flex-row sm:items-center">
              <Button variant="ghost" disabled={qi <= 0} onClick={back}><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("sessions.back")}</Button>
              <Button variant="secondary" onClick={skip}><SkipForward className="rtl:rotate-180" aria-hidden="true" />{t("sessions.skipAbsent")}</Button>
              <Button size="lg" className="sm:ms-auto" loading={checking} onClick={() => void next()}>
                {t("sessions.saveNext")}<ArrowRight className="rtl:rotate-180" aria-hidden="true" />
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/** Tablo kipi (eski 38b): bütün sporcular satır, test değişkenleri sütun; bilgisayarda hızlı giriş. */
export function TableMode({ payload, update, tests, athletes }: Ctx) {
  const cat = useCatalogText();
  const t = useTranslations("sessions");
  const [active, setActive] = useState(payload.tests[0] ?? "");
  const test = payload.tests.includes(active) ? active : (payload.tests[0] ?? "");
  const variables = useMemo(() => tests[test]?.variables ?? [], [test, tests]);
  const features = useSessionUser().features;
  const locale = useLocale();
  const tc = useTranslations("camera");
  const [camera, setCamera] = useState<{ athlete: string; variable: string } | null>(null);
  if (!test) return null;

  const setCell = (athlete: string, v: string, value: string, method?: CameraResult["method"]) =>
    update((p) => {
      const c = { test, athlete };
      const vals = { ...cellValues(p, c), [v]: value };
      let next = method ? withMeasured(p, c, v, value, method) : withValues(p, c, vals);
      const any = Object.values(vals).some((x) => x.trim());
      next = withState(next, c, any ? "done" : cellState(next, c) === "done" ? undefined : cellState(next, c));
      return next;
    });

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2" role="tablist" aria-label={t("testsLabel")}>
        {payload.tests.map((name, i) => (
          <button key={name} type="button" role="tab" aria-selected={name === test} onClick={() => setActive(name)}
            className={cn("min-h-11 rounded-full border px-4 text-sm", name === test ? "border-primary bg-primary-soft font-semibold text-on-primary-soft" : "border-border bg-surface hover:bg-sunken")}>
            <span className="tabular">{i + 1}.</span> {cat.name(name)}
          </button>
        ))}
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead className="border-b border-border bg-sunken/60">
            <tr>
              <th scope="col" className="h-11 px-4 text-start text-xs font-medium text-muted">{t("athlete")}</th>
              {variables.map((v) => <th key={v} scope="col" className="h-11 min-w-32 px-2 text-start text-xs font-medium text-muted">{cat.name(v)}</th>)}
              <th scope="col" className="h-11 px-2 text-start text-xs font-medium text-muted">{t("absent")}</th>
              <th scope="col" className="h-11 min-w-40 px-2 pe-4 text-start text-xs font-medium text-muted">{t("note")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {payload.athletes.map((id) => {
              const c = { test, athlete: id };
              const vals = cellValues(payload, c);
              const methods = cellMethods(payload, c);
              const absent = cellState(payload, c) === "absent";
              const note = payload.notes?.[id]?.[test];
              const name = athletes[id] ? fullName(athletes[id]) : "—";
              return (
                <tr key={id} className={absent ? "opacity-60" : undefined}>
                  <th scope="row" className="whitespace-nowrap px-4 py-2 text-start font-medium">{name}</th>
                  {variables.map((v) => {
                    const opts = textOptions(v);
                    const bad = !opts && Number.isNaN(parseEntry(vals[v]));
                    return (
                      <td key={v} className="px-2 py-1.5">
                        {opts ? (
                          <select value={vals[v] ?? ""} onChange={(e) => setCell(id, v, e.target.value)} aria-label={`${name} · ${cat.name(v)}`}
                            className="h-11 w-full rounded-md border border-border bg-surface px-2">
                            <option value="" />
                            {opts.map((o) => <option key={o} value={o}>{cat.option(v, opts, o)}</option>)}
                          </select>
                        ) : (
                          <div className="flex items-center gap-1">
                            <Input inputMode="decimal" value={vals[v] ?? ""} onChange={(e) => setCell(id, v, e.target.value)}
                              aria-label={`${name} · ${cat.name(v)}`} aria-invalid={bad || undefined} className="min-w-20 tabular" disabled={absent} />
                            {features.camera_measurement && cameraSpec(test, v) ? (
                              <Button variant={methods[v] ? "secondary" : "ghost"} size="icon" disabled={absent} title={methods[v] ? tc("badgeHint") : tc("measure")}
                                aria-label={`${name}, ${tc("measureFor", { variable: cat.name(v) })}${methods[v] ? ` (${tc("badgeHint")})` : ""}`}
                                onClick={() => setCamera({ athlete: id, variable: v })}><Camera aria-hidden="true" /></Button>
                            ) : null}
                          </div>
                        )}
                      </td>
                    );
                  })}
                  <td className="px-2 py-1.5">
                    <label className="flex min-h-11 items-center justify-center">
                      <input type="checkbox" className="size-5 accent-[var(--pf-primary)]" checked={absent}
                        aria-label={`${name} · ${t("absent")}`}
                        onChange={(e) => update((p) => withState(p, c, e.target.checked ? "absent" : undefined))} />
                    </label>
                  </td>
                  <td className="px-2 py-1.5 pe-4">
                    <Input value={note?.text ?? ""} maxLength={500} aria-label={`${name} · ${t("note")}`}
                      onChange={(e) => update((p) => withNote(p, c, { tags: (note?.tags ?? []) as NoteTag[], text: e.target.value }))} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
      <CameraDialog test={test} variable={camera?.variable ?? null} person={camera && athletes[camera.athlete] ? fullName(athletes[camera.athlete]!) : "—"} onClose={() => setCamera(null)}
        onUse={(r) => { if (camera) setCell(camera.athlete, camera.variable, String(r.value).replace(".", decimalSep(locale)), r.method); setCamera(null); }} />
      <p className="flex items-center gap-2 text-xs text-muted"><RotateCcw className="size-4" aria-hidden="true" />{t("tableHint")}</p>
    </div>
  );
}
