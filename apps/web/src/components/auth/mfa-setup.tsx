"use client";

import { ApiError, type MfaSetup } from "@performetre/api-client";
import qrcode from "qrcode-generator";
import { Download } from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { saveFile } from "@/lib/save-file";

/** Karekod tarayıcıda çizilir: gizli anahtar hiçbir dış hizmete gitmez. Zemin her temada beyaz (okunabilirlik). */
function QrCode({ value, label }: { value: string; label: string }) {
  const { size, path } = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(value);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c + 4},${r + 4}h1v1h-1z`;
    return { size: n + 8, path: d };
  }, [value]);
  return (
    <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label={label} shapeRendering="crispEdges" className="size-48 shrink-0 rounded-lg bg-white text-black ring-1 ring-border">
      <path d={path} fill="currentColor" />
    </svg>
  );
}

export function RecoveryCodesPanel({ codes, onDone, doneLabel }: { codes: string[]; onDone: () => void; doneLabel: string }) {
  const t = useTranslations("mfa");
  const text = codes.join("\n");
  return (
    <div className="flex flex-col gap-5">
      <Notice tone="warning">{t("recoveryBody")}</Notice>
      <ul className="grid grid-cols-1 gap-x-6 gap-y-1.5 rounded-lg border border-border bg-sunken p-4 min-[26rem]:grid-cols-2" dir="ltr" aria-label={t("recoveryTitle")}>
        {codes.map((c) => <li key={c} className="select-all whitespace-nowrap font-mono text-sm text-fg">{c}</li>)}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <CopyButton text={text} />
        <Button variant="secondary" onClick={() => saveFile({ blob: new Blob([`Performetre\n\n${text}\n`], { type: "text/plain" }), filename: "performetre-recovery-codes.txt" })}>
          <Download aria-hidden="true" />{t("recoveryDownload")}
        </Button>
        <Button className="ms-auto" onClick={onDone}>{doneLabel}</Button>
      </div>
    </div>
  );
}

/** Kurulum: parola → karekod + kod → kurtarma kodları. */
export function MfaSetupFlow({ onDone, onCancel }: { onDone: () => void; onCancel?: () => void }) {
  const t = useTranslations();
  const [password, setPassword] = useState("");
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(e: FormEvent, fn: () => Promise<void>) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(t(`errors.${errorKey(err)}`));
      if (err instanceof ApiError && err.code === "auth.mfa_invalid") setCode("");
    } finally {
      setBusy(false);
    }
  }

  if (codes) return <RecoveryCodesPanel codes={codes} onDone={onDone} doneLabel={t("mfa.recoverySaved")} />;

  if (!setup)
    return (
      <form className="flex flex-col gap-5" onSubmit={(e) => run(e, async () => { setSetup(await api.auth.mfaSetup(password)); setPassword(""); })}>
        <Field label={t("auth.currentPassword")} hint={t("mfa.passwordHint")} error={error} required>
          <Input type="password" autoComplete="current-password" dir="ltr" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" loading={busy} disabled={!password}>{t("mfa.start")}</Button>
          {onCancel ? <Button variant="secondary" onClick={onCancel}>{t("common.cancel")}</Button> : null}
        </div>
      </form>
    );

  return (
    <form
      className="flex flex-col gap-6"
      onSubmit={(e) => run(e, async () => setCodes((await api.auth.mfaConfirm(code)).recovery_codes))}
    >
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium">{t("mfa.step1")}</p>
        <p className="text-sm text-muted">{t("mfa.step1Body")}</p>
        <QrCode value={setup.otpauth_uri} label={t("mfa.qrLabel")} />
        <p className="text-sm text-muted">{t("mfa.manual")}</p>
        <div className="flex items-center gap-2 rounded-lg border border-border bg-sunken p-2 ps-4">
          <code dir="ltr" className="min-w-0 flex-1 select-all break-words font-mono text-sm text-fg">{setup.secret.match(/.{1,4}/g)?.join(" ")}</code>
          <CopyButton text={setup.secret} />
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium">{t("mfa.step2")}</p>
        <Field label={t("mfa.code")} hint={t("mfa.codeHint")} error={error} required>
          <Input
            inputMode="numeric"
            autoComplete="one-time-code"
            dir="ltr"
            value={code}
            maxLength={6}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            className="max-w-40 font-mono text-lg tracking-widest"
          />
        </Field>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={busy} disabled={code.length !== 6}>{t("mfa.enable")}</Button>
        {onCancel ? <Button variant="secondary" onClick={onCancel}>{t("common.cancel")}</Button> : null}
      </div>
    </form>
  );
}
