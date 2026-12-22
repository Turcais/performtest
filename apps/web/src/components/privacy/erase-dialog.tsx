"use client";

import { useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { errorKey } from "@/lib/errors";

const norm = (s: string) => s.trim().split(/\s+/).join(" ");

/** Geri alınamaz silme onayı: kişinin adı ya da e-postası elle yazılmadan düğme açılmaz. */
export function EraseDialog({
  open, title, confirmText, confirmLabel, disabled, onConfirm, onClose, children,
}: {
  open: boolean;
  title: string;
  confirmText: string;
  confirmLabel: string;
  disabled?: boolean;
  onConfirm: (typed: string) => Promise<void>;
  onClose: () => void;
  children: ReactNode;
}) {
  const t = useTranslations();
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function close() {
    setTyped("");
    setError(null);
    onClose();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onConfirm(norm(typed));
      close();
    } catch (err) {
      setError(t(`errors.${errorKey(err)}`));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o && !busy) close(); }}>
      <DialogContent title={title} closeLabel={t("common.close")}>
        <form onSubmit={submit} className="flex flex-col gap-5">
          <div className="flex flex-col gap-3 text-sm text-muted">{children}</div>
          <Notice tone="warning">{t("privacy.irreversible")}</Notice>
          <Field label={t("privacy.typeToConfirm", { text: norm(confirmText) })} required>
            <Input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" spellCheck={false} dir="auto" />
          </Field>
          {error ? <Notice tone="danger">{error}</Notice> : null}
          <div className="flex flex-wrap justify-end gap-2">
            <Button type="button" variant="secondary" onClick={close} disabled={busy}>{t("common.cancel")}</Button>
            <Button type="submit" variant="danger" loading={busy} disabled={disabled || norm(typed) !== norm(confirmText)}>{confirmLabel}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
