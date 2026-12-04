"use client";

import { ApiError } from "@performetre/api-client";
import { CircleAlert } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";

export function PasswordForm({ onDone, submitLabel }: { onDone: () => void; submitLabel?: string }) {
  const t = useTranslations();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setFieldErrors({});
    if (next !== confirm) {
      setFieldErrors({ confirm: t("auth.passwordMismatch") });
      return;
    }
    setBusy(true);
    try {
      await api.auth.changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      onDone();
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors.length) {
        const fe: Record<string, string> = {};
        for (const f of err.fieldErrors) {
          const key = f.type.startsWith("password.") ? `password.${f.type.slice(9)}` : "errors.common_validation";
          fe[f.field] = fe[f.field] ? `${fe[f.field]} ${t(key)}` : t(key);
        }
        setFieldErrors(fe);
      } else if (err instanceof ApiError && err.code === "auth.current_password_wrong") {
        setFieldErrors({ current_password: t("errors.auth_current_password_wrong") });
      } else {
        setError(t(`errors.${errorKey(err)}`));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
      {error ? (
        <div className="flex items-start gap-2.5 rounded-lg bg-danger-soft px-3.5 py-3 text-sm text-danger" role="alert">
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {error}
        </div>
      ) : null}
      {/* Parola yöneticileri için kullanıcı adı ipucu */}
      <input type="text" name="username" autoComplete="username" className="hidden" readOnly value="" tabIndex={-1} aria-hidden="true" />
      <Field label={t("auth.currentPassword")} error={fieldErrors.current_password} required>
        <Input type="password" autoComplete="current-password" dir="ltr" value={current} onChange={(e) => setCurrent(e.target.value)} />
      </Field>
      <Field label={t("auth.newPassword")} hint={t("auth.passwordRules")} error={fieldErrors.new_password} required>
        <Input type="password" autoComplete="new-password" dir="ltr" value={next} onChange={(e) => setNext(e.target.value)} minLength={10} />
      </Field>
      <Field label={t("auth.confirmPassword")} error={fieldErrors.confirm} required>
        <Input type="password" autoComplete="new-password" dir="ltr" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </Field>
      <Button type="submit" loading={busy} disabled={!current || !next || !confirm} className="self-start">
        {submitLabel ?? t("auth.changeSubmit")}
      </Button>
    </form>
  );
}
