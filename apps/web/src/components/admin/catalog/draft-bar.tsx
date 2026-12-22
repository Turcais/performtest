"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Rocket, Undo2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Notice } from "@/components/ui/notice";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api-browser";
import { ConfirmDialog } from "../confirm-dialog";
import { ChangeList, ProblemList, useDraftSaved } from "./shared";

/** Yayınlanmamış değişiklikler: sayı, gözden geçirip yayınlama, vazgeçme. Değişiklik yoksa görünmez. */
export function DraftBar() {
  const t = useTranslations("catalogAdmin");
  const tc = useTranslations("common");
  const qc = useQueryClient();
  const { refresh, onError } = useDraftSaved();
  const [open, setOpen] = useState<"publish" | "discard" | null>(null);
  const [note, setNote] = useState("");
  const draft = useQuery({ queryKey: ["admin", "catalog", "draft"], queryFn: () => api.catalogAdmin.draft() });
  const d = draft.data;

  const publish = useMutation({
    mutationFn: () => api.catalogAdmin.publish(d!.version, note.trim()),
    onSuccess: async (r) => {
      toast.success(t("published", { id: r.id }));
      setOpen(null);
      setNote("");
      await refresh();
      void qc.invalidateQueries({ queryKey: ["catalog"] });
    },
    onError,
  });
  const discard = useMutation({
    mutationFn: () => api.catalogAdmin.discard(d!.version),
    onSuccess: async () => {
      toast.success(t("discarded"));
      setOpen(null);
      await refresh();
    },
    onError,
  });
  if (!d?.changes.length) return null;

  return (
    <>
      <div className="mb-6 flex flex-col gap-3 rounded-xl border border-border bg-warning-soft px-5 py-4 sm:flex-row sm:items-center sm:justify-between" role="status">
        <div className="text-sm">
          <p className="font-semibold text-warning">{t("draftTitle", { count: d.changes.length })}</p>
          <p className="text-fg">{t("draftHint")}</p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setOpen("discard")}><Undo2 aria-hidden="true" />{t("discard")}</Button>
          <Button onClick={() => setOpen("publish")}><Rocket aria-hidden="true" />{t("review")}</Button>
        </div>
      </div>

      <Dialog open={open === "publish"} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent title={t("publishTitle")} description={t("publishHint")} closeLabel={tc("close")} className="max-w-2xl">
          <div className="flex flex-col gap-4">
            <ChangeList changes={d.changes} />
            {d.errors.length ? <Notice tone="danger"><p className="font-medium">{t("errorsTitle")}</p><ProblemList problems={d.errors} /></Notice> : null}
            {d.warnings.length ? <Notice tone="warning"><p className="font-medium">{t("warningsTitle")}</p><ProblemList problems={d.warnings} /></Notice> : null}
            <Field label={t("note")} hint={t("noteHint")} required>
              <Textarea rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
            </Field>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setOpen(null)}>{tc("cancel")}</Button>
              <Button loading={publish.isPending} disabled={note.trim().length < 3 || d.errors.length > 0} onClick={() => publish.mutate()}>{t("publish")}</Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
      <ConfirmDialog open={open === "discard"} danger busy={discard.isPending} title={t("discardTitle")} confirmLabel={t("discard")}
        body={t("discardBody", { count: d.changes.length })} onConfirm={() => discard.mutate()} onCancel={() => setOpen(null)} />
    </>
  );
}
