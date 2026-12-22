"use client";

import { ApiError, type TextEntry, type TextRef } from "@performetre/api-client";
import { localeInfo, type Locale } from "@performetre/i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createTranslator, useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";
import { EditedBadge, langProps, TextProblems, textProblemsOf, TextStatusBadge, useTextsChanged } from "./shared";

export function TextDialog({ target, onClose, onNext }: { target: TextRef | null; onClose: () => void; onNext?: () => void }) {
  const t = useTranslations("textsAdmin");
  const tc = useTranslations("common");
  const entry = useQuery({
    queryKey: ["admin", "texts", "entry", target],
    queryFn: () => api.texts.entry(target!),
    enabled: !!target,
    gcTime: 0, // her açılışta güncel metin
    refetchOnWindowFocus: false,
  });
  // Çakışmada (409) metin yeniden okunur ama yazılan çeviri kutuda kalır: anahtar parmak izini içermez.
  return (
    <Dialog open={!!target} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("editTitle", { language: target ? localeInfo[target.locale].nativeName : "" })}
        description={<code dir="ltr" className="break-all">{target?.key}</code>} closeLabel={tc("close")} className="max-w-3xl">
        {target && entry.data
          ? <Editor key={`${target.locale}|${target.area}|${target.key}`} e={entry.data} locale={target.locale} onClose={onClose} onNext={onNext} />
          : entry.isError ? <Notice tone="danger">{t("loadFailed")}</Notice> : <Skeleton className="h-80" />}
      </DialogContent>
    </Dialog>
  );
}

function Editor({ e, locale, onClose, onNext }: { e: TextEntry; locale: Locale; onClose: () => void; onNext?: () => void }) {
  const t = useTranslations("textsAdmin");
  const tc = useTranslations("common");
  const format = useFormatter();
  const qc = useQueryClient();
  const changed = useTextsChanged();
  const showError = useApiErrorToast();
  const isSource = locale === "tr";
  const [value, setValue] = useState(e.value ?? "");
  const [reviewed, setReviewed] = useState(true);

  const save = useMutation({
    mutationFn: (v: { value: string | null; next: boolean }) => api.texts.save({
      area: e.area, key: e.key, locale, value: v.value, reviewed: v.value !== null && !isSource && reviewed, fingerprint: e.fingerprint,
    }),
    onSuccess: async (_, v) => {
      toast.success(t(v.value === null ? "reverted" : "saved"));
      if (v.next && onNext) onNext();
      else onClose();
      await changed();
    },
    onError: (err) => {
      if (!textProblemsOf(err).length) showError(err);
      if (err instanceof ApiError && err.code === "texts.conflict") void qc.invalidateQueries({ queryKey: ["admin", "texts"] });
    },
  });
  const problems = textProblemsOf(save.error);
  const dirty = value !== (e.value ?? "");
  const canSave = !!value.trim() && (dirty || (!isSource && reviewed !== (e.status === "reviewed")));
  const others = Object.entries(e.others) as [Locale, string][];

  return (
    <form className="flex flex-col gap-5" onSubmit={(ev) => { ev.preventDefault(); if (canSave) save.mutate({ value, next: false }); }}>
      <div className="flex flex-wrap gap-1.5"><TextStatusBadge status={e.status} />{e.edited ? <EditedBadge /> : null}</div>
      {e.ignored ? <Notice tone="warning">{t("ignored")}<p className="mt-1 whitespace-pre-wrap font-medium" {...langProps(locale)}>{e.ignored}</p></Notice> : null}
      {e.status === "outdated" ? <Notice tone="warning">{t("outdatedHint")}</Notice> : null}
      {isSource ? <Notice tone="info">{t("sourceHint")}</Notice> : <Quote label={t("sourceText")} locale="tr" text={e.source} />}

      <Field label={isSource ? t("text") : t("translation")} hint={t(e.area === "catalog" ? "plainHint" : "textHint")} required>
        <Textarea rows={Math.min(12, Math.max(3, Math.ceil(value.length / 70)))} maxLength={2000} value={value} autoFocus {...langProps(locale)}
          onChange={(ev) => { setValue(ev.target.value); if (save.isError) save.reset(); }} />
      </Field>
      {e.placeholders.length ? (
        <p className="text-sm text-muted">{t("placeholders")}{" "}
          {e.placeholders.map((p) => <code key={p} dir="ltr" className="me-1.5 inline-block rounded bg-sunken px-1.5 py-0.5 text-fg">{`{${p}}`}</code>)}</p>
      ) : null}
      {problems.length ? <Notice tone="danger"><TextProblems problems={problems} /></Notice> : null}
      <Preview value={value} placeholders={e.placeholders} locale={locale} />

      {e.edited && e.builtin !== null ? <Quote label={t("builtinText")} locale={locale} text={e.builtin} /> : null}
      {others.length ? (
        <details>
          <summary className="flex min-h-11 cursor-pointer items-center text-sm font-medium text-primary">{t("otherLanguages")}</summary>
          <div className="flex flex-col gap-3">{others.map(([l, v]) => <Quote key={l} label={localeInfo[l].nativeName} locale={l} text={v} />)}</div>
        </details>
      ) : null}
      {e.history.length ? (
        <details>
          <summary className="flex min-h-11 cursor-pointer items-center text-sm font-medium text-primary">{t("history", { count: e.history.length })}</summary>
          <ol className="flex flex-col divide-y divide-border">
            {e.history.map((h) => (
              <li key={h.id} className="flex flex-col gap-1.5 py-3 text-sm">
                <p className="text-muted">{t(`historyAction.${h.action}`)} · {format.dateTime(new Date(h.changed_at), { dateStyle: "medium", timeStyle: "short" })}{h.changed_by ? ` · ${h.changed_by}` : ""}</p>
                {h.old_value !== null && h.old_value !== h.new_value ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="min-w-0 flex-1 whitespace-pre-wrap" {...langProps(locale)}>{h.old_value}</p>
                    <Button type="button" variant="secondary" size="sm" onClick={() => setValue(h.old_value!)}>{t("useOld")}</Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      {isSource ? null : (
        <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
          <input type="checkbox" className="size-5 accent-[var(--pf-primary)]" checked={reviewed} onChange={(ev) => setReviewed(ev.target.checked)} />
          {t("markReviewed")}
        </label>
      )}
      {/* Düğmeler başlangıç tarafında: arka arkaya kayıtta bildirim Kaydet'in üstünü kapatmaz. */}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={save.isPending} disabled={!canSave}>{tc("save")}</Button>
        {onNext ? <Button type="button" variant="secondary" disabled={save.isPending} onClick={() => (canSave ? save.mutate({ value, next: true }) : onNext())}>{t(canSave ? "saveNext" : "next")}</Button> : null}
        <Button type="button" variant="secondary" onClick={onClose}>{tc("cancel")}</Button>
        {e.edited ? <Button type="button" variant="ghost" disabled={save.isPending} onClick={() => save.mutate({ value: null, next: false })}>{t("revert")}</Button> : null}
      </div>
    </form>
  );
}

function Quote({ label, locale, text }: { label: string; locale: Locale; text: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-lg bg-sunken px-3.5 py-3 text-sm">
      <span className="text-muted">{label}</span>
      <p className="whitespace-pre-wrap" {...langProps(locale)}>{text}</p>
    </div>
  );
}

/** Metnin ekranda görüneceği hâl: yer tutucular ‹ad›, çoğul biçimler 1, 3 ve 12 ile. */
function Preview({ value, placeholders, locale }: { value: string; placeholders: string[]; locale: Locale }) {
  const t = useTranslations("textsAdmin");
  if (!placeholders.length || !value.trim()) return null;
  const plural = placeholders.filter((p) => new RegExp(`\\{\\s*${p}\\s*,\\s*plural`).test(value));
  const samples = plural.length ? [1, 3, 12] : [0];
  const lines = samples.map((n) => {
    let failed = false;
    const tr = createTranslator({ locale, messages: { x: value }, onError: () => { failed = true; }, getMessageFallback: () => "" });
    const args: Record<string, string | number> = Object.fromEntries(placeholders.map((p) => [p, plural.includes(p) ? n : `‹${p}›`]));
    const text = tr.markup("x", { ...args, b: (c: string) => c });
    return failed ? null : text;
  });
  return (
    <div className="flex flex-col gap-1 rounded-lg border border-border px-3.5 py-3 text-sm" aria-live="polite">
      <span className="text-muted">{t("preview")}</span>
      {lines.some((l) => l === null)
        ? <p className="text-danger">{t("previewFailed")}</p>
        : [...new Set(lines)].map((l) => <p key={l} className="whitespace-pre-wrap" {...langProps(locale)}>{l}</p>)}
    </div>
  );
}
