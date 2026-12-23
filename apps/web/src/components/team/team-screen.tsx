"use client";

import type { Invitation, InvitationCreated, LinkedAthlete, TeamMember } from "@performetre/api-client";
import { localeInfo, locales, type Locale } from "@performetre/i18n";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CircleAlert, Clock, Lock, Pencil, RefreshCw, Trash2, UserMinus, UserPlus, UsersRound } from "lucide-react";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/admin/confirm-dialog";
import type { WorkClub } from "@/components/shell/club-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CopyButton } from "@/components/ui/copy-button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Avatar, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { WithClub } from "@/components/work/common";
import { api } from "@/lib/api-browser";
import { errorKey } from "@/lib/errors";
import { useApiErrorToast } from "@/lib/use-api-error";
import { AthletePicker } from "./athlete-picker";

type Role = TeamMember["role"];
const ROLES: Role[] = ["coach", "parent", "club_admin"];
const names = (list: LinkedAthlete[]) => list.map((a) => [a.first_name, a.last_name].filter(Boolean).join(" ")).join(", ");

export function TeamScreen() {
  const t = useTranslations("team");
  return (
    <WithClub>
      {(club) =>
        club.role === "coach" ? (
          <>
            <PageHeader title={t("pageTitle")} />
            <Card><EmptyState icon={<Lock />} title={t("adminOnlyTitle")} description={t("adminOnlyBody", { club: club.name })} /></Card>
          </>
        ) : (
          <Team key={club.id} club={club} />
        )
      }
    </WithClub>
  );
}

function Team({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const format = useFormatter();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const [inviting, setInviting] = useState(false);
  const [editing, setEditing] = useState<TeamMember | null>(null);
  const [removing, setRemoving] = useState<TeamMember | null>(null);
  const [revoking, setRevoking] = useState<Invitation | null>(null);
  const [link, setLink] = useState<InvitationCreated | null>(null);

  const members = useQuery({ queryKey: ["club", club.id, "members"], queryFn: () => api.team.members(club.id) });
  const invitations = useQuery({ queryKey: ["club", club.id, "invitations"], queryFn: () => api.team.invitations(club.id) });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["club", club.id, "members"] });
    void qc.invalidateQueries({ queryKey: ["club", club.id, "invitations"] });
  };

  const remove = useMutation({
    mutationFn: (m: TeamMember) => api.team.removeMember(club.id, m.user_id),
    onSuccess: () => { toast.success(t("team.removed")); refresh(); },
    onError: showError,
    onSettled: () => setRemoving(null),
  });
  const revoke = useMutation({
    mutationFn: (i: Invitation) => api.team.revokeInvitation(club.id, i.id),
    onSuccess: () => { toast.success(t("team.inviteRevoked")); refresh(); },
    onError: showError,
    onSettled: () => setRevoking(null),
  });
  const renew = useMutation({
    mutationFn: (i: Invitation) => api.team.renewInvitation(club.id, i.id),
    onSuccess: (r) => { setLink(r); refresh(); },
    onError: showError,
  });

  return (
    <>
      <PageHeader
        eyebrow={club.name}
        title={t("team.pageTitle")}
        description={t("team.subtitle")}
        actions={<Button onClick={() => setInviting(true)}><UserPlus aria-hidden="true" />{t("team.invite")}</Button>}
      />
      <div className="flex flex-col gap-6">
        {invitations.data?.length ? (
          <Card>
            <CardHeader className="pb-4">
              <CardTitle>{t("team.pending")}</CardTitle>
              <CardDescription>{t("team.pendingHint")}</CardDescription>
            </CardHeader>
            <ul className="divide-y divide-border border-t border-border">
              {invitations.data.map((i) => (
                <li key={i.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:px-6">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium"><bdi dir="ltr">{i.email}</bdi></p>
                    <p className="flex flex-wrap items-center gap-x-2 text-sm text-muted">
                      <span>{t(`roles.${i.role}`)}</span>
                      {i.athletes.length ? <span>· <bdi>{names(i.athletes)}</bdi></span> : null}
                    </p>
                  </div>
                  {i.expired ? (
                    <Badge tone="warning"><CircleAlert aria-hidden="true" />{t("team.expired")}</Badge>
                  ) : (
                    <span className="flex items-center gap-1.5 text-sm text-muted">
                      <Clock className="size-4 shrink-0" aria-hidden="true" />
                      {t("team.expires", { date: format.dateTime(new Date(i.expires_at), { dateStyle: "medium" }) })}
                    </span>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <Button variant="secondary" loading={renew.isPending && renew.variables?.id === i.id} onClick={() => renew.mutate(i)}>
                      <RefreshCw aria-hidden="true" />{t("team.newLink")}
                    </Button>
                    <Button variant="ghost" onClick={() => setRevoking(i)}><Trash2 aria-hidden="true" />{t("team.revoke")}</Button>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        ) : null}

        <Card>
          <CardHeader className="pb-4">
            <CardTitle>{t("team.members")}</CardTitle>
          </CardHeader>
          {members.isLoading ? (
            <div className="flex flex-col gap-3 p-6">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>
          ) : members.isError ? (
            <div className="p-6"><Notice tone="danger">{t(`errors.${errorKey(members.error)}`)}</Notice></div>
          ) : !members.data?.length ? (
            <EmptyState icon={<UsersRound />} title={t("team.empty")} description={t("team.emptyHint")} />
          ) : (
            <ul className="divide-y divide-border border-t border-border">
              {members.data.map((m) => (
                <li key={m.user_id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:px-6">
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <Avatar name={m.full_name} />
                    <div className="min-w-0">
                      <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
                        <bdi>{m.full_name}</bdi>
                        {m.is_self ? <Badge>{t("common.you")}</Badge> : null}
                        {!m.is_active ? <Badge><Ban aria-hidden="true" />{t("common.inactive")}</Badge> : null}
                      </p>
                      <p className="truncate text-xs text-muted"><bdi dir="ltr">{m.email}</bdi></p>
                    </div>
                  </div>
                  <div className="min-w-0 text-sm sm:w-64">
                    <p className="font-medium">{t(`roles.${m.role}`)}</p>
                    {m.role === "parent" ? (
                      m.athletes.length ? (
                        <p className="text-muted"><bdi>{names(m.athletes)}</bdi></p>
                      ) : (
                        <p className="flex items-start gap-1.5 text-warning">
                          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />{t("team.noAthleteLinked")}
                        </p>
                      )
                    ) : null}
                  </div>
                  <div className="flex flex-wrap gap-2 sm:w-52 sm:justify-end">
                    {!m.is_self ? (
                      <>
                        <Button variant="secondary" onClick={() => setEditing(m)} aria-label={`${t("common.edit")}: ${m.full_name}`}>
                          <Pencil aria-hidden="true" />{t("common.edit")}
                        </Button>
                        <Button variant="ghost" size="icon" onClick={() => setRemoving(m)} aria-label={`${t("team.remove")}: ${m.full_name}`}>
                          <UserMinus aria-hidden="true" />
                        </Button>
                      </>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {inviting ? <InviteDialog club={club} onClose={() => setInviting(false)} onCreated={(r) => { setInviting(false); setLink(r); refresh(); }} /> : null}
      {editing ? <EditDialog club={club} member={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); toast.success(t("team.updated")); refresh(); }} /> : null}
      {link ? <LinkDialog result={link} onClose={() => setLink(null)} /> : null}
      <ConfirmDialog
        open={!!removing}
        title={t("team.remove")}
        body={removing ? t("team.removeConfirm", { name: removing.full_name, club: club.name }) : ""}
        confirmLabel={t("team.remove")}
        danger
        busy={remove.isPending}
        onCancel={() => setRemoving(null)}
        onConfirm={() => removing && remove.mutate(removing)}
      />
      <ConfirmDialog
        open={!!revoking}
        title={t("team.revoke")}
        body={revoking ? t("team.revokeConfirm", { email: revoking.email }) : ""}
        confirmLabel={t("team.revoke")}
        danger
        busy={revoke.isPending}
        onCancel={() => setRevoking(null)}
        onConfirm={() => revoking && revoke.mutate(revoking)}
      />
    </>
  );
}

function RoleField({ value, onChange }: { value: Role; onChange: (r: Role) => void }) {
  const t = useTranslations();
  return (
    <Field label={t("users.role")} hint={t(`team.roleHint_${value}`)} required>
      <Select value={value} onChange={(e) => onChange(e.target.value as Role)}>
        {ROLES.map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}
      </Select>
    </Field>
  );
}

function InviteDialog({ club, onClose, onCreated }: { club: WorkClub; onClose: () => void; onCreated: (r: InvitationCreated) => void }) {
  const t = useTranslations();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("coach");
  const [lang, setLang] = useState<Locale>(useLocale() as Locale);
  const [athletes, setAthletes] = useState<LinkedAthlete[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
      setError(t("errors.invalidEmail"));
      return;
    }
    setBusy(true);
    try {
      onCreated(await api.team.invite(club.id, {
        email: email.trim(), role, locale: lang, athlete_ids: role === "parent" ? athletes.map((a) => a.id) : [],
      }));
    } catch (err) {
      const key = errorKey(err);
      setError(t(`errors.${key === "common_validation" ? "invalidEmail" : key}`));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("team.invite")} description={t("team.inviteBody", { club: club.name })} closeLabel={t("common.close")}>
        <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
          <Field label={t("users.email")} error={error} required>
            <Input type="email" inputMode="email" autoComplete="off" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <RoleField value={role} onChange={setRole} />
          {role === "parent" ? <AthletePicker clubId={club.id} value={athletes} onChange={setAthletes} /> : null}
          <Field label={t("team.inviteLanguage")}>
            <Select value={lang} onChange={(e) => setLang(e.target.value as Locale)}>
              {locales.map((l) => <option key={l} value={l}>{localeInfo[l].nativeName}</option>)}
            </Select>
          </Field>
          <div className="flex justify-end gap-2 border-t border-border pt-5">
            <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy} disabled={!email.trim()}>{t("team.createLink")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function EditDialog({ club, member, onClose, onSaved }: { club: WorkClub; member: TeamMember; onClose: () => void; onSaved: () => void }) {
  const t = useTranslations();
  const [role, setRole] = useState<Role>(member.role);
  const [athletes, setAthletes] = useState<LinkedAthlete[]>(member.athletes);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.team.updateMember(club.id, member.user_id, role === "parent" ? { role, athlete_ids: athletes.map((a) => a.id) } : { role });
      onSaved();
    } catch (err) {
      setError(t(`errors.${errorKey(err)}`));
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={member.full_name} description={<bdi dir="ltr">{member.email}</bdi>} closeLabel={t("common.close")}>
        <form onSubmit={submit} className="flex flex-col gap-5">
          {error ? <Notice tone="danger">{error}</Notice> : null}
          <RoleField value={role} onChange={setRole} />
          {role === "parent" ? <AthletePicker clubId={club.id} value={athletes} onChange={setAthletes} /> : null}
          {role !== "parent" && member.athletes.length ? <Notice tone="warning">{t("team.linksWillDrop")}</Notice> : null}
          <div className="flex justify-end gap-2 border-t border-border pt-5">
            <Button variant="secondary" onClick={onClose}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy}>{t("common.save")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function LinkDialog({ result, onClose }: { result: InvitationCreated; onClose: () => void }) {
  const t = useTranslations();
  const format = useFormatter();
  const { invitation, token } = result;
  const url = `${window.location.origin}/${invitation.locale}/invite#${token}`;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t("team.linkTitle")} description={<bdi dir="ltr">{invitation.email}</bdi>} closeLabel={t("common.close")}>
        <div className="flex flex-col gap-5">
          {result.email === "sent" ? <Notice tone="success">{t("team.emailSent", { email: invitation.email })}</Notice> : null}
          {result.email === "failed" || result.email === "limited" ? <Notice tone="danger">{t(`team.email_${result.email}`)}</Notice> : null}
          <Notice tone="warning">
            {t("team.linkBody", { date: format.dateTime(new Date(invitation.expires_at), { dateStyle: "medium", timeStyle: "short" }) })}
          </Notice>
          <code dir="ltr" className="select-all break-all rounded-lg border border-border bg-sunken p-4 font-mono text-sm text-fg">{url}</code>
          <div className="flex flex-wrap justify-end gap-2">
            <CopyButton text={url} label={t("team.copyLink")} />
            <Button onClick={onClose}>{t("team.linkDone")}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
