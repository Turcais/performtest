"use client";

import { ChevronDown, LogOut, Settings } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import {
  Dropdown,
  DropdownContent,
  DropdownItem,
  DropdownSeparator,
  DropdownTrigger,
} from "@/components/ui/dropdown";
import { Avatar } from "@/components/ui/misc";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useSessionUser } from "./session-context";

export function roleSummary(t: ReturnType<typeof useTranslations>, user: ReturnType<typeof useSessionUser>): string {
  if (user.is_superadmin) return t("roles.superadmin");
  const roles = [...new Set(user.memberships.map((m) => m.role))];
  return roles.map((r) => t(`roles.${r}`)).join(" · ");
}

export function UserMenu() {
  const t = useTranslations();
  const user = useSessionUser();
  const router = useRouter();
  const locale = useLocale();
  const [busy, setBusy] = useState(false);

  async function signOut() {
    setBusy(true);
    try {
      await api.auth.logout();
    } finally {
      // Sunucu tarafı oturum silindi; istemci önbelleğinde kişisel veri kalmasın diye tam yeniden yükleme.
      window.location.assign(`/${locale}/login?signedOut=1`);
    }
  }

  return (
    <Dropdown>
      <DropdownTrigger
        className="flex min-h-11 items-center gap-2.5 rounded-lg px-1.5 text-start hover:bg-sunken sm:pe-2.5"
        aria-label={t("common.settings")}
      >
        <Avatar name={user.full_name} />
        <span className="hidden min-w-0 flex-col leading-tight md:flex">
          <span className="max-w-40 truncate text-sm font-medium text-fg">{user.full_name}</span>
          <span className="max-w-52 truncate text-xs text-muted">{roleSummary(t, user)}</span>
        </span>
        <ChevronDown className="hidden size-4 text-subtle md:block" aria-hidden="true" />
      </DropdownTrigger>
      <DropdownContent align="end" className="w-64">
        <div className="flex items-center gap-3 px-3 py-2.5">
          <Avatar name={user.full_name} className="size-10" />
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{user.full_name}</p>
            <p className="truncate text-xs text-muted" dir="ltr">{user.email}</p>
          </div>
        </div>
        <DropdownSeparator />
        <DropdownItem onSelect={() => router.push("/settings")}>
          <Settings aria-hidden="true" />
          {t("nav.settings")}
        </DropdownItem>
        <DropdownItem onSelect={signOut} disabled={busy}>
          <LogOut aria-hidden="true" />
          {t("common.signOut")}
        </DropdownItem>
      </DropdownContent>
    </Dropdown>
  );
}
