"use client";

import { ApiError, type Club } from "@performetre/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, Building2, CircleCheck, CircleMinus, MapPin, Pencil, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Switch } from "@/components/ui/switch";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";

export function ClubsScreen() {
  const t = useTranslations();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [showArchived, setShowArchived] = useState(false);
  const [editing, setEditing] = useState<Club | "new" | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const clubs = useQuery({ queryKey: ["admin", "clubs", showArchived], queryFn: () => api.admin.clubs(showArchived) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin", "clubs"] });

  async function toggleArchive(c: Club) {
    setBusyId(c.id);
    try {
      await api.admin.updateClub(c.id, { archived: !c.archived_at });
      toast.success(t("clubs.updated"));
      await refresh();
    } catch (e) {
      showError(e);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <PageHeader
        title={t("clubs.pageTitle")}
        description={t("clubs.subtitle")}
        actions={
          <Button onClick={() => setEditing("new")}>
            <Plus aria-hidden="true" />
            {t("clubs.new")}
          </Button>
        }
      />
      <Card>
        <div className="flex items-center justify-end border-b border-border px-4 py-3 sm:px-6">
          <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-muted">
            {t("clubs.showArchived")}
            <Switch checked={showArchived} onCheckedChange={setShowArchived} aria-label={t("clubs.showArchived")} />
          </label>
        </div>
        {clubs.isLoading ? (
          <div className="flex flex-col gap-3 p-6">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : !clubs.data?.length ? (
          <EmptyState
            icon={<Building2 />}
            title={t("clubs.empty")}
            description={t("clubs.emptyHint")}
            action={<Button onClick={() => setEditing("new")}><Plus aria-hidden="true" />{t("clubs.new")}</Button>}
          />
        ) : (
          <Table>
            <THead>
              <tr>
                <TH>{t("clubs.colClub")}</TH>
                <TH className="hidden sm:table-cell">{t("clubs.colCity")}</TH>
                <TH className="text-end">{t("clubs.colMembers")}</TH>
                <TH className="hidden md:table-cell">{t("clubs.colConsent")}</TH>
                <TH className="w-32"><span className="sr-only">{t("common.actions")}</span></TH>
              </tr>
            </THead>
            <TBody>
              {clubs.data.map((c) => (
                <TR key={c.id} className={c.archived_at ? "opacity-70" : undefined}>
                  <TD>
                    <div className="flex items-center gap-3">
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-sunken text-muted ring-1 ring-inset ring-border">
                        <Building2 className="size-4" aria-hidden="true" />
                      </span>
                      <div className="min-w-0">
                        <p className="flex items-center gap-2 truncate font-medium">
                          {c.name}
                          {c.archived_at ? <Badge><Archive aria-hidden="true" />{t("common.archived")}</Badge> : null}
                        </p>
                        <p className="truncate font-mono text-xs text-muted" dir="ltr">{c.code}</p>
                      </div>
                    </div>
                  </TD>
                  <TD className="hidden text-muted sm:table-cell">
                    {c.city ? <span className="inline-flex items-center gap-1.5"><MapPin className="size-3.5" aria-hidden="true" />{c.city}</span> : "—"}
                  </TD>
                  <TD className="text-end tabular">{c.member_count}</TD>
                  <TD className="hidden md:table-cell">
                    {c.comparison_consent ? (
                      <Badge tone="success"><CircleCheck aria-hidden="true" />{t("clubs.consentOn")}</Badge>
                    ) : (
                      <Badge><CircleMinus aria-hidden="true" />{t("clubs.consentOff")}</Badge>
                    )}
                  </TD>
                  <TD>
                    <div className="flex justify-end gap-1">
                      <Button variant="ghost" size="icon" aria-label={`${t("common.edit")}: ${c.name}`} onClick={() => setEditing(c)}>
                        <Pencil aria-hidden="true" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        loading={busyId === c.id}
                        aria-label={`${c.archived_at ? t("clubs.unarchive") : t("clubs.archive")}: ${c.name}`}
                        title={c.archived_at ? t("clubs.unarchive") : t("clubs.archive")}
                        onClick={() => toggleArchive(c)}
                      >
                        {busyId === c.id ? null : c.archived_at ? <ArchiveRestore aria-hidden="true" /> : <Archive aria-hidden="true" />}
                      </Button>
                    </div>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>
      <ClubDialog
        club={editing}
        onClose={() => setEditing(null)}
        onSaved={(created) => {
          setEditing(null);
          toast.success(created ? t("clubs.created") : t("clubs.updated"));
          void refresh();
        }}
      />
    </>
  );
}

function ClubDialog({ club, onClose, onSaved }: { club: Club | "new" | null; onClose: () => void; onSaved: (created: boolean) => void }) {
  const t = useTranslations();
  const showError = useApiErrorToast();
  const isNew = club === "new";
  const [form, setForm] = useState({ name: "", code: "", city: "", country: "TR", consent: false });
  const [loadedFor, setLoadedFor] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const key = club === "new" ? "new" : (club?.id ?? null);
  if (key !== loadedFor) {
    setLoadedFor(key);
    setErrors({});
    setForm(
      club && club !== "new"
        ? { name: club.name, code: club.code, city: club.city, country: club.country, consent: club.comparison_consent }
        : { name: "", code: "", city: "", country: "TR", consent: false },
    );
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const fe: Record<string, string> = {};
    if (!form.name.trim()) fe.name = t("errors.required");
    if (isNew && form.code && !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(form.code)) fe.code = t("clubs.codeHint");
    if (!/^[A-Z]{2}$/.test(form.country)) fe.country = t("errors.common_validation");
    setErrors(fe);
    if (Object.keys(fe).length) return;
    setBusy(true);
    try {
      if (isNew) {
        await api.admin.createClub({
          name: form.name.trim(), code: form.code || null, city: form.city.trim(), country: form.country, comparison_consent: form.consent,
        });
      } else if (club) {
        await api.admin.updateClub(club.id, { name: form.name.trim(), city: form.city.trim(), country: form.country, comparison_consent: form.consent });
      }
      onSaved(isNew);
    } catch (err) {
      if (err instanceof ApiError && err.code === "admin.club_code_taken") setErrors({ code: t("errors.admin_club_code_taken") });
      else showError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!club} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={isNew ? t("clubs.createTitle") : t("clubs.editTitle")} closeLabel={t("common.close")}>
        <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
          <Field label={t("clubs.name")} error={errors.name} required>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={200} autoFocus />
          </Field>
          <Field label={t("clubs.code")} hint={t("clubs.codeHint")} error={errors.code}>
            <Input
              value={form.code}
              dir="ltr"
              className="font-mono"
              disabled={!isNew}
              onChange={(e) => setForm({ ...form, code: e.target.value.toLowerCase() })}
              maxLength={64}
            />
          </Field>
          <div className="grid gap-5 sm:grid-cols-[1fr_8rem]">
            <Field label={t("clubs.city")}>
              <Input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} maxLength={120} />
            </Field>
            <Field label={t("clubs.country")} error={errors.country}>
              <Input value={form.country} dir="ltr" maxLength={2} className="uppercase"
                onChange={(e) => setForm({ ...form, country: e.target.value.toUpperCase() })} />
            </Field>
          </div>
          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-lg border border-border p-4">
            <span className="flex flex-col gap-0.5">
              <span className="text-sm font-medium">{t("clubs.consent")}</span>
              <span className="text-xs text-muted">{t("clubs.consentHint")}</span>
            </span>
            <Switch checked={form.consent} onCheckedChange={(v) => setForm({ ...form, consent: v })} aria-label={t("clubs.consent")} />
          </label>
          <div className="flex justify-end gap-2 border-t border-border pt-5">
            <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy}>{isNew ? t("common.create") : t("common.save")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
