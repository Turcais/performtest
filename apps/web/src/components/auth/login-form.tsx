"use client";

import { ApiError } from "@performetre/api-client";
import { CircleAlert, CircleCheck, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";

/** Yalnız uygulama içi göreli yol kabul edilir (açık yönlendirme engeli). */
function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  return value;
}

export function LoginForm() {
  const t = useTranslations();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  // Parola doğrulandı, ikinci adım bekleniyor.
  const [needCode, setNeedCode] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);

  const notice = params.get("signedOut") ? t("auth.signedOut") : null;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const { user } = await api.auth.login(email.trim(), password, "web", needCode ? code.trim() : undefined);
      const target = user.must_change_password ? "/change-password" : safeNext(params.get("next"));
      // Kullanıcının tercih ettiği dile geç; tam yükleme ile sunucu düzeni yeni oturumu okur.
      window.location.assign(`/${user.preferred_locale}${target === "/" ? "" : target}`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "auth.mfa_required") {
        setNeedCode(true);
        setBusy(false);
        return;
      }
      if (err instanceof ApiError && err.code === "auth.mfa_invalid") setCode("");
      setError(t(`errors.${errorKey(err)}`));
      if (err instanceof ApiError && err.code === "auth.invalid_credentials") setPassword("");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
      {notice && !error ? (
        <div className="flex items-start gap-2.5 rounded-lg bg-success-soft px-3.5 py-3 text-sm text-success" role="status">
          <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {notice}
        </div>
      ) : null}
      {error ? (
        <div className="flex items-start gap-2.5 rounded-lg bg-danger-soft px-3.5 py-3 text-sm text-danger" role="alert">
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {error}
        </div>
      ) : null}

      {needCode ? (
        <>
          <p className="text-sm text-muted">{t("mfa.loginBody")}</p>
          <Field label={t("mfa.code")} hint={t("mfa.codeOrRecoveryHint")} required>
            <Input
              name="one-time-code"
              autoComplete="one-time-code"
              autoCapitalize="characters"
              spellCheck={false}
              dir="ltr"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              maxLength={40}
              className="font-mono tracking-widest"
              autoFocus
              required
            />
          </Field>
          <Button type="submit" size="lg" loading={busy} disabled={code.trim().length < 6} className="mt-1 w-full">
            {busy ? t("auth.submitting") : t("mfa.verify")}
          </Button>
          <Button variant="ghost" onClick={() => { setNeedCode(false); setCode(""); setPassword(""); setError(null); }}>
            {t("mfa.backToLogin")}
          </Button>
        </>
      ) : (
        <>
      <Field label={t("auth.email")} required>
        <Input
          type="email"
          name="email"
          autoComplete="username"
          inputMode="email"
          dir="ltr"
          placeholder={t("auth.emailPlaceholder")}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          autoFocus
        />
      </Field>

      <Field label={t("auth.password")} required>
        <div className="relative">
          <Input
            type={show ? "text" : "password"}
            name="password"
            autoComplete="current-password"
            dir="ltr"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="pe-12"
            required
          />
          <button
            type="button"
            onClick={() => setShow((s) => !s)}
            className="absolute inset-y-0 end-0 flex w-11 items-center justify-center rounded-e-md text-subtle hover:text-fg"
            aria-label={show ? t("auth.hidePassword") : t("auth.showPassword")}
            aria-pressed={show}
          >
            {show ? <EyeOff className="size-[1.125rem]" aria-hidden="true" /> : <Eye className="size-[1.125rem]" aria-hidden="true" />}
          </button>
        </div>
      </Field>

      <Button type="submit" size="lg" loading={busy} disabled={!email || !password} className="mt-1 w-full">
        {busy ? t("auth.submitting") : t("auth.submit")}
      </Button>
        </>
      )}

      <div className="mt-2 flex flex-col gap-3 border-t border-border pt-5 text-xs text-muted">
        <p>{t("auth.forgotHint")}</p>
        <p className="flex items-start gap-2">
          <LockKeyhole className="mt-px size-3.5 shrink-0 text-subtle" aria-hidden="true" />
          <span>{t("auth.securityNote")}</span>
        </p>
      </div>
    </form>
  );
}
