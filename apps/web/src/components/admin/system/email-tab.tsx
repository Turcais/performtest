"use client";

import type { Smtp, SmtpInput } from "@performetre/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";
import { useSessionUser } from "@/components/shell/session-context";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Notice } from "@/components/ui/notice";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { useApiErrorToast } from "@/lib/use-api-error";
import { Loaded, useSystemFormat } from "./shared";

const KEY = ["admin", "system", "smtp"];
const PORTS = { starttls: [587, 25, 2525], tls: [465] } as const;

export function EmailTab() {
  const q = useQuery({ queryKey: KEY, queryFn: () => api.system.smtp() });
  return <Loaded query={q}>{(data) => <EmailForm data={data} />}</Loaded>;
}

function EmailForm({ data }: { data: Smtp }) {
  const t = useTranslations();
  const f = useSystemFormat();
  const me = useSessionUser();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [v, setV] = useState({ enabled: data.enabled, host: data.host, port: data.port, security: data.security,
    username: data.username, from_email: data.from_email, from_name: data.from_name });
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const set = (patch: Partial<typeof v>) => { setV({ ...v, ...patch }); setDirty(true); setError(null); };
  const moved = data.has_password && (v.host !== data.host || v.port !== data.port || v.username !== data.username);

  const save = useMutation({
    mutationFn: () => api.system.saveSmtp({
      ...v, host: v.host.trim(), port: v.port as SmtpInput["port"],
      // Kullanıcı adı yoksa parola da yoktur; boş bırakılan parola kayıtlı olanı korur.
      ...(password || !v.username ? { password } : {}),
    }),
    onSuccess: (r) => {
      qc.setQueryData(KEY, r);
      setPassword("");
      setDirty(false);
      toast.success(t("system.saved"));
      void qc.invalidateQueries({ queryKey: ["admin", "system", "health"] });
    },
    onError: (e) => setError(errorKey(e) === "common_validation" ? t("system.email.invalid") : t(`errors.${errorKey(e)}`)),
  });
  const test = useMutation({
    mutationFn: () => api.system.testSmtp(),
    onSuccess: () => toast.success(t("system.email.testSent", { email: me.email })),
    onError: showError,
    onSettled: () => void qc.invalidateQueries({ queryKey: ["admin", "system"] }),
  });

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} noValidate>
          <CardHeader>
            <CardTitle>{t("system.email.title")}</CardTitle>
            <CardDescription>{t("system.email.about")}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <label className="flex min-h-11 cursor-pointer items-center justify-between gap-4 text-sm">
              <span><span className="font-medium">{t("system.email.enabled")}</span><span className="block text-muted">{t("system.email.enabledHint")}</span></span>
              <Switch checked={v.enabled} onCheckedChange={(enabled) => set({ enabled })} />
            </label>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label={t("system.email.host")} required>
                <Input dir="ltr" autoComplete="off" spellCheck={false} placeholder="smtp.example.org" value={v.host} onChange={(e) => set({ host: e.target.value })} />
              </Field>
              <div className="grid grid-cols-2 items-end gap-5">
                <Field label={t("system.email.security")}>
                  <Select value={v.security} onChange={(e) => {
                    const security = e.target.value as typeof v.security;
                    set({ security, port: PORTS[security][0] });
                  }}>
                    <option value="starttls">STARTTLS</option>
                    <option value="tls">TLS</option>
                  </Select>
                </Field>
                <Field label={t("system.email.port")}>
                  <Select value={v.port} onChange={(e) => set({ port: Number(e.target.value) })}>
                    {PORTS[v.security].map((p) => <option key={p} value={p}>{p}</option>)}
                  </Select>
                </Field>
              </div>
              <Field label={t("system.email.username")}>
                <Input dir="ltr" autoComplete="off" spellCheck={false} value={v.username} onChange={(e) => set({ username: e.target.value })} />
              </Field>
              <Field label={t("system.email.password")} hint={data.has_password ? (moved ? t("system.email.passwordAgain") : t("system.email.passwordKept")) : t("system.email.passwordHint")}>
                <Input type="password" dir="ltr" autoComplete="new-password" value={password} onChange={(e) => { setPassword(e.target.value); setDirty(true); setError(null); }} />
              </Field>
              <Field label={t("system.email.from")} hint={t("system.email.fromHint")} required>
                <Input type="email" dir="ltr" autoComplete="off" value={v.from_email} onChange={(e) => set({ from_email: e.target.value })} />
              </Field>
              <Field label={t("system.email.fromName")} hint={t("system.email.fromNameHint")}>
                <Input maxLength={60} autoComplete="off" value={v.from_name} onChange={(e) => set({ from_name: e.target.value })} />
              </Field>
            </div>
            <p className="text-sm text-muted">{t("system.email.linkBase")} <bdi dir="ltr" className="font-mono text-fg">{data.public_url}</bdi></p>
            {error ? <Notice tone="danger">{error}</Notice> : null}
          </CardContent>
          <CardFooter><Button type="submit" loading={save.isPending} disabled={!dirty}>{t("common.save")}</Button></CardFooter>
        </form>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("system.email.testTitle")}</CardTitle>
          <CardDescription>{t("system.email.testAbout", { email: me.email })}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col items-start gap-4">
          {data.last_at ? (
            <Notice tone={data.last_ok ? "success" : "danger"}>
              {data.last_ok ? t("system.email.lastOk", { time: f.time(data.last_at) })
                : `${t("system.email.lastFailed", { time: f.time(data.last_at) })} ${t(`errors.system_email_${data.last_code}` as "errors.system_email_auth")}`}
            </Notice>
          ) : null}
          <Button variant="secondary" loading={test.isPending} disabled={!data.host || dirty} onClick={() => test.mutate()}>
            {test.isPending ? null : <Send aria-hidden="true" />}{t("system.email.test")}
          </Button>
          {dirty ? <p className="text-sm text-muted">{t("system.email.saveFirst")}</p> : null}
        </CardContent>
      </Card>
    </div>
  );
}
