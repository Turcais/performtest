"use client";

import type { TextImport } from "@performetre/api-client";
import { localeInfo, type Locale } from "@performetre/i18n";
import { useMutation } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { api } from "@/lib/api-browser";
import { fileToBase64 } from "@/lib/file-base64";
import { saveFile } from "@/lib/save-file";
import { useApiErrorToast } from "@/lib/use-api-error";
import { langProps, TextProblems, useTextsChanged } from "./shared";

const check = "flex min-h-11 cursor-pointer items-center gap-3 text-sm";
const box = "size-5 accent-[var(--pf-primary)]";

export function ExportDialog({ open, locale, onClose }: { open: boolean; locale: Locale; onClose: () => void }) {
  const t = useTranslations("textsAdmin");
  const tc = useTranslations("common");
  const showError = useApiErrorToast();
  const isSource = locale === "tr";
  const [format, setFormat] = useState<"xliff" | "json">("xliff");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const run = useMutation({
    mutationFn: () => api.texts.export({ locale, format: isSource ? "json" : format, only_open: !isSource && onlyOpen }),
    onSuccess: (f) => { saveFile(f); onClose(); },
    onError: showError,
  });
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("exportTitle", { language: localeInfo[locale].nativeName })} description={t("exportHint")} closeLabel={tc("close")}>
        <div className="flex flex-col gap-4">
          {isSource ? <Notice tone="info">{t("exportSource")}</Notice> : (
            <>
              <Field label={t("format")} hint={t("formatHint")}>
                <Select value={format} onChange={(e) => setFormat(e.target.value as "xliff" | "json")}>
                  <option value="xliff">XLIFF 1.2 (.xlf)</option>
                  <option value="json">JSON (.json)</option>
                </Select>
              </Field>
              <label className={check}><input type="checkbox" className={box} checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />{t("onlyOpen")}</label>
            </>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={onClose}>{tc("cancel")}</Button>
            <Button loading={run.isPending} onClick={() => run.mutate()}>{t("download")}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function ImportDialog({ open, locale, onClose }: { open: boolean; locale: Locale; onClose: () => void }) {
  const t = useTranslations("textsAdmin");
  const tc = useTranslations("common");
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("importTitle", { language: localeInfo[locale].nativeName })} description={t("importHint")} closeLabel={tc("close")} className="max-w-3xl">
        {open ? <ImportForm locale={locale} onClose={onClose} /> : null}
      </DialogContent>
    </Dialog>
  );
}

function ImportForm({ locale, onClose }: { locale: Locale; onClose: () => void }) {
  const t = useTranslations("textsAdmin");
  const tc = useTranslations("common");
  const showError = useApiErrorToast();
  const changed = useTextsChanged();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<{ filename: string; content_base64: string } | null>(null);
  const [reviewed, setReviewed] = useState(false);
  const [preview, setPreview] = useState<TextImport | null>(null);

  const read = useMutation({
    mutationFn: async (v: { file: { filename: string; content_base64: string }; reviewed: boolean }) =>
      api.texts.import({ ...v.file, locale, reviewed: v.reviewed }),
    onSuccess: setPreview,
    onError: (e) => { setPreview(null); showError(e); },
  });
  const apply = useMutation({
    mutationFn: () => api.texts.import({ ...file!, locale, reviewed, apply_revision: preview!.revision }),
    onSuccess: async (r) => {
      toast.success(t("imported", { count: r.changes.length }));
      onClose();
      await changed();
    },
    onError: (e) => { showError(e); if (file) read.mutate({ file, reviewed }); },
  });
  const choose = async (f: File | undefined) => {
    if (!f) return;
    const next = { filename: f.name, content_base64: await fileToBase64(f) };
    setFile(next);
    read.mutate({ file: next, reviewed });
  };
  const nothing = !!preview && !preview.changes.length && !preview.reviewed;

  return (
    <div className="flex flex-col gap-4">
      <input ref={input} type="file" accept=".xlf,.xliff,.json" className="sr-only" tabIndex={-1} aria-hidden="true"
        onChange={(e) => { void choose(e.target.files?.[0]); e.target.value = ""; }} />
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" loading={read.isPending} onClick={() => input.current?.click()}><FileUp aria-hidden="true" />{t("chooseFile")}</Button>
        {file ? <bdi className="min-w-0 break-all text-sm text-muted">{file.filename}</bdi> : null}
      </div>
      <label className={check}>
        <input type="checkbox" className={box} checked={reviewed} disabled={read.isPending}
          onChange={(e) => { setReviewed(e.target.checked); if (file) read.mutate({ file, reviewed: e.target.checked }); }} />
        {t("importReviewed")}
      </label>
      {preview ? (
        <div className="flex flex-col gap-3" aria-live="polite">
          <Notice tone="info">{nothing ? t("importNothing") : t("importSummary", { changes: preview.changes.length, reviewed: preview.reviewed, unchanged: preview.unchanged })}</Notice>
          {preview.unknown ? <Notice tone="warning">{t("importUnknown", { count: preview.unknown })}</Notice> : null}
          {preview.source_changed ? <Notice tone="warning">{t("importStale", { count: preview.source_changed })}</Notice> : null}
          {preview.problems.length ? (
            <Notice tone="danger"><p className="font-medium">{t("importProblems", { count: preview.problems.length })}</p>
              <div className="max-h-40 overflow-y-auto"><TextProblems problems={preview.problems} /></div></Notice>
          ) : null}
          {preview.changes.length ? (
            <ul className="flex max-h-72 flex-col divide-y divide-border overflow-y-auto rounded-lg border border-border px-4" tabIndex={0} aria-label={t("changesLabel")}>
              {preview.changes.slice(0, 200).map((c) => (
                <li key={`${c.area}.${c.key}`} className="flex flex-col gap-1 py-3 text-sm">
                  <code dir="ltr" className="break-all text-muted">{c.key}</code>
                  {c.old !== null ? <del className="whitespace-pre-wrap text-muted" {...langProps(locale)}>{c.old}</del> : null}
                  <ins className="whitespace-pre-wrap font-medium no-underline" {...langProps(locale)}>{c.new}</ins>
                </li>
              ))}
            </ul>
          ) : null}
          {preview.changes.length > 200 ? <p className="text-sm text-muted">{t("moreChanges", { count: preview.changes.length - 200 })}</p> : null}
        </div>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>{tc("cancel")}</Button>
        <Button loading={apply.isPending} disabled={!preview || nothing || read.isPending} onClick={() => apply.mutate()}>{t("importApply")}</Button>
      </div>
    </div>
  );
}
