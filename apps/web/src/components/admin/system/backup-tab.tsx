"use client";

import type { BackupRun, Backups } from "@performetre/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleX, Clock, DatabaseBackup, Download, Trash2 } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { useSessionUser } from "@/components/shell/session-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { saveFile } from "@/lib/save-file";
import { useApiErrorToast } from "@/lib/use-api-error";
import { Loaded, useSystemFormat } from "./shared";

const KEY = ["admin", "system", "backups"];
const active = (r: BackupRun) => r.status === "queued" || r.status === "running";

export function BackupTab() {
  const q = useQuery({
    queryKey: KEY, queryFn: () => api.system.backups(),
    refetchInterval: (query) => (query.state.data?.runs.some(active) ? 3_000 : 60_000),
  });
  return <Loaded query={q}>{(data) => <BackupPanel data={data} />}</Loaded>;
}

function BackupPanel({ data }: { data: Backups }) {
  const t = useTranslations("system.backup");
  const f = useSystemFormat();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [downloading, setDownloading] = useState<BackupRun | null>(null);
  const now = useMutation({
    mutationFn: () => api.system.requestBackup(),
    onSuccess: () => toast.success(t("requested")),
    onError: showError,
    onSettled: () => void qc.invalidateQueries({ queryKey: ["admin", "system"] }),
  });
  const busy = data.runs.some(active);
  return (
    <div className="flex flex-col gap-6">
      {data.worker_alive ? null : (
        <Notice tone="danger">
          {data.worker_seen_at ? t("workerDownSince", { time: f.time(data.worker_seen_at) }) : t("workerNever")}
        </Notice>
      )}
      <Card>
        <CardHeader className="gap-3 pb-5 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex max-w-2xl flex-col gap-1">
            <CardTitle>{t("title")}</CardTitle>
            <CardDescription>{t("about")}</CardDescription>
          </div>
          <Button loading={now.isPending || busy} disabled={!data.worker_alive} onClick={() => now.mutate()}>
            {now.isPending || busy ? null : <DatabaseBackup aria-hidden="true" />}{busy ? t("running") : t("now")}
          </Button>
        </CardHeader>
        {data.runs.length ? (
          <ul className="divide-y divide-border border-t border-border">
            {data.runs.map((r) => (
              <li key={r.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:px-6">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{f.time(r.finished_at ?? r.created_at)}</p>
                  <p className="text-sm text-muted">
                    {t(`kind.${r.kind}`)}
                    {r.size_bytes ? ` · ${f.bytes(r.size_bytes)}` : ""}
                    {r.error ? ` · ${t(`error.${r.error}` as "error.disk")}` : ""}
                  </p>
                  {r.sha256 && r.status === "done" ? <p className="truncate font-mono text-xs text-subtle" dir="ltr" title={r.sha256}>SHA-256 {r.sha256}</p> : null}
                </div>
                <RunBadge run={r} />
                {r.status === "done" && data.can_download ? (
                  <Button variant="secondary" onClick={() => setDownloading(r)}><Download aria-hidden="true" />{t("download")}</Button>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState className="border-t border-border" icon={<DatabaseBackup />} title={t("empty")} />
        )}
      </Card>
      <ScheduleCard config={data.config} />
      <Notice tone="info">{t("restoreNote")}</Notice>
      {downloading ? <DownloadDialog run={downloading} onClose={() => setDownloading(null)} /> : null}
    </div>
  );
}

function RunBadge({ run }: { run: BackupRun }) {
  const t = useTranslations("system.backup.status");
  if (run.status === "done") return <Badge tone="success"><CircleCheck aria-hidden="true" />{t("done")}</Badge>;
  if (run.status === "failed") return <Badge tone="danger"><CircleX aria-hidden="true" />{t("failed")}</Badge>;
  if (run.status === "expired") return <Badge><Trash2 aria-hidden="true" />{t("expired")}</Badge>;
  return <Badge tone="info"><Clock aria-hidden="true" />{t(run.status)}</Badge>;
}

function ScheduleCard({ config }: { config: Backups["config"] }) {
  const t = useTranslations();
  const format = useFormatter();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [enabled, setEnabled] = useState(config.enabled);
  const [hour, setHour] = useState(config.hour);
  const [keep, setKeep] = useState(String(config.keep_days));
  const days = Number(keep);
  const valid = Number.isInteger(days) && days >= 1 && days <= 365;
  const save = useMutation({
    mutationFn: () => api.system.saveBackupConfig({ enabled, hour, keep_days: days }),
    onSuccess: () => { toast.success(t("system.saved")); void qc.invalidateQueries({ queryKey: ["admin", "system"] }); },
    onError: showError,
  });
  const at = (h: number) => {
    const d = new Date();
    d.setUTCHours(h, 0, 0, 0);
    return format.dateTime(d, { hour: "2-digit", minute: "2-digit" });
  };
  return (
    <Card>
      <form onSubmit={(e) => { e.preventDefault(); if (valid) save.mutate(); }} noValidate>
        <CardHeader><CardTitle>{t("system.backup.schedule")}</CardTitle></CardHeader>
        <CardContent className="flex flex-col gap-5">
          <label className="flex min-h-11 cursor-pointer items-center justify-between gap-4 text-sm">
            <span className="font-medium">{t("system.backup.daily")}</span>
            <Switch checked={enabled} onCheckedChange={setEnabled} />
          </label>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label={t("system.backup.hour")} hint={t("system.backup.hourHint")}>
              <Select value={hour} disabled={!enabled} onChange={(e) => setHour(Number(e.target.value))}>
                {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{at(h)}</option>)}
              </Select>
            </Field>
            <Field label={t("system.backup.keep")} hint={t("system.backup.keepHint")} error={valid ? null : t("system.backup.keepRange")}>
              <Input inputMode="numeric" value={keep} onChange={(e) => setKeep(e.target.value)} />
            </Field>
          </div>
        </CardContent>
        <CardFooter><Button type="submit" loading={save.isPending} disabled={!valid}>{t("common.save")}</Button></CardFooter>
      </form>
    </Card>
  );
}

function DownloadDialog({ run, onClose }: { run: BackupRun; onClose: () => void }) {
  const t = useTranslations();
  const me = useSessionUser();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      saveFile(await api.system.downloadBackup(run.id, { password, code: code.trim() || null }));
      onClose();
    } catch (err) {
      setError(t(`errors.${errorKey(err)}`));
      setBusy(false);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent title={t("system.backup.download")} closeLabel={t("common.close")}>
        <form onSubmit={submit} className="flex flex-col gap-5">
          <Notice tone="warning">{t("system.backup.downloadWarning")}</Notice>
          <Field label={t("system.backup.password")} required>
            <Input type="password" autoComplete="current-password" dir="ltr" value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          {me.mfa_enabled ? (
            <Field label={t("system.backup.code")} required>
              <Input inputMode="numeric" autoComplete="one-time-code" dir="ltr" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
          ) : null}
          {error ? <Notice tone="danger">{error}</Notice> : null}
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="secondary" onClick={onClose} disabled={busy}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy} disabled={!password || (me.mfa_enabled && code.trim().length < 6)}>{t("system.backup.download")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
