"use client";

import { ApiError, type CorrectionPreview, type CorrectionResult } from "@performetre/api-client";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, ArrowRightLeft, FilePen, History, Pencil, RotateCcw, Trash2, TriangleAlert } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Switch } from "@/components/ui/switch";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { fullName, useMeasureFormat, WarningList, WithClub } from "@/components/work/common";
import type { WorkClub } from "@/components/shell/club-context";
import { useDay } from "@/components/sessions/sessions-screen";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { errorKey } from "@/lib/errors";
import { useApiErrorToast } from "@/lib/use-api-error";

const NO_SESSION = "none";

export function CorrectionsScreen() {
  return <WithClub>{(club) => <Corrections key={club.id} club={club} />}</WithClub>;
}

type Action =
  | { kind: "correct"; row: CorrectionResult }
  | { kind: "move"; rows: CorrectionResult[] }
  | { kind: "delete"; rows: CorrectionResult[] };

function Corrections({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const [tab, setTab] = useState<"records" | "log">("records");
  return (
    <>
      <PageHeader eyebrow={club.name} title={t("corrections.pageTitle")} description={t("corrections.subtitle")} />
      <div className="mb-5 inline-flex rounded-lg border border-border bg-sunken p-1" role="tablist">
        {(["records", "log"] as const).map((k) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={cn("flex min-h-11 items-center gap-2 rounded-md px-4 text-sm", tab === k ? "bg-surface font-semibold shadow-xs" : "text-muted hover:text-fg")}>
            {k === "records" ? <FilePen className="size-4" aria-hidden="true" /> : <History className="size-4" aria-hidden="true" />}
            {t(`corrections.tab.${k}`)}
          </button>
        ))}
      </div>
      {tab === "records" ? <Records club={club} /> : <ChangeLog club={club} />}
    </>
  );
}

function Records({ club }: { club: WorkClub }) {
  const c = useCatalogText();
  const t = useTranslations();
  const day = useDay();
  const num = useMeasureFormat();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const params = useSearchParams();
  const [session, setSession] = useState<string>(params.get("session") ?? "");
  const [athlete, setAthlete] = useState("");
  const [deleted, setDeleted] = useState(false);
  const [action, setAction] = useState<Action | null>(null);
  const [restoring, setRestoring] = useState<string | null>(null);

  const sessions = useQuery({ queryKey: ["sessions", club.id], queryFn: () => api.sessions.list(club.id) });
  const results = useQuery({
    queryKey: ["corrections", club.id, session, deleted],
    queryFn: () => api.corrections.results(club.id, session === NO_SESSION ? { no_session: true, deleted } : { session_id: session, deleted }),
    enabled: !!session,
  });
  const athletesHere = useMemo(() => {
    const m = new Map<string, string>();
    for (const r of results.data ?? []) m.set(r.athlete_id, r.athlete_name);
    return [...m.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [results.data]);
  const rows = (results.data ?? []).filter((r) => !athlete || r.athlete_id === athlete);
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["corrections", club.id] });
    void qc.invalidateQueries({ queryKey: ["change-log", club.id] });
    void qc.invalidateQueries({ queryKey: ["sessions", club.id] });
  };

  async function restore(r: CorrectionResult) {
    setRestoring(r.id);
    try {
      const done = await api.corrections.restore([r.id]);
      toast.success(t("corrections.restored", { count: done.results }));
      refresh();
    } catch (e) {
      showError(e);
    } finally {
      setRestoring(null);
    }
  }

  return (
    <>
      <Card className="mb-5">
        <div className="grid grid-cols-1 gap-4 p-5 sm:grid-cols-3 sm:items-end sm:p-6">
          <Field label={t("corrections.session")}>
            <Select value={session} onChange={(e) => { setSession(e.target.value); setAthlete(""); }}>
              <option value="">{t("corrections.chooseSession")}</option>
              {(sessions.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name} · {day(s.held_on)}</option>)}
              <option value={NO_SESSION}>{t("corrections.noSession")}</option>
            </Select>
          </Field>
          <Field label={t("corrections.athlete")}>
            <Select value={athlete} onChange={(e) => setAthlete(e.target.value)} disabled={!session}>
              <option value="">{t("corrections.allAthletes")}</option>
              {athletesHere.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </Select>
          </Field>
          <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-muted">
            <Switch checked={deleted} onCheckedChange={setDeleted} aria-label={t("corrections.showDeleted")} />
            {t("corrections.showDeleted")}
          </label>
        </div>
      </Card>

      {!session ? (
        <Card><EmptyState icon={<FilePen />} title={t("corrections.chooseSessionTitle")} description={t("corrections.chooseSessionHint")} /></Card>
      ) : results.isLoading ? (
        <Skeleton className="h-64" />
      ) : !rows.length ? (
        <Card><EmptyState title={deleted ? t("corrections.noDeleted") : t("corrections.noRecords")} /></Card>
      ) : (
        <Card>
          {!deleted && session !== NO_SESSION ? (
            <div className="flex flex-wrap items-center justify-end gap-2 border-b border-border px-4 py-3 sm:px-6">
              {athlete ? (
                <>
                  <Button variant="secondary" size="sm" onClick={() => setAction({ kind: "move", rows })}><ArrowRightLeft aria-hidden="true" />{t("corrections.moveAthleteRecords")}</Button>
                  <Button variant="secondary" size="sm" onClick={() => setAction({ kind: "delete", rows })}><Trash2 aria-hidden="true" />{t("corrections.deleteAthleteRecords")}</Button>
                </>
              ) : (
                <Button variant="secondary" size="sm" onClick={() => setAction({ kind: "delete", rows })}><Trash2 aria-hidden="true" />{t("corrections.deleteSession")}</Button>
              )}
            </div>
          ) : null}
          <Table>
            <THead>
              <tr>
                <TH>{t("corrections.athlete")}</TH>
                <TH>{t("athletes.colTest")}</TH>
                <TH>{t("athletes.colValues")}</TH>
                <TH className="hidden md:table-cell">{t("athletes.colDate")}</TH>
                <TH className="w-36"><span className="sr-only">{t("common.actions")}</span></TH>
              </tr>
            </THead>
            <TBody>
              {rows.map((r) => (
                <TR key={r.id}>
                  <TD className="font-medium">{r.athlete_name}</TD>
                  <TD>
                    {c.name(r.test_name)}
                    {r.deleted_at ? <Badge tone="danger" className="ms-2"><Trash2 aria-hidden="true" />{t("corrections.deletedBadge")}</Badge> : null}
                  </TD>
                  <TD>
                    <ul className="flex flex-col gap-0.5 text-sm">
                      {Object.entries(r.measures).map(([k, v]) => <li key={k}><span className="text-muted">{c.name(k)}:</span> <span className="tabular">{num(v)}</span></li>)}
                    </ul>
                  </TD>
                  <TD className="hidden whitespace-nowrap tabular text-muted md:table-cell">{day(r.measured_on)}</TD>
                  <TD>
                    <div className="flex justify-end gap-1">
                      {r.deleted_at ? (
                        <Button variant="secondary" size="sm" loading={restoring === r.id} onClick={() => void restore(r)}>
                          {restoring === r.id ? null : <RotateCcw aria-hidden="true" />}{t("corrections.restore")}
                        </Button>
                      ) : (
                        <>
                          <Button variant="ghost" size="icon" aria-label={`${t("corrections.correct")}: ${r.athlete_name} · ${c.name(r.test_name)}`} title={t("corrections.correct")}
                            disabled={!r.entered_variables.length} onClick={() => setAction({ kind: "correct", row: r })}><Pencil aria-hidden="true" /></Button>
                          <Button variant="ghost" size="icon" aria-label={`${t("corrections.move")}: ${r.athlete_name} · ${c.name(r.test_name)}`} title={t("corrections.move")}
                            onClick={() => setAction({ kind: "move", rows: [r] })}><ArrowRightLeft aria-hidden="true" /></Button>
                          <Button variant="ghost" size="icon" aria-label={`${t("corrections.delete")}: ${r.athlete_name} · ${c.name(r.test_name)}`} title={t("corrections.delete")}
                            onClick={() => setAction({ kind: "delete", rows: [r] })}><Trash2 aria-hidden="true" /></Button>
                        </>
                      )}
                    </div>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </Card>
      )}

      {action?.kind === "correct" ? <CorrectDialog row={action.row} onClose={() => setAction(null)} onDone={() => { setAction(null); refresh(); }} /> : null}
      {action?.kind === "move" ? <MoveDialog club={club} rows={action.rows} onClose={() => setAction(null)} onDone={() => { setAction(null); refresh(); }} /> : null}
      {action?.kind === "delete" ? <DeleteDialog rows={action.rows} onClose={() => setAction(null)} onDone={() => { setAction(null); refresh(); }} /> : null}
    </>
  );
}

/** Eski/yeni tablosu: değişken, "Test Yaşı", "Sporcu" ({id, name}) ya da "Silindi". */
function ChangesTable({ previews }: { previews: CorrectionPreview[] }) {
  const cat = useCatalogText();
  const t = useTranslations("corrections");
  const num = useMeasureFormat();
  const field = (f: string) => (f === "Sporcu" ? t("fieldAthlete") : f === "Test Yaşı" ? t("fieldAge") : f === "Silindi" ? t("fieldDeleted") : cat.name(f));
  const changes = previews.flatMap((p) => p.changes);
  if (!changes.length) return <p className="text-sm text-muted">{t("noChange")}</p>;
  return (
    <div className="rounded-lg border border-border">
      <Table>
        <THead><tr><TH>{t("field")}</TH><TH>{t("old")}</TH><TH>{t("new")}</TH></tr></THead>
        <TBody>
          {changes.map((c, i) => (
            <TR key={i}>
              <TD className="font-medium">{field(c.field)}</TD>
              <TD className="tabular text-muted">{num(c.old)}</TD>
              <TD className="tabular font-semibold">{num(c.new)}</TD>
            </TR>
          ))}
        </TBody>
      </Table>
    </div>
  );
}

function useCorrectionError() {
  const t = useTranslations();
  const showError = useApiErrorToast();
  return (e: unknown, set: (m: string) => void) => {
    if (e instanceof ApiError && e.code.startsWith("corrections.")) set(t(`errors.${errorKey(e)}`));
    else showError(e);
  };
}

function CorrectDialog({ row, onClose, onDone }: { row: CorrectionResult; onClose: () => void; onDone: () => void }) {
  const c = useCatalogText();
  const t = useTranslations();
  const fail = useCorrectionError();
  const num = useMeasureFormat();
  const [variable, setVariable] = useState(row.entered_variables[0] ?? "");
  const [value, setValue] = useState(() => {
    const v = row.measures[row.entered_variables[0] ?? ""];
    return v == null ? "" : String(v);
  });
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<CorrectionPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function doPreview() {
    setBusy(true);
    setError(null);
    try {
      setPreview(await api.corrections.correctPreview(row.id, variable, value));
    } catch (e) {
      fail(e, setError);
    } finally {
      setBusy(false);
    }
  }
  async function apply() {
    if (!preview) return;
    setBusy(true);
    try {
      await api.corrections.correct(row.id, { variable, value, expected_updated_at: preview.updated_at, note });
      toast.success(t("corrections.corrected"));
      onDone();
    } catch (e) {
      fail(e, setError);
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("corrections.correctTitle")} description={`${row.athlete_name} · ${c.name(row.test_name)}`} closeLabel={t("common.close")} className="max-w-xl">
        <div className="flex flex-col gap-4">
          {!preview ? (
            <>
              <Field label={t("corrections.variable")}>
                <Select value={variable} onChange={(e) => { setVariable(e.target.value); const v = row.measures[e.target.value]; setValue(v == null ? "" : String(v)); }}>
                  {row.entered_variables.map((v) => <option key={v} value={v}>{c.name(v)} ({num(row.measures[v])})</option>)}
                </Select>
              </Field>
              <Field label={t("corrections.newValue")} hint={t("corrections.newValueHint")}>
                <Input value={value} onChange={(e) => setValue(e.target.value)} maxLength={40} inputMode="decimal" />
              </Field>
              <Field label={t("corrections.note")}>
                <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
              </Field>
            </>
          ) : (
            <>
              <ChangesTable previews={[preview]} />
              {preview.warnings.length ? (
                <div className="flex flex-col gap-2">
                  <p className="flex items-center gap-2 text-sm font-semibold"><TriangleAlert className="size-4 text-warning" aria-hidden="true" />{t("corrections.warningsNotBlocking")}</p>
                  <WarningList warnings={preview.warnings} />
                </div>
              ) : null}
            </>
          )}
          {error ? <p className="text-sm text-danger" role="alert">{error}</p> : null}
          <div className="flex justify-end gap-2 border-t border-border pt-4">
            <Button variant="secondary" onClick={preview ? () => setPreview(null) : onClose}>{preview ? t("corrections.edit") : t("common.cancel")}</Button>
            {preview ? (
              <Button loading={busy} disabled={!preview.changes.length} onClick={() => void apply()}>{t("corrections.confirm")}</Button>
            ) : (
              <Button loading={busy} disabled={!variable} onClick={() => void doPreview()}>{t("corrections.previewAndConfirm")}</Button>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function MoveDialog({ club, rows, onClose, onDone }: { club: WorkClub; rows: CorrectionResult[]; onClose: () => void; onDone: () => void }) {
  const t = useTranslations();
  const fail = useCorrectionError();
  const [target, setTarget] = useState("");
  const [note, setNote] = useState("");
  const [previews, setPreviews] = useState<CorrectionPreview[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const source = rows[0]!.athlete_id;
  const roster = useQuery({ queryKey: ["athletes", club.id, "", false, "all"], queryFn: () => api.athletes.list(club.id, { limit: 500 }) });

  async function doPreview() {
    setBusy(true);
    setError(null);
    try {
      setPreviews(await api.corrections.movePreview(rows.map((r) => r.id), target));
    } catch (e) {
      fail(e, setError);
    } finally {
      setBusy(false);
    }
  }
  async function apply() {
    if (!previews) return;
    setBusy(true);
    try {
      const done = await api.corrections.move({
        result_ids: rows.map((r) => r.id), target_athlete_id: target, note,
        expected: Object.fromEntries(previews.map((p) => [p.result_id, p.updated_at])),
      });
      toast.success(t("corrections.moved", { count: done.results }));
      onDone();
    } catch (e) {
      fail(e, setError);
      setPreviews(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("corrections.moveTitle", { count: rows.length })} description={rows[0]!.athlete_name} closeLabel={t("common.close")} className="max-w-xl">
        <div className="flex flex-col gap-4">
          {!previews ? (
            <>
              <Field label={t("corrections.targetAthlete")} hint={t("corrections.targetHint")}>
                <Select value={target} onChange={(e) => setTarget(e.target.value)}>
                  <option value="">{t("corrections.chooseAthlete")}</option>
                  {(roster.data?.items ?? []).filter((a) => a.id !== source).map((a) => <option key={a.id} value={a.id}>{fullName(a)}</option>)}
                </Select>
              </Field>
              <Field label={t("corrections.note")}>
                <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
              </Field>
            </>
          ) : (
            <>
              <ChangesTable previews={previews} />
              {previews.some((p) => p.warnings.length) ? (
                <div className="flex flex-col gap-2">
                  <p className="flex items-center gap-2 text-sm font-semibold"><TriangleAlert className="size-4 text-warning" aria-hidden="true" />{t("corrections.warningsNotBlocking")}</p>
                  <WarningList warnings={previews.flatMap((p) => p.warnings)} />
                </div>
              ) : null}
            </>
          )}
          {error ? <p className="text-sm text-danger" role="alert">{error}</p> : null}
          <div className="flex justify-end gap-2 border-t border-border pt-4">
            <Button variant="secondary" onClick={previews ? () => setPreviews(null) : onClose}>{previews ? t("corrections.edit") : t("common.cancel")}</Button>
            {previews ? (
              <Button loading={busy} onClick={() => void apply()}>{t("corrections.confirm")}</Button>
            ) : (
              <Button loading={busy} disabled={!target} onClick={() => void doPreview()}>{t("corrections.previewAndConfirm")}</Button>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function DeleteDialog({ rows, onClose, onDone }: { rows: CorrectionResult[]; onClose: () => void; onDone: () => void }) {
  const c = useCatalogText();
  const t = useTranslations();
  const fail = useCorrectionError();
  const day = useDay();
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const athletes = new Set(rows.map((r) => r.athlete_id)).size;

  async function apply() {
    setBusy(true);
    try {
      const done = await api.corrections.remove({ result_ids: rows.map((r) => r.id), note, expected: Object.fromEntries(rows.map((r) => [r.id, r.updated_at])) });
      toast.success(t("corrections.deleted", { count: done.results }));
      onDone();
    } catch (e) {
      fail(e, setError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("corrections.deleteTitle", { count: rows.length })} description={t("corrections.deleteHint")} closeLabel={t("common.close")} className="max-w-xl">
        <div className="flex flex-col gap-4">
          <p className="text-sm">{t("corrections.deleteSummary", { records: rows.length, athletes })}</p>
          <ul className="max-h-56 overflow-y-auto rounded-lg border border-border text-sm">
            {rows.slice(0, 200).map((r) => (
              <li key={r.id} className="flex justify-between gap-3 border-b border-border px-3 py-2 last:border-0">
                <span>{r.athlete_name} · {c.name(r.test_name)}</span>
                <span className="tabular text-muted">{day(r.measured_on)}</span>
              </li>
            ))}
          </ul>
          <Field label={t("corrections.note")}>
            <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </Field>
          {error ? <p className="text-sm text-danger" role="alert">{error}</p> : null}
          <div className="flex justify-end gap-2 border-t border-border pt-4">
            <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
            <Button variant="danger" loading={busy} onClick={() => void apply()}>{t("corrections.confirmDelete")}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

const ACTIONS = new Set(["correct", "move", "delete", "restore", "import"]);

function ChangeLog({ club }: { club: WorkClub }) {
  const c = useCatalogText();
  const t = useTranslations();
  const f = useFormatter();
  const num = useMeasureFormat();
  const log = useInfiniteQuery({
    queryKey: ["change-log", club.id],
    queryFn: ({ pageParam }) => api.corrections.changeLog(club.id, { before_id: pageParam, limit: 100 }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (last) => (last.length === 100 ? last[last.length - 1]!.id : undefined),
  });
  const entries = log.data?.pages.flat() ?? [];
  // "Silindi" alanında silme zamanı saklanır: kullanıcının dilinde tarih-saat olarak yazılır.
  const value = (name: string, v: unknown) =>
    name === "Silindi" && typeof v === "string" && v ? f.dateTime(new Date(v), { dateStyle: "short", timeStyle: "short" }) : num(v);
  const field = (x: string) => (x === "Sporcu" ? t("corrections.fieldAthlete") : x === "Test Yaşı" ? t("corrections.fieldAge") : x === "Silindi" ? t("corrections.fieldDeleted") : c.name(x));
  if (log.isLoading) return <Skeleton className="h-64" />;
  if (!entries.length) return <Card><EmptyState icon={<History />} title={t("corrections.logEmpty")} /></Card>;
  return (
    <Card>
      <Table>
        <THead>
          <tr>
            <TH>{t("corrections.when")}</TH>
            <TH>{t("corrections.action")}</TH>
            <TH>{t("corrections.athlete")}</TH>
            <TH>{t("corrections.field")}</TH>
            <TH>{t("corrections.old")} <Arrow /> {t("corrections.new")}</TH>
            <TH className="hidden lg:table-cell">{t("corrections.by")}</TH>
            <TH className="hidden md:table-cell">{t("corrections.note")}</TH>
          </tr>
        </THead>
        <TBody>
          {entries.map((e) => (
            <TR key={e.id}>
              <TD className="whitespace-nowrap tabular text-muted">{f.dateTime(new Date(e.occurred_at), { dateStyle: "short", timeStyle: "short" })}</TD>
              <TD><Badge>{ACTIONS.has(e.action) ? t(`corrections.actions.${e.action as "correct"}`) : e.action}</Badge></TD>
              <TD>
                <span className="block font-medium">{e.athlete_name ?? "—"}</span>
                {e.test_name ? <span className="block text-sm text-muted">{c.name(e.test_name)}</span> : null}
              </TD>
              <TD className="font-medium">{e.field ? field(e.field) : "—"}</TD>
              <TD className="tabular">{e.field ? <>{value(e.field, e.old_value)} <Arrow /> <strong>{value(e.field, e.new_value)}</strong></> : "—"}</TD>
              <TD className="hidden text-muted lg:table-cell">{e.actor_name ?? "—"}</TD>
              <TD className="hidden max-w-64 truncate text-muted md:table-cell">{e.note || "—"}</TD>
            </TR>
          ))}
        </TBody>
      </Table>
      {log.hasNextPage ? (
        <div className="flex justify-center border-t border-border p-3">
          <Button variant="ghost" loading={log.isFetchingNextPage} onClick={() => void log.fetchNextPage()}>{t("common.loadMore")}</Button>
        </div>
      ) : null}
    </Card>
  );
}

/** Eski → yeni oku: sağdan sola dillerde ters döner (sabit "→" Arapçada yanlış yönü gösterir). */
function Arrow() {
  return <ArrowRight className="inline size-4 align-[-0.125em] text-muted rtl:rotate-180" aria-hidden="true" />;
}
