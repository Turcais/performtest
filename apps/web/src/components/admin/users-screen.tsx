"use client";

import { ApiError, type AdminUser, type Club, type MembershipInput } from "@performetre/api-client";
import { localeInfo, locales } from "@performetre/i18n";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  Building2,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  CircleDashed,
  Eye,
  KeyRound,
  LogOut,
  MoreHorizontal,
  Search,
  ShieldCheck,
  ShieldOff,
  Smartphone,
  UserPlus,
  UserX,
  Users,
} from "lucide-react";
import { useFormatter, useLocale, useNow, useTranslations } from "next-intl";
import { useDeferredValue, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Dropdown, DropdownContent, DropdownItem, DropdownSeparator, DropdownTrigger } from "@/components/ui/dropdown";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Avatar, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Switch } from "@/components/ui/switch";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { useSessionUser } from "@/components/shell/session-context";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";
import { EraseDialog } from "@/components/privacy/erase-dialog";
import { ConfirmDialog } from "./confirm-dialog";
import { MembershipsEditor } from "./memberships-editor";
import { ImpersonateDialog } from "./impersonate-dialog";
import { TempPasswordDialog } from "./temp-password-dialog";

const PAGE = 25;

type Pending =
  | { kind: "reset"; user: AdminUser }
  | { kind: "revoke"; user: AdminUser }
  | { kind: "resetMfa"; user: AdminUser }
  | { kind: "toggleActive"; user: AdminUser }
  | { kind: "toggleAdmin"; user: AdminUser }
  | null;

export function UsersScreen() {
  const t = useTranslations();
  const me = useSessionUser();
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const format = useFormatter();
  const now = useNow({ updateInterval: 60_000 });

  const [q, setQ] = useState("");
  const query = useDeferredValue(q.trim());
  const [status, setStatus] = useState<"all" | "active" | "inactive">("all");
  const [page, setPage] = useState(0);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [pending, setPending] = useState<Pending>(null);
  const [tempPassword, setTempPassword] = useState<string | null>(null);

  const users = useQuery({
    queryKey: ["admin", "users", query, status, page],
    queryFn: () => api.admin.users({ q: query, status, limit: PAGE, offset: page * PAGE }),
    placeholderData: keepPreviousData,
  });
  const clubs = useQuery({ queryKey: ["admin", "clubs", false], queryFn: () => api.admin.clubs(false) });
  const invalidate = () => qc.invalidateQueries({ queryKey: ["admin", "users"] });

  const action = useMutation({
    mutationFn: async (p: NonNullable<Pending>) => {
      switch (p.kind) {
        case "reset":
          return { password: (await api.admin.resetPassword(p.user.id)).temporary_password };
        case "revoke":
          await api.admin.revokeSessions(p.user.id);
          return { message: t("users.sessionsRevoked") };
        case "resetMfa":
          await api.admin.resetMfa(p.user.id);
          return { message: t("users.mfaReset") };
        case "toggleActive":
          await api.admin.updateUser(p.user.id, { is_active: !p.user.is_active });
          return { message: t("users.updated") };
        case "toggleAdmin":
          await api.admin.updateUser(p.user.id, { is_superadmin: !p.user.is_superadmin });
          return { message: t("users.updated") };
      }
    },
    onSuccess: (r) => {
      setPending(null);
      if (r && "password" in r) setTempPassword(r.password ?? null);
      else if (r?.message) toast.success(r.message);
      void invalidate();
    },
    onError: (e) => {
      setPending(null);
      showError(e);
    },
  });

  const [viewing, setViewing] = useState<AdminUser | null>(null);
  const [erasing, setErasing] = useState<AdminUser | null>(null);
  const total = users.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));

  return (
    <>
      <PageHeader
        title={t("users.pageTitle")}
        description={t("users.subtitle")}
        actions={
          <Button onClick={() => setCreating(true)}>
            <UserPlus aria-hidden="true" />
            {t("users.new")}
          </Button>
        }
      />

      <Card>
        <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center sm:px-6">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute start-3 top-1/2 size-[1.125rem] -translate-y-1/2 text-subtle" aria-hidden="true" />
            <Input
              type="search"
              value={q}
              onChange={(e) => { setQ(e.target.value); setPage(0); }}
              placeholder={t("users.searchPlaceholder")}
              aria-label={t("users.searchPlaceholder")}
              className="ps-10"
            />
          </div>
          <Select
            value={status}
            onChange={(e) => { setStatus(e.target.value as typeof status); setPage(0); }}
            aria-label={t("users.filterStatus")}
            className="sm:w-44"
          >
            <option value="all">{t("common.all")}</option>
            <option value="active">{t("common.active")}</option>
            <option value="inactive">{t("common.inactive")}</option>
          </Select>
        </div>

        {users.isLoading ? (
          <div className="flex flex-col gap-3 p-6">
            {Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-12" />)}
          </div>
        ) : users.data && users.data.items.length === 0 ? (
          <EmptyState icon={<Users />} title={t("users.empty")} />
        ) : (
          <Table aria-busy={users.isFetching || undefined}>
            <THead>
              <tr>
                <TH>{t("users.colUser")}</TH>
                <TH className="hidden sm:table-cell">{t("users.colRoles")}</TH>
                <TH className="hidden md:table-cell">{t("users.colLastLogin")}</TH>
                <TH className="hidden sm:table-cell">{t("users.colStatus")}</TH>
                <TH className="w-14"><span className="sr-only">{t("common.actions")}</span></TH>
              </tr>
            </THead>
            <TBody>
              {users.data?.items.map((u) => {
                const roles = (
                  <div className="flex max-w-md flex-wrap gap-1.5">
                        {u.is_superadmin ? (
                          <Badge tone="primary"><ShieldCheck aria-hidden="true" />{t("roles.superadmin")}</Badge>
                        ) : null}
                        {u.memberships.map((m) => (
                          <Badge key={m.club.id} className="max-w-full items-start whitespace-normal rounded-xl py-1 [&_svg]:mt-0.5">
                            <Building2 aria-hidden="true" />
                            <span>
                              {m.club.name}
                              <span aria-hidden="true"> · </span>
                              <span className="whitespace-nowrap">{t(`roles.${m.role}`)}</span>
                            </span>
                          </Badge>
                        ))}
                        {!u.is_superadmin && !u.memberships.length ? <span className="text-xs text-subtle">—</span> : null}
                      </div>
                );
                const status = (
                  <div className="flex flex-col items-start gap-1">
                        {u.is_active ? (
                          <Badge tone="success"><CircleCheck aria-hidden="true" />{t("common.active")}</Badge>
                        ) : (
                          <Badge><Ban aria-hidden="true" />{t("common.inactive")}</Badge>
                        )}
                        {u.mfa_enabled ? (
                          <span className="inline-flex items-center gap-1 text-xs text-muted">
                            <Smartphone className="size-3.5" aria-hidden="true" />
                            {t("users.mfaOn")}
                          </span>
                        ) : null}
                        {u.must_change_password ? (
                          <span className="inline-flex items-center gap-1 text-xs text-warning">
                            <CircleDashed className="size-3.5" aria-hidden="true" />
                            {t("users.mustChange")}
                          </span>
                        ) : null}
                      </div>
                );
                return (
                <TR key={u.id}>
                  <TD className="w-full max-w-0 sm:w-auto sm:max-w-none">
                    <div className="flex min-w-0 items-center gap-3">
                      <Avatar name={u.full_name} />
                      <div className="min-w-0">
                        <p className="flex items-center gap-2 truncate font-medium text-fg">
                          {u.full_name}
                          {u.id === me.id ? <Badge>{t("common.you")}</Badge> : null}
                        </p>
                        <p className="truncate text-xs text-muted" dir="ltr">{u.email}</p>
                        <div className="mt-2 flex flex-col gap-1.5 sm:hidden">
                          {roles}
                          {status}
                        </div>
                      </div>
                    </div>
                  </TD>
                  <TD className="hidden sm:table-cell">{roles}</TD>
                  <TD className="hidden whitespace-nowrap text-muted md:table-cell">
                    {u.last_login_at ? (
                      <time dateTime={u.last_login_at} title={format.dateTime(new Date(u.last_login_at), { dateStyle: "medium", timeStyle: "short" })}>
                        {format.relativeTime(new Date(u.last_login_at), now)}
                      </time>
                    ) : t("common.never")}
                  </TD>
                  <TD className="hidden sm:table-cell">{status}</TD>
                  <TD>
                    {u.anonymized_at ? null : <Dropdown>
                      <DropdownTrigger asChild>
                        <Button variant="ghost" size="icon" aria-label={`${t("common.actions")}: ${u.full_name}`}>
                          <MoreHorizontal aria-hidden="true" />
                        </Button>
                      </DropdownTrigger>
                      <DropdownContent align="end">
                        <DropdownItem onSelect={() => setEditing(u)}>
                          <Building2 aria-hidden="true" />{t("users.editMemberships")}
                        </DropdownItem>
                        <DropdownItem onSelect={() => setPending({ kind: "reset", user: u })}>
                          <KeyRound aria-hidden="true" />{t("users.resetPassword")}
                        </DropdownItem>
                        <DropdownItem onSelect={() => setPending({ kind: "revoke", user: u })}>
                          <LogOut aria-hidden="true" />{t("users.revokeSessions")}
                        </DropdownItem>
                        {u.id !== me.id && u.mfa_enabled ? (
                          <DropdownItem onSelect={() => setPending({ kind: "resetMfa", user: u })}>
                            <Smartphone aria-hidden="true" />{t("users.resetMfa")}
                          </DropdownItem>
                        ) : null}
                        {u.id !== me.id ? (
                          <>
                            {u.is_active && !u.is_superadmin ? (
                              <DropdownItem onSelect={() => setViewing(u)}>
                                <Eye aria-hidden="true" />{t("impersonation.start")}
                              </DropdownItem>
                            ) : null}
                            <DropdownSeparator />
                            <DropdownItem onSelect={() => setPending({ kind: "toggleAdmin", user: u })}>
                              {u.is_superadmin ? <ShieldOff aria-hidden="true" /> : <ShieldCheck aria-hidden="true" />}
                              {u.is_superadmin ? t("users.removeSuperadmin") : t("users.makeSuperadmin")}
                            </DropdownItem>
                            <DropdownItem
                              onSelect={() => setPending({ kind: "toggleActive", user: u })}
                              className={u.is_active ? "text-danger [&_svg]:!text-danger" : undefined}
                            >
                              {u.is_active ? <Ban aria-hidden="true" /> : <CircleCheck aria-hidden="true" />}
                              {u.is_active ? t("users.deactivate") : t("users.activate")}
                            </DropdownItem>
                            <DropdownItem onSelect={() => setErasing(u)} className="text-danger [&_svg]:!text-danger">
                              <UserX aria-hidden="true" />{t("privacy.eraseUser")}
                            </DropdownItem>
                          </>
                        ) : null}
                      </DropdownContent>
                    </Dropdown>}
                  </TD>
                </TR>
                );
              })}
            </TBody>
          </Table>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-border px-4 py-3 sm:px-6">
          <p className="text-sm text-muted tabular">{t("users.total", { count: total })}</p>
          {pages > 1 ? (
            <div className="flex items-center gap-1">
              <Button variant="ghost" size="icon" disabled={page === 0} onClick={() => setPage((p) => p - 1)} aria-label={t("common.previousPage")}>
                <ChevronLeft className="rtl:rotate-180" aria-hidden="true" />
              </Button>
              <span className="px-2 text-sm tabular text-muted">{page + 1} / {pages}</span>
              <Button variant="ghost" size="icon" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)} aria-label={t("common.nextPage")}>
                <ChevronRight className="rtl:rotate-180" aria-hidden="true" />
              </Button>
            </div>
          ) : null}
        </div>
      </Card>

      <CreateUserDialog
        open={creating}
        clubs={clubs.data ?? []}
        onClose={() => setCreating(false)}
        onCreated={(password) => {
          setCreating(false);
          setTempPassword(password);
          toast.success(t("users.created"));
          void invalidate();
        }}
      />

      <EditMembershipsDialog user={editing} clubs={clubs.data ?? []} onClose={() => setEditing(null)} onSaved={invalidate} />

      <ConfirmDialog
        open={!!pending}
        title={
          pending?.kind === "reset" ? t("users.resetPassword")
            : pending?.kind === "revoke" ? t("users.revokeSessions")
            : pending?.kind === "resetMfa" ? t("users.resetMfa")
            : pending?.kind === "toggleAdmin" ? (pending.user.is_superadmin ? t("users.removeSuperadmin") : t("users.makeSuperadmin"))
            : pending?.user.is_active ? t("users.deactivate") : t("users.activate")
        }
        body={pending ? (pending.kind === "reset" ? t("users.resetConfirm", { name: pending.user.full_name }) : pending.kind === "resetMfa" ? t("users.resetMfaConfirm", { name: pending.user.full_name }) : `${pending.user.full_name} · ${pending.user.email}`) : ""}
        confirmLabel={t("users.confirm")}
        danger={pending?.kind === "toggleActive" && pending.user.is_active}
        busy={action.isPending}
        onCancel={() => setPending(null)}
        onConfirm={() => pending && action.mutate(pending)}
      />

      <EraseDialog
        open={!!erasing}
        title={t("privacy.eraseUser")}
        confirmText={erasing?.email ?? ""}
        confirmLabel={t("privacy.eraseUser")}
        onConfirm={async (text) => {
          await api.admin.anonymizeUser(erasing!.id, text);
          toast.success(t("privacy.eraseUserDone"));
          void invalidate();
        }}
        onClose={() => setErasing(null)}
      >
        <p>{t("privacy.eraseUserBody")}</p>
      </EraseDialog>
      {viewing ? <ImpersonateDialog user={viewing} onClose={() => setViewing(null)} /> : null}
      <TempPasswordDialog password={tempPassword} onClose={() => setTempPassword(null)} />
    </>
  );
}

function CreateUserDialog({
  open,
  clubs,
  onClose,
  onCreated,
}: {
  open: boolean;
  clubs: Club[];
  onClose: () => void;
  onCreated: (password: string) => void;
}) {
  const t = useTranslations();
  const locale = useLocale();
  const showError = useApiErrorToast();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [lang, setLang] = useState(locale);
  const [superadmin, setSuperadmin] = useState(false);
  const [memberships, setMemberships] = useState<MembershipInput[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  function reset() {
    setName(""); setEmail(""); setLang(locale); setSuperadmin(false); setMemberships([]); setErrors({});
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const fe: Record<string, string> = {};
    if (!name.trim()) fe.full_name = t("errors.required");
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) fe.email = t("errors.invalidEmail");
    setErrors(fe);
    if (Object.keys(fe).length) return;
    setBusy(true);
    try {
      const r = await api.admin.createUser({
        full_name: name.trim(), email: email.trim(), preferred_locale: lang as never, is_superadmin: superadmin, memberships,
      });
      reset();
      onCreated(r.temporary_password);
    } catch (err) {
      if (err instanceof ApiError && err.code === "admin.email_taken") setErrors({ email: t("errors.admin_email_taken") });
      else if (err instanceof ApiError && err.code === "common.validation") {
        setErrors(Object.fromEntries(err.fieldErrors.map((f) => [f.field.split(".")[0] ?? f.field, t("errors.common_validation")])));
      } else showError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) { reset(); onClose(); } }}>
      <DialogContent title={t("users.createTitle")} description={t("users.createSubtitle")} closeLabel={t("common.close")} className="max-w-xl">
        <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label={t("users.fullName")} error={errors.full_name} required>
              <Input value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" maxLength={200} autoFocus />
            </Field>
            <Field label={t("users.email")} error={errors.email} required>
              <Input type="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" />
            </Field>
          </div>
          <Field label={t("users.language")}>
            <Select value={lang} onChange={(e) => setLang(e.target.value)}>
              {locales.map((l) => <option key={l} value={l}>{localeInfo[l].nativeName}</option>)}
            </Select>
          </Field>
          <label className="flex cursor-pointer items-start justify-between gap-4 rounded-lg border border-border p-4">
            <span className="flex flex-col gap-0.5">
              <span className="text-sm font-medium">{t("users.superadmin")}</span>
              <span className="text-xs text-muted">{t("users.superadminHint")}</span>
            </span>
            <Switch checked={superadmin} onCheckedChange={setSuperadmin} aria-label={t("users.superadmin")} />
          </label>
          <div className="flex flex-col gap-2">
            <div>
              <p className="text-sm font-medium">{t("users.memberships")}</p>
              <p className="text-xs text-muted">{t("users.membershipsHint")}</p>
            </div>
            <MembershipsEditor clubs={clubs} value={memberships} onChange={setMemberships} />
          </div>
          <div className="flex justify-end gap-2 border-t border-border pt-5">
            <Button variant="secondary" onClick={() => { reset(); onClose(); }}>{t("common.cancel")}</Button>
            <Button type="submit" loading={busy}>{t("common.create")}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function EditMembershipsDialog({
  user,
  clubs,
  onClose,
  onSaved,
}: {
  user: AdminUser | null;
  clubs: Club[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const t = useTranslations();
  const showError = useApiErrorToast();
  const [value, setValue] = useState<MembershipInput[]>([]);
  const [busy, setBusy] = useState(false);
  const [lastUser, setLastUser] = useState<string | null>(null);

  if (user && user.id !== lastUser) {
    setLastUser(user.id);
    setValue(user.memberships.map((m) => ({ club_id: m.club.id, role: m.role })));
  }

  async function save() {
    if (!user) return;
    setBusy(true);
    try {
      await api.admin.setMemberships(user.id, value);
      toast.success(t("users.membershipsSaved"));
      onSaved();
      setLastUser(null);
      onClose();
    } catch (e) {
      showError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!user} onOpenChange={(o) => { if (!o) { setLastUser(null); onClose(); } }}>
      <DialogContent title={t("users.editMemberships")} description={user ? `${user.full_name} · ${user.email}` : undefined} closeLabel={t("common.close")} className="max-w-xl">
        <MembershipsEditor clubs={clubs} value={value} onChange={setValue} />
        <div className="mt-6 flex justify-end gap-2 border-t border-border pt-5">
          <Button variant="secondary" onClick={() => { setLastUser(null); onClose(); }}>{t("common.cancel")}</Button>
          <Button loading={busy} onClick={save}>{t("common.save")}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
