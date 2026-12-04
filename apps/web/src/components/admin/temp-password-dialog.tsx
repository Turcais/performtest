"use client";

import { Check, Copy, ShieldAlert } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";

export function TempPasswordDialog({ password, onClose }: { password: string | null; onClose: () => void }) {
  const t = useTranslations();
  const [copied, setCopied] = useState(false);
  return (
    <Dialog open={!!password} onOpenChange={(o) => { if (!o) { setCopied(false); onClose(); } }}>
      <DialogContent title={t("users.tempTitle")} closeLabel={t("common.close")}>
        <div className="flex flex-col gap-5">
          <div className="flex items-start gap-2.5 rounded-lg bg-warning-soft px-3.5 py-3 text-sm text-warning">
            <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <p>{t("users.tempBody")}</p>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-border bg-sunken p-2 ps-4">
            <code dir="ltr" className="flex-1 select-all font-mono text-lg tracking-wide text-fg">{password}</code>
            <Button
              variant="secondary"
              onClick={async () => {
                await navigator.clipboard.writeText(password ?? "");
                setCopied(true);
              }}
            >
              {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
              {copied ? t("common.copied") : t("common.copy")}
            </Button>
          </div>
          <Button className="self-end" onClick={() => { setCopied(false); onClose(); }}>{t("users.tempDone")}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
