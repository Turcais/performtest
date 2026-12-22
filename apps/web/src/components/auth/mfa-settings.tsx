"use client";

import { CircleCheck, CircleDashed } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { useSessionUser } from "@/components/shell/session-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { MfaSetupFlow, RecoveryCodesPanel } from "./mfa-setup";

type Mode = "idle" | "setup" | "codes" | "disable";

/** Hesap ayarları: iki adımlı doğrulamayı aç, kurtarma kodlarını yenile, kapat (sistem yöneticisi kapatamaz). */
export function MfaSettings() {
  const t = useTranslations();
  const user = useSessionUser();
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("idle");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setMode("idle");
    setCodes(null);
    setPassword("");
    setCode("");
    setError(null);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "codes") {
        setCodes((await api.auth.mfaRecoveryCodes(password, code.trim())).recovery_codes);
      } else {
        await api.auth.mfaDisable(password, code.trim());
        toast.success(t("mfa.disabled"));
        reset();
        router.refresh();
      }
    } catch (err) {
      setCode("");
      setError(t(`errors.${errorKey(err)}`));
    } finally {
      setBusy(false);
    }
  }

  if (codes) return <RecoveryCodesPanel codes={codes} onDone={reset} doneLabel={t("mfa.recoverySaved")} />;
  if (mode === "setup")
    return (
      <MfaSetupFlow
        onCancel={reset}
        onDone={() => {
          toast.success(t("mfa.enabled"));
          reset();
          router.refresh();
        }}
      />
    );

  return (
    <div className="flex flex-col gap-5">
      {user.mfa_enabled ? (
        <Badge tone="success" className="self-start"><CircleCheck aria-hidden="true" />{t("mfa.statusOn")}</Badge>
      ) : (
        <Badge className="self-start"><CircleDashed aria-hidden="true" />{t("mfa.statusOff")}</Badge>
      )}
      {mode === "idle" ? (
        <div className="flex flex-wrap gap-2">
          {user.mfa_enabled ? (
            <>
              <Button variant="secondary" onClick={() => setMode("codes")}>{t("mfa.newRecovery")}</Button>
              {!user.is_superadmin ? <Button variant="secondary" onClick={() => setMode("disable")}>{t("mfa.disable")}</Button> : null}
            </>
          ) : (
            <Button onClick={() => setMode("setup")}>{t("mfa.setUp")}</Button>
          )}
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-5">
          <p className="text-sm text-muted">{t(mode === "codes" ? "mfa.newRecoveryBody" : "mfa.disableBody")}</p>
          <Field label={t("auth.currentPassword")} required>
            <Input type="password" autoComplete="current-password" dir="ltr" value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field label={t("mfa.code")} hint={t("mfa.codeOrRecoveryHint")} error={error} required>
            <Input autoComplete="one-time-code" dir="ltr" maxLength={40} value={code} onChange={(e) => setCode(e.target.value)} className="font-mono" />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant={mode === "disable" ? "danger" : "primary"} loading={busy} disabled={!password || code.trim().length < 6}>
              {t(mode === "codes" ? "mfa.newRecovery" : "mfa.disable")}
            </Button>
            <Button variant="secondary" onClick={reset}>{t("common.cancel")}</Button>
          </div>
        </form>
      )}
    </div>
  );
}
