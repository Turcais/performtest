"use client";

import type { AdminUser } from "@performetre/api-client";
import { useLocale, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";

/** Gerekçe olmadan başlamaz; başlayınca sayfa baştan yüklenir (önbellekte yöneticinin verisi kalmaz). */
export function ImpersonateDialog({ user, onClose }: { user: AdminUser; onClose: () => void }) {
  const t = useTranslations();
  const locale = useLocale();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (reason.trim().length < 5) {
      setError(t("impersonation.reasonShort"));
      return;
    }
    setBusy(true);
    try {
      await api.admin.impersonate(user.id, reason.trim());
      window.location.assign(`/${locale}`);
    } catch (err) {
      setError(t(`errors.${errorKey(err)}`));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent title={t("impersonation.start")} description={<><bdi>{user.full_name}</bdi> · <bdi dir="ltr">{user.email}</bdi></>} closeLabel={t("common.close")}>
        <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
          <Notice tone="info">{t("impersonation.about")}</Notice>
          <Field label={t("impersonation.reason")} hint={t("impersonation.reasonHint")} error={error} required>
            <Input value={reason} maxLength={300} autoComplete="off" onChange={(e) => { setReason(e.target.value); setError(null); }} />
          </Field>
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="secondary" onClick={onClose} disabled={busy}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy}>{t("impersonation.begin")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
