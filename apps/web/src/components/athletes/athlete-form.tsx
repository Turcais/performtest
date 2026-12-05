"use client";

import { ApiError, type Athlete, type AthleteInput, type AthleteOptions, type PlausibilityWarning } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { TriangleAlert } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { useWarningText } from "@/components/work/common";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { useApiErrorToast } from "@/lib/use-api-error";

type FormState = {
  first_name: string; last_name: string; sex: "female" | "male" | ""; birth_date: string; age: string;
  height_cm: string; weight_kg: string; sport: string; level: string; group_name: string; weekly_training: string;
};
type FieldErr = { field: string; code: string; limit?: number | null };
export type AthleteWarning = { kind: string; [k: string]: unknown };

const UNKNOWN_TRAINING = "Bilinmiyor";

function fromAthlete(a: Athlete | null): FormState {
  return {
    first_name: a?.first_name ?? "", last_name: a?.last_name ?? "", sex: (a?.sex as FormState["sex"]) ?? "",
    birth_date: a?.birth_date ?? "", age: a?.profile_age != null && !a.birth_date ? String(a.profile_age) : "",
    height_cm: a?.height_cm != null ? String(a.height_cm) : "", weight_kg: a?.weight_kg != null ? String(a.weight_kg) : "",
    sport: a?.sport ?? "", level: a?.level ?? "", group_name: a?.group_name ?? "",
    weekly_training: a?.weekly_training || UNKNOWN_TRAINING,
  };
}

/** "32,5" ve "32.5" ikisi de sayı (eski formda olduğu gibi); boş → null. */
export function parseNumber(s: string): number | null {
  const v = s.trim().replace(/\s/g, "").replace(",", ".");
  if (!v) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : Number.NaN;
}

function ageFromBirth(iso: string): number | null {
  if (!iso) return null;
  const b = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(b.getTime())) return null;
  const now = new Date();
  let y = now.getFullYear() - b.getFullYear();
  if (now.getMonth() < b.getMonth() || (now.getMonth() === b.getMonth() && now.getDate() < b.getDate())) y -= 1;
  return y >= 0 ? y : null;
}

export function useOptionLabel() {
  const t = useTranslations("athleteOptions");
  const opts = useQuery({ queryKey: ["athlete-options"], queryFn: () => api.athletes.options(), staleTime: Infinity });
  return {
    options: opts.data,
    label: (kind: "sports" | "levels" | "training", value: string): string => {
      const o = opts.data?.[kind].find((x) => x.value === value);
      return o ? t(`${kind}.${o.code}`) : value || "—";
    },
  };
}

/** Sporcu profil uyarısının metni (yaş–doğum uyuşmazlığı, boy = kilo, olağandışı boy/kilo, aynı ad). */
export function useAthleteWarningText() {
  const t = useTranslations("athletes.warnings");
  const wt = useWarningText();
  return (w: AthleteWarning): string => {
    if (w.kind === "age_birth_mismatch") return t("ageBirth", { age: Number(w.age), fromBirth: Number(w.age_from_birth) });
    if (w.kind === "height_equals_weight") return t("heightWeight", { value: Number(w.value) });
    if (w.kind === "duplicate_name") return t("duplicate", { count: Number(w.count ?? 1) });
    if (w.kind === "duplicate_in_file") return t("duplicateInFile", { row: Number(w.row) + 1 });
    if (w.kind.startsWith("profile_")) {
      return wt({ ...(w as unknown as PlausibilityWarning), kind: w.kind.slice(8) as PlausibilityWarning["kind"] });
    }
    return w.kind;
  };
}

export function AthleteFormDialog({
  clubId, athlete, open, onClose, onSaved,
}: {
  clubId: string; athlete: Athlete | null; open: boolean; onClose: () => void; onSaved: (a: Athlete, created: boolean) => void;
}) {
  const t = useTranslations();
  const showError = useApiErrorToast();
  const warnText = useAthleteWarningText();
  const { options, label } = useOptionLabel();
  const [form, setForm] = useState<FormState>(() => fromAthlete(athlete));
  const [errors, setErrors] = useState<FieldErr[]>([]);
  const [warnings, setWarnings] = useState<AthleteWarning[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setForm(fromAthlete(athlete));
      setErrors([]);
      setWarnings([]);
      setConfirmed(false);
    }
  }, [open, athlete]);

  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => {
    setForm((f) => ({ ...f, [k]: v }));
    setWarnings([]);
    setConfirmed(false);
  };
  const derivedAge = ageFromBirth(form.birth_date);
  const err = (field: string) => {
    const e = errors.find((x) => x.field === field);
    return e ? t(`athletes.fieldErrors.${e.code}`, { limit: e.limit ?? 0 }) : undefined;
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    const nums = { age: parseNumber(form.age), height_cm: parseNumber(form.height_cm), weight_kg: parseNumber(form.weight_kg) };
    const local: FieldErr[] = Object.entries(nums)
      .filter(([, v]) => Number.isNaN(v))
      .map(([field]) => ({ field, code: "not_a_number" }));
    if (local.length) {
      setErrors(local);
      return;
    }
    const body: AthleteInput = {
      first_name: form.first_name, last_name: form.last_name, sex: form.sex || null,
      birth_date: form.birth_date || null, age: form.birth_date ? null : nums.age,
      height_cm: nums.height_cm, weight_kg: nums.weight_kg, sport: form.sport, level: form.level,
      group_name: form.group_name, weekly_training: form.weekly_training, confirm_warnings: confirmed,
    };
    setBusy(true);
    try {
      const saved = athlete ? await api.athletes.update(athlete.id, body) : await api.athletes.create(clubId, body);
      onSaved(saved, !athlete);
    } catch (ex) {
      if (ex instanceof ApiError && ex.code === "athletes.invalid") {
        setErrors((ex.details.fields as FieldErr[]) ?? []);
      } else if (ex instanceof ApiError && ex.code === "athletes.confirm_warnings") {
        setErrors([]);
        setWarnings((ex.details.warnings as AthleteWarning[]) ?? []);
      } else {
        showError(ex);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => (o ? null : onClose())}>
      <DialogContent
        title={athlete ? t("athletes.editTitle") : t("athletes.newTitle")}
        description={t("athletes.formHint")}
        closeLabel={t("common.close")}
        className="max-w-2xl"
      >
        <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label={t("athletes.firstName")} required error={err("first_name")}>
              <Input value={form.first_name} onChange={(e) => set("first_name", e.target.value)} autoComplete="off" maxLength={100} />
            </Field>
            <Field label={t("athletes.lastName")} required error={err("last_name")}>
              <Input value={form.last_name} onChange={(e) => set("last_name", e.target.value)} autoComplete="off" maxLength={100} />
            </Field>
          </div>

          <fieldset className="flex flex-col gap-1.5">
            <legend className="pb-1.5 text-sm font-medium">
              {t("athletes.sex")}<span className="ms-0.5 text-danger" aria-hidden="true">*</span>
            </legend>
            <div className="grid grid-cols-2 gap-2" role="radiogroup">
              {(["female", "male"] as const).map((s) => (
                <label
                  key={s}
                  className={cn(
                    "flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-md border px-3 text-sm font-medium",
                    form.sex === s ? "border-primary bg-primary-soft text-on-primary-soft" : "border-border bg-surface text-fg hover:bg-sunken",
                  )}
                >
                  <input type="radio" name="sex" value={s} checked={form.sex === s} onChange={() => set("sex", s)} className="size-4 accent-[var(--pf-primary)]" />
                  {t(`athletes.sexValue.${s}`)}
                </label>
              ))}
            </div>
            {err("sex") ? <p className="text-xs text-danger" role="alert">{err("sex")}</p> : null}
          </fieldset>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Field label={t("athletes.birthDate")} hint={t("athletes.birthDateHint")} error={err("birth_date")}>
              <Input type="date" value={form.birth_date} onChange={(e) => set("birth_date", e.target.value)} max={new Date().toISOString().slice(0, 10)} />
            </Field>
            <Field
              label={t("athletes.age")}
              required={!form.birth_date}
              hint={derivedAge != null ? t("athletes.ageFromBirth", { age: derivedAge }) : undefined}
              error={err("age")}
            >
              <Input
                inputMode="numeric"
                value={derivedAge != null ? String(derivedAge) : form.age}
                disabled={derivedAge != null}
                onChange={(e) => set("age", e.target.value)}
              />
            </Field>
            <Field label={t("athletes.height")} required error={err("height_cm")}>
              <Input inputMode="decimal" value={form.height_cm} onChange={(e) => set("height_cm", e.target.value)} placeholder="140" />
            </Field>
            <Field label={t("athletes.weight")} required error={err("weight_kg")}>
              <Input inputMode="decimal" value={form.weight_kg} onChange={(e) => set("weight_kg", e.target.value)} placeholder="32,5" />
            </Field>
            <Field label={t("athletes.sport")} error={err("sport")}>
              <OptionSelect value={form.sport} onChange={(v) => set("sport", v)} items={options?.sports} kind="sports" label={label} />
            </Field>
            <Field label={t("athletes.level")} error={err("level")}>
              <OptionSelect value={form.level} onChange={(v) => set("level", v)} items={options?.levels} kind="levels" label={label} />
            </Field>
            <Field label={t("athletes.group")} hint={t("athletes.groupHint")} error={err("group_name")}>
              <Input value={form.group_name} onChange={(e) => set("group_name", e.target.value)} maxLength={120} />
            </Field>
            <Field label={t("athletes.training")} error={err("weekly_training")}>
              <Select value={form.weekly_training} onChange={(e) => set("weekly_training", e.target.value)}>
                {(options?.training ?? []).map((o) => (
                  <option key={o.code} value={o.value}>{label("training", o.value)}</option>
                ))}
              </Select>
            </Field>
          </div>

          {warnings.length ? (
            <div className="flex flex-col gap-3 rounded-lg border border-warning/40 bg-warning-soft p-4" role="alert">
              <p className="flex items-center gap-2 text-sm font-semibold">
                <TriangleAlert className="size-4 text-warning" aria-hidden="true" />
                {t("athletes.checkValues")}
              </p>
              <ul className="list-disc ps-5 text-sm">
                {warnings.map((w, i) => <li key={i}>{warnText(w)}</li>)}
              </ul>
              <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm font-medium">
                <input type="checkbox" className="size-5 accent-[var(--pf-primary)]" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                {t("athletes.confirmValues")}
              </label>
            </div>
          ) : null}

          <div className="flex justify-end gap-3 border-t border-border pt-4">
            <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy} disabled={warnings.length > 0 && !confirmed}>{t("common.save")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function OptionSelect({
  value, onChange, items, kind, label,
}: {
  value: string; onChange: (v: string) => void; items?: AthleteOptions["sports"]; kind: "sports" | "levels";
  label: (kind: "sports" | "levels" | "training", value: string) => string;
}) {
  const t = useTranslations("common");
  const known = items?.some((o) => o.value === value);
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("notSpecified")}</option>
      {value && !known ? <option value={value}>{value}</option> : null}
      {(items ?? []).map((o) => <option key={o.code} value={o.value}>{label(kind, o.value)}</option>)}
    </Select>
  );
}
