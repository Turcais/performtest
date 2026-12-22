"use client";

import { ApiError, type InvitationPreview } from "@performetre/api-client";
import { LinkIcon, MailOpen } from "lucide-react";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useEffect, useState, type FormEvent } from "react";
import type { Locale } from "@performetre/i18n";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { EmptyState, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";

const KEY = "pf.invite";

/**
 * Davet bağlantısı: /<dil>/invite#<token>. Token adresin # bölümündedir (sunucu ve vekil günlüklerine düşmez);
 * okununca adresten silinir ve giriş / dil değişimi boyunca yalnız bu sekmenin oturum deposunda durur.
 */
export function InviteScreen({ signedInEmail }: { signedInEmail: string | null }) {
  const t = useTranslations();
  const locale = useLocale() as Locale;
  const format = useFormatter();
  const [token, setToken] = useState<string | null>(null);
  const [info, setInfo] = useState<InvitationPreview | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    const read = () => {
      const hash = window.location.hash.slice(1);
      if (hash) {
        window.sessionStorage.setItem(KEY, hash);
        window.history.replaceState(null, "", window.location.pathname);
      }
      const value = hash || window.sessionStorage.getItem(KEY);
      if (!value) {
        setFailed("invitations_invalid");
        return;
      }
      setFailed(null);
      setToken(value);
      api.invitations.preview(value).then(setInfo, (e) => setFailed(errorKey(e)));
    };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);

  function done() {
    window.sessionStorage.removeItem(KEY);
    window.location.assign(`/${locale}`);
  }

  async function register(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setError(null);
    setFieldErrors({});
    if (password !== confirm) {
      setFieldErrors({ confirm: t("auth.passwordMismatch") });
      return;
    }
    setBusy(true);
    try {
      await api.invitations.register({ token, full_name: name.trim(), password, preferred_locale: locale });
      done();
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && err.fieldErrors.length) {
        const fe: Record<string, string> = {};
        for (const f of err.fieldErrors) {
          const msg = t(f.type.startsWith("password.") ? `password.${f.type.slice(9)}` : "errors.common_validation");
          fe[f.field] = fe[f.field] ? `${fe[f.field]} ${msg}` : msg;
        }
        setFieldErrors(fe);
      } else setError(t(`errors.${errorKey(err)}`));
    }
  }

  async function accept() {
    if (!token) return;
    setError(null);
    setBusy(true);
    try {
      await api.invitations.accept(token);
      done();
    } catch (err) {
      setBusy(false);
      setError(t(`errors.${errorKey(err)}`));
    }
  }

  async function switchAccount() {
    setBusy(true);
    await api.auth.logout().catch(() => undefined);
    window.location.assign(`/${locale}/login?next=/invite`);
  }

  if (failed)
    return (
      <EmptyState
        className="px-0 py-4"
        icon={<LinkIcon />}
        title={t(failed === "invitations_invalid" ? "invite.invalidTitle" : `errors.${failed}`)}
        description={failed === "invitations_invalid" ? t("invite.invalidBody") : undefined}
        action={<Button variant="secondary" onClick={() => window.location.assign(`/${locale}/login`)}>{t("invite.toLogin")}</Button>}
      />
    );
  if (!info) return <div className="flex flex-col gap-3" aria-busy="true"><Skeleton className="h-8" /><Skeleton className="h-24" /></div>;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <span className="flex size-11 items-center justify-center rounded-xl bg-primary-soft text-on-primary-soft">
          <MailOpen className="size-5" aria-hidden="true" />
        </span>
        <h1 className="text-2xl font-semibold tracking-[-0.02em]">{t("invite.title", { club: info.club_name })}</h1>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted">{t("users.role")}</dt><dd className="font-medium">{t(`roles.${info.role}`)}</dd>
          <dt className="text-muted">{t("users.email")}</dt><dd className="break-all font-medium"><bdi dir="ltr">{info.email}</bdi></dd>
          <dt className="text-muted">{t("invite.validUntil")}</dt>
          <dd className="font-medium">{format.dateTime(new Date(info.expires_at), { dateStyle: "medium", timeStyle: "short" })}</dd>
        </dl>
      </div>
      {error ? <Notice tone="danger">{error}</Notice> : null}

      {signedInEmail === info.email ? (
        <Button size="lg" loading={busy} onClick={accept}>{t("invite.accept")}</Button>
      ) : signedInEmail ? (
        <>
          <Notice tone="warning">{t("invite.otherAccount", { email: signedInEmail })}</Notice>
          <Button variant="secondary" loading={busy} onClick={switchAccount}>{t("invite.switchAccount")}</Button>
        </>
      ) : info.account_exists ? (
        <>
          <p className="text-sm text-muted">{t("invite.haveAccount")}</p>
          <Button size="lg" onClick={() => window.location.assign(`/${locale}/login?next=/invite`)}>{t("auth.submit")}</Button>
        </>
      ) : (
        <form onSubmit={register} className="flex flex-col gap-5" noValidate>
          <p className="text-sm text-muted">{t("invite.createBody")}</p>
          <input type="text" name="username" autoComplete="username" className="hidden" readOnly value={info.email} tabIndex={-1} aria-hidden="true" />
          <Field label={t("users.fullName")} error={fieldErrors.full_name} required>
            <Input autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
          </Field>
          <Field label={t("auth.password")} hint={t("auth.passwordRules")} error={fieldErrors.password} required>
            <Input type="password" autoComplete="new-password" dir="ltr" value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field label={t("invite.confirmPassword")} error={fieldErrors.confirm} required>
            <Input type="password" autoComplete="new-password" dir="ltr" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </Field>
          <Button type="submit" size="lg" loading={busy} disabled={!name.trim() || !password || !confirm}>{t("invite.create")}</Button>
        </form>
      )}
    </div>
  );
}
