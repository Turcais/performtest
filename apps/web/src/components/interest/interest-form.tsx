"use client";

import type { Athlete, InterestDefinition, InterestSurveyInput } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CircleHelp, Frown, Heart, Meh, Smile, ThumbsDown, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { todayIso } from "@/components/sessions/queue";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { fullName } from "@/components/work/common";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { useApiErrorToast } from "@/lib/use-api-error";

const SCALE = [1, 2, 3, 4, 5, 0] as const;
// Simge + sözcük: okumaya yeni başlayan çocuk da ayırt eder; renk anlam taşımaz.
const FACES: Record<(typeof SCALE)[number], LucideIcon> = { 1: ThumbsDown, 2: Frown, 3: Meh, 4: Smile, 5: Heart, 0: CircleHelp };
type Side = InterestSurveyInput["preferences"][string];
const SIDES: Side[] = ["a", "both", "b"];

export function InterestFormScreen({ id }: { id: string }) {
  const t = useTranslations();
  const athlete = useQuery({ queryKey: ["athlete", id], queryFn: () => api.athletes.get(id), retry: false });
  const definition = useQuery({ queryKey: ["interest-definition"], queryFn: () => api.interest.definition(), staleTime: Infinity });
  if (athlete.isLoading || definition.isLoading) return <Skeleton className="h-96" />;
  if (!athlete.data || !definition.data || athlete.data.anonymized_at)
    return <Card><EmptyState title={t("errors.common_not_found")} /></Card>;
  return <Form athlete={athlete.data} definition={definition.data} />;
}

function Options<T extends string | number>({ legend, name, options, value, onChange }: {
  legend: string; name: string; value: T | undefined; onChange: (v: T) => void;
  options: { value: T; label: string; icon?: LucideIcon }[];
}) {
  return (
    <fieldset className="flex flex-col gap-3 py-5" id={`q-${name}`}>
      <legend className="float-start w-full pb-3 text-base font-medium">{legend}</legend>
      <div className={cn("clear-both grid gap-2", options.length > 3 ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-6" : "grid-cols-1 sm:grid-cols-3")}>
        {options.map(({ value: v, label, icon: Icon }) => (
          <label key={v} className={cn(
            "flex min-h-14 cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-primary/40",
            value === v ? "border-primary bg-primary-soft font-semibold text-on-primary-soft" : "border-border bg-surface hover:bg-sunken",
          )}>
            <input type="radio" name={name} className="sr-only" checked={value === v} onChange={() => onChange(v)} />
            {Icon ? <Icon className="size-5 shrink-0" aria-hidden="true" /> : null}
            <span>{label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Form({ athlete: a, definition: d }: { athlete: Athlete; definition: InterestDefinition }) {
  const t = useTranslations();
  const router = useRouter();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [date, setDate] = useState(todayIso());
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [prefs, setPrefs] = useState<Record<string, Side>>({});
  const [busy, setBusy] = useState(false);
  const total = d.items.length + d.preferences.length;
  const done = Object.keys(answers).length + Object.keys(prefs).length;

  async function save() {
    // İlk boş soruya götürür
    const missing = [...d.items.map((i) => i.code).filter((c) => answers[c] === undefined), ...d.preferences.filter((c) => !prefs[c])][0];
    if (missing) {
      document.getElementById(`q-${missing}`)?.scrollIntoView({ block: "center" });
      toast.error(t("errors.interest_incomplete"));
      return;
    }
    setBusy(true);
    try {
      await api.interest.create(a.id, { surveyed_on: date, answers, preferences: prefs });
      toast.success(t("interest.saved"));
      void qc.invalidateQueries({ queryKey: ["interest", a.id] });
      router.push(`/athletes/${a.id}`);
    } catch (e) {
      showError(e);
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6 pb-28">
      <Button variant="ghost" asChild className="-ms-3 self-start">
        <Link href={`/athletes/${a.id}`}><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("interest.back")}</Link>
      </Button>
      <PageHeader eyebrow={fullName(a)} title={t("interest.title")} />
      <Notice tone="warning">{t("interest.disclaimer")}</Notice>
      <Notice tone="info">{t("interest.howTo")}</Notice>
      <Card>
        <CardContent className="pt-6">
          <Field label={t("interest.date")} className="max-w-xs">
            <Input type="date" value={date} max={todayIso()} min={a.birth_date ?? undefined} onChange={(e) => setDate(e.target.value)} />
          </Field>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>{t("interest.question")}</CardTitle></CardHeader>
        <CardContent className="divide-y divide-border">
          {d.items.map(({ code }, i) => (
            <Options key={code} name={code} legend={`${i + 1}. ${t(`interest.item.${code as "I2-TOP1"}`)}`} value={answers[code]}
              onChange={(v) => setAnswers((x) => ({ ...x, [code]: v }))}
              options={SCALE.map((v) => ({ value: v as number, label: t(`interest.scale.${v}`), icon: FACES[v] }))} />
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>{t("interest.preferenceQuestion")}</CardTitle><CardDescription>{t("interest.preferenceNote")}</CardDescription></CardHeader>
        <CardContent className="divide-y divide-border">
          {d.preferences.map((code, i) => {
            const label = (s: Side) => (s === "both" ? t("interest.both") : t(`interest.preference.${code as "T-TAKIM"}.${s}`));
            return (
              <Options key={code} name={code} legend={`${d.items.length + i + 1}. ${label("a")} / ${label("b")}`} value={prefs[code]}
                onChange={(v) => setPrefs((x) => ({ ...x, [code]: v }))} options={SIDES.map((s) => ({ value: s, label: label(s) }))} />
            );
          })}
        </CardContent>
      </Card>
      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 backdrop-blur lg:start-[17rem]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
          <p className="min-w-0 flex-1 text-sm font-medium tabular" role="status">{t("interest.progress", { done, total })}</p>
          {done && done < total ? (
            <Button variant="ghost" onClick={() => {
              setAnswers((x) => ({ ...Object.fromEntries(d.items.map((i) => [i.code, 0])), ...x }));
              setPrefs((x) => ({ ...Object.fromEntries(d.preferences.map((c) => [c, "both" as Side])), ...x }));
            }}>{t("interest.fillRest")}</Button>
          ) : null}
          <Button loading={busy} disabled={!done || !date} onClick={() => void save()}>{t("interest.save")}</Button>
        </div>
      </div>
    </div>
  );
}
