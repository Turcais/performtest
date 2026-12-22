"use client";

import { localeInfo, locales, type Locale } from "@performetre/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe, Monitor, Smartphone } from "lucide-react";
import { useFormatter, useLocale, useNow, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { MfaSettings } from "@/components/auth/mfa-settings";
import { PasswordForm } from "@/components/auth/password-form";
import { useSessionUser } from "@/components/shell/session-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { PageHeader, Skeleton } from "@/components/ui/misc";
import { usePathname, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";

/** Kaba tarayıcı/işletim sistemi adı — yalnız kullanıcının oturumlarını ayırt etmesi için. */
function describeAgent(ua: string): string {
  const browser = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "";
  const os = /Windows/.test(ua) ? "Windows" : /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iOS" : /Mac OS X/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : "";
  return [browser, os].filter(Boolean).join(" · ");
}

export function SettingsScreen() {
  const t = useTranslations();
  const user = useSessionUser();
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const format = useFormatter();
  const now = useNow({ updateInterval: 60_000 });
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [name, setName] = useState(user.full_name);
  const [lang, setLang] = useState<Locale>(user.preferred_locale);
  const [saving, setSaving] = useState(false);
  const [revoking, setRevoking] = useState<string | null>(null);

  const sessions = useQuery({ queryKey: ["me", "sessions"], queryFn: () => api.auth.sessions() });

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api.auth.updateMe({ full_name: name.trim(), preferred_locale: lang });
      toast.success(t("settings.saved"));
      if (lang !== locale) router.replace(pathname, { locale: lang });
      else router.refresh();
    } catch (err) {
      showError(err);
    } finally {
      setSaving(false);
    }
  }

  async function revoke(id: string) {
    setRevoking(id);
    try {
      await api.auth.revokeSession(id);
      toast.success(t("settings.revoked"));
      await qc.invalidateQueries({ queryKey: ["me", "sessions"] });
    } catch (err) {
      showError(err);
    } finally {
      setRevoking(null);
    }
  }

  return (
    <>
      <PageHeader title={t("settings.pageTitle")} description={t("settings.subtitle")} />
      <div className="flex flex-col gap-6">
        <Card>
          <div className="grid gap-6 p-5 sm:p-6 lg:grid-cols-[18rem_1fr]">
            <div>
              <CardTitle>{t("settings.profile")}</CardTitle>
              <CardDescription className="mt-1">{t("settings.profileHint")}</CardDescription>
            </div>
            <form onSubmit={saveProfile} className="flex max-w-lg flex-col gap-5">
              <Field label={t("users.fullName")} required>
                <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
              </Field>
              <Field label={t("users.email")}>
                <Input value={user.email} dir="ltr" disabled />
              </Field>
              <Field label={t("users.language")}>
                <Select value={lang} onChange={(e) => setLang(e.target.value as Locale)}>
                  {locales.map((l) => <option key={l} value={l}>{localeInfo[l].nativeName}</option>)}
                </Select>
              </Field>
              <Button type="submit" loading={saving} disabled={!name.trim()} className="self-start">{t("common.save")}</Button>
            </form>
          </div>
        </Card>

        <Card>
          <div className="grid gap-6 p-5 sm:p-6 lg:grid-cols-[18rem_1fr]">
            <div>
              <CardTitle>{t("settings.security")}</CardTitle>
              <CardDescription className="mt-1">{t("settings.securityHint")}</CardDescription>
            </div>
            <div className="max-w-lg">
              <PasswordForm
                onDone={() => {
                  toast.success(t("auth.passwordChanged"));
                  void qc.invalidateQueries({ queryKey: ["me", "sessions"] });
                }}
              />
            </div>
          </div>
        </Card>

        <Card>
          <div className="grid gap-6 p-5 sm:p-6 lg:grid-cols-[18rem_1fr]">
            <div>
              <CardTitle>{t("mfa.title")}</CardTitle>
              <CardDescription className="mt-1">{t("mfa.description")}</CardDescription>
            </div>
            <div className="max-w-lg"><MfaSettings /></div>
          </div>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("settings.sessions")}</CardTitle>
            <CardDescription>{t("settings.sessionsHint")}</CardDescription>
          </CardHeader>
          <CardContent>
            {sessions.isLoading ? (
              <div className="flex flex-col gap-2">{Array.from({ length: 2 }, (_, i) => <Skeleton key={i} className="h-16" />)}</div>
            ) : (
              <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
                {sessions.data?.map((s) => {
                  const Icon = s.client === "mobile" ? Smartphone : Monitor;
                  return (
                    <li key={s.id} className="flex items-center gap-4 px-4 py-3">
                      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-sunken text-muted">
                        <Icon className="size-5" aria-hidden="true" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
                          {describeAgent(s.user_agent) || (s.client === "mobile" ? t("settings.mobile") : t("settings.web"))}
                          {s.current ? <Badge tone="primary">{t("settings.thisDevice")}</Badge> : null}
                        </p>
                        <p className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
                          <span>{t("settings.lastActive", { time: format.relativeTime(new Date(s.last_seen_at), now) })}</span>
                          {s.ip ? <span className="inline-flex items-center gap-1" dir="ltr"><Globe className="size-3" aria-hidden="true" />{s.ip}</span> : null}
                        </p>
                      </div>
                      {!s.current ? (
                        <Button variant="secondary" size="sm" loading={revoking === s.id} onClick={() => revoke(s.id)}>
                          {t("settings.revoke")}
                        </Button>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
