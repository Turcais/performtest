"use client";

import { ApiError, type ImportField, type ImportPreview, type ImportTable } from "@performetre/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CircleAlert, CircleCheck, FileSpreadsheet, Lock, TriangleAlert, Upload } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { EmptyState, PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { WithClub } from "@/components/work/common";
import type { WorkClub } from "@/components/shell/club-context";
import { useSessionUser } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { fileToBase64 } from "@/lib/file-base64";
import { errorKey } from "@/lib/errors";
import { useApiErrorToast } from "@/lib/use-api-error";
import { useAthleteWarningText, useOptionLabel, type AthleteWarning } from "./athlete-form";

const FIELDS: ImportField[] = [
  "full_name", "first_name", "last_name", "sex", "birth_date", "age", "height_cm", "weight_kg",
  "sport", "level", "group_name", "weekly_training",
];
const MAX_BYTES = 2 * 1024 * 1024;

type Step = "upload" | "mapping" | "preview" | "done";

export function ImportWizardScreen() {
  const t = useTranslations("errors");
  const { features } = useSessionUser();
  if (!features.athlete_import) return <Card><EmptyState icon={<Lock />} title={t("features_disabled")} /></Card>;
  return <WithClub>{(club) => <Wizard key={club.id} club={club} />}</WithClub>;
}

function Steps({ step }: { step: Step }) {
  const t = useTranslations("athleteImport");
  const order: Step[] = ["upload", "mapping", "preview", "done"];
  const at = order.indexOf(step);
  return (
    <ol className="flex flex-wrap gap-2 pb-6" aria-label={t("stepsLabel")}>
      {order.map((s, i) => (
        <li
          key={s}
          aria-current={i === at ? "step" : undefined}
          className={cn(
            "flex min-h-9 items-center gap-2 rounded-full border px-3 text-sm",
            i === at ? "border-primary bg-primary-soft font-semibold text-on-primary-soft" : i < at ? "border-border text-fg" : "border-border text-muted",
          )}
        >
          <span className="tabular">{i + 1}</span>
          {t(`step.${s}`)}
          {i < at ? <CircleCheck className="size-4 text-success" aria-label={t("stepDone")} /> : null}
        </li>
      ))}
    </ol>
  );
}

function Wizard({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const warnText = useAthleteWarningText();
  const f = useFormatter();
  const { label: optionLabel } = useOptionLabel();
  const day = (iso: string) => f.dateTime(new Date(`${iso}T00:00:00`), { dateStyle: "medium" });
  const num = (n: number) => f.number(n, { maximumFractionDigits: 1 });
  const fileRef = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState<Step>("upload");
  const [busy, setBusy] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [table, setTable] = useState<ImportTable | null>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [dateOrder, setDateOrder] = useState<"dmy" | "mdy">("dmy");
  const [mapError, setMapError] = useState<string | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [skip, setSkip] = useState<Set<number>>(new Set());
  const [confirmed, setConfirmed] = useState(false);
  const [created, setCreated] = useState(0);

  async function onFile(file: File | undefined) {
    setFileError(null);
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setFileError(t("errors.import_too_large"));
      return;
    }
    setBusy(true);
    try {
      const parsed = await api.athletes.importParse(club.id, file.name, await fileToBase64(file));
      setTable(parsed);
      setMapping(Object.fromEntries(Object.entries(parsed.suggested_mapping).map(([k, v]) => [k, v ?? null])));
      setStep("mapping");
    } catch (e) {
      if (e instanceof ApiError && e.code.startsWith("import.")) setFileError(t(`errors.${errorKey(e)}`));
      else showError(e);
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const body = (skipSet: Set<number>, confirm = false) => ({
    columns: table!.columns, rows: table!.rows, mapping, date_order: dateOrder, skip: [...skipSet], confirm_warnings: confirm,
  });

  async function runPreview(skipSet: Set<number>, first = false) {
    setBusy(true);
    setMapError(null);
    try {
      let p = await api.athletes.importPreview(club.id, body(skipSet));
      if (first) {
        // Hatalı satırlar baştan atlanır; kullanıcı düzeltip yeniden yükleyebilir ya da atlamayı kaldırıp görebilir.
        const withErrors = new Set(p.rows.filter((r) => r.errors.length).map((r) => r.index));
        if (withErrors.size) {
          skipSet = withErrors;
          p = await api.athletes.importPreview(club.id, body(skipSet));
        }
      }
      setSkip(skipSet);
      setPreview(p);
      setConfirmed(false);
      setStep("preview");
    } catch (e) {
      if (e instanceof ApiError && (e.code === "import.name_not_mapped" || e.code === "import.unknown_column")) {
        setMapError(t(`errors.${errorKey(e)}`));
      } else showError(e);
    } finally {
      setBusy(false);
    }
  }

  async function commit() {
    setBusy(true);
    try {
      const r = await api.athletes.importCommit(club.id, body(skip, confirmed));
      setCreated(r.created);
      setStep("done");
      void qc.invalidateQueries({ queryKey: ["athletes", club.id] });
    } catch (e) {
      showError(e);
    } finally {
      setBusy(false);
    }
  }

  const toImport = preview ? preview.rows.filter((r) => !skip.has(r.index)) : [];
  const hasErrors = toImport.some((r) => r.errors.length);
  const hasWarnings = toImport.some((r) => r.warnings.length);

  return (
    <>
      <Button variant="ghost" asChild className="-ms-3 mb-2">
        <Link href="/athletes"><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("athletes.backToList")}</Link>
      </Button>
      <PageHeader eyebrow={club.name} title={t("athleteImport.pageTitle")} description={t("athleteImport.subtitle")} />
      <Steps step={step} />

      {step === "upload" ? (
        <Card>
          <CardContent className="pt-6">
            <label
              className="flex min-h-48 cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-border-strong bg-sunken/40 p-8 text-center hover:border-primary"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => { e.preventDefault(); void onFile(e.dataTransfer.files[0]); }}
            >
              <FileSpreadsheet className="size-10 text-muted" aria-hidden="true" />
              <span className="text-base font-semibold">{t("athleteImport.drop")}</span>
              <span className="max-w-md text-sm text-muted">{t("athleteImport.dropHint")}</span>
              <span className="mt-2 inline-flex h-11 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-on-primary">
                <Upload className="size-4" aria-hidden="true" />{busy ? t("common.loading") : t("athleteImport.choose")}
              </span>
              <input
                ref={fileRef}
                type="file"
                className="sr-only"
                accept=".xlsx,.csv,.txt,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
                disabled={busy}
                onChange={(e) => void onFile(e.target.files?.[0])}
              />
            </label>
            {fileError ? (
              <p className="mt-4 flex items-center gap-2 text-sm text-danger" role="alert">
                <CircleAlert className="size-4" aria-hidden="true" />{fileError}
              </p>
            ) : null}
            <p className="mt-4 text-xs text-muted">{t("athleteImport.privacy")}</p>
          </CardContent>
        </Card>
      ) : null}

      {step === "mapping" && table ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("athleteImport.mappingTitle")}</CardTitle>
            <CardDescription>{t("athleteImport.mappingHint", { rows: table.rows.length })}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {FIELDS.map((f) => (
                <Field key={f} label={t(`athleteImport.field.${f}`)}>
                  <Select value={mapping[f] ?? ""} onChange={(e) => setMapping({ ...mapping, [f]: e.target.value || null })}>
                    <option value="">{t("athleteImport.notInFile")}</option>
                    {table.columns.map((c) => <option key={c} value={c}>{c}</option>)}
                  </Select>
                </Field>
              ))}
              <Field label={t("athleteImport.dateOrder")} hint={t("athleteImport.dateOrderHint")}>
                <Select value={dateOrder} onChange={(e) => setDateOrder(e.target.value as "dmy" | "mdy")}>
                  <option value="dmy">{t("athleteImport.dmy")}</option>
                  <option value="mdy">{t("athleteImport.mdy")}</option>
                </Select>
              </Field>
            </div>
            <div>
              <p className="pb-2 text-sm font-medium">{t("athleteImport.sample")}</p>
              <div className="rounded-lg border border-border">
                <Table>
                  <THead><tr>{table.columns.map((c) => <TH key={c}>{c}</TH>)}</tr></THead>
                  <TBody>
                    {table.rows.slice(0, 3).map((r, i) => (
                      <TR key={i}>{table.columns.map((_, j) => <TD key={j} className="whitespace-nowrap">{r[j] ?? ""}</TD>)}</TR>
                    ))}
                  </TBody>
                </Table>
              </div>
            </div>
            {mapError ? <p className="flex items-center gap-2 text-sm text-danger" role="alert"><CircleAlert className="size-4" aria-hidden="true" />{mapError}</p> : null}
          </CardContent>
          <CardFooter className="justify-between">
            <Button variant="secondary" onClick={() => setStep("upload")}>{t("athleteImport.otherFile")}</Button>
            <Button loading={busy} onClick={() => runPreview(new Set(), true)}>{t("athleteImport.toPreview")}</Button>
          </CardFooter>
        </Card>
      ) : null}

      {step === "preview" && preview ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("athleteImport.previewTitle")}</CardTitle>
            <div className="flex flex-wrap gap-2 pt-1" aria-live="polite">
              <Badge tone="success"><CircleCheck aria-hidden="true" />{t("athleteImport.ok", { count: preview.ok })}</Badge>
              <Badge tone="warning"><TriangleAlert aria-hidden="true" />{t("athleteImport.withWarnings", { count: preview.with_warnings })}</Badge>
              <Badge tone="danger"><CircleAlert aria-hidden="true" />{t("athleteImport.withErrors", { count: preview.rows.filter((r) => r.errors.length).length })}</Badge>
              <Badge>{t("athleteImport.skipped", { count: preview.rows.filter((r) => skip.has(r.index) && !r.errors.length).length })}</Badge>
            </div>
          </CardHeader>
          <Table>
            <THead>
              <tr>
                <TH className="w-24">{t("athleteImport.colImport")}</TH>
                <TH className="w-16 text-end">{t("athleteImport.colRow")}</TH>
                <TH>{t("athletes.colName")}</TH>
                <TH className="hidden md:table-cell">{t("athleteImport.colDetails")}</TH>
                <TH>{t("athleteImport.colStatus")}</TH>
              </tr>
            </THead>
            <TBody>
              {preview.rows.map((r) => {
                const skipped = skip.has(r.index);
                return (
                  <TR key={r.index}>
                    <TD>
                      <label className="flex min-h-11 cursor-pointer items-center">
                        <input
                          type="checkbox"
                          className="size-5 accent-[var(--pf-primary)]"
                          checked={!skipped}
                          aria-label={t("athleteImport.includeRow", { row: r.index + 2 })}
                          onChange={() => {
                            const s = new Set(skip);
                            if (skipped) s.delete(r.index); else s.add(r.index);
                            void runPreview(s);
                          }}
                        />
                      </label>
                    </TD>
                    <TD className="text-end tabular text-muted">{r.index + 2}</TD>
                    <TD className={cn("font-medium", skipped && "text-muted line-through")}>{`${r.first_name} ${r.last_name}`.trim() || "—"}</TD>
                    <TD className="hidden text-sm text-muted md:table-cell">
                      {[r.sex ? t(`athletes.sexValue.${r.sex as "female" | "male"}`) : null,
                        r.birth_date ? day(r.birth_date) : r.age != null ? t("sessions.ageShort", { age: num(r.age) }) : null,
                        r.height_cm != null ? `${num(r.height_cm)} cm` : null, r.weight_kg != null ? `${num(r.weight_kg)} kg` : null,
                        r.sport ? optionLabel("sports", r.sport) : null, r.group_name || null]
                        .filter(Boolean).join(" · ")}
                    </TD>
                    <TD>
                      {r.errors.length ? (
                        <ul className="flex flex-col gap-1 text-sm text-danger">
                          {r.errors.map((e, i) => (
                            <li key={i} className="flex items-start gap-1.5">
                              <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                              {t(`athleteImport.field.${e.field as ImportField}`)}: {t(`athletes.fieldErrors.${e.code}`, { limit: e.limit ?? 0 })}
                            </li>
                          ))}
                        </ul>
                      ) : r.warnings.length ? (
                        <ul className="flex flex-col gap-1 text-sm">
                          {r.warnings.map((w, i) => (
                            <li key={i} className="flex items-start gap-1.5">
                              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
                              {warnText(w as AthleteWarning)}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 text-sm text-success">
                          <CircleCheck className="size-4" aria-hidden="true" />{t("athleteImport.rowOk")}
                        </span>
                      )}
                    </TD>
                  </TR>
                );
              })}
            </TBody>
          </Table>
          <CardFooter className="flex-col items-stretch gap-4 sm:flex-row sm:items-center sm:justify-between">
            <Button variant="secondary" onClick={() => setStep("mapping")}>{t("athleteImport.backToMapping")}</Button>
            <div className="flex flex-col gap-3 sm:items-end">
              {hasWarnings ? (
                <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm font-medium">
                  <input type="checkbox" className="size-5 accent-[var(--pf-primary)]" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                  {t("athleteImport.confirmWarnings")}
                </label>
              ) : null}
              {hasErrors ? <p className="text-sm text-danger" role="alert">{t("athleteImport.fixOrSkip")}</p> : null}
              <Button loading={busy} disabled={!toImport.length || hasErrors || (hasWarnings && !confirmed)} onClick={commit}>
                {t("athleteImport.commit", { count: toImport.length })}
              </Button>
            </div>
          </CardFooter>
        </Card>
      ) : null}

      {step === "done" ? (
        <Card>
          <EmptyState
            icon={<CircleCheck />}
            title={t("athleteImport.doneTitle", { count: created })}
            description={t("athleteImport.doneHint")}
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <Button asChild><Link href="/athletes">{t("athletes.backToList")}</Link></Button>
                <Button variant="secondary" onClick={() => { setTable(null); setPreview(null); setStep("upload"); }}>{t("athleteImport.another")}</Button>
              </div>
            }
          />
        </Card>
      ) : null}
    </>
  );
}
