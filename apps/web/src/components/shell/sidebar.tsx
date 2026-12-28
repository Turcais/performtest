"use client";

import { useTranslations } from "next-intl";
import { MadeBy } from "@/components/ui/made-by";
import { Link, usePathname } from "@/i18n/navigation";
import { cn } from "@/lib/cn";
import { useBrand } from "./brand-context";
import { Logo } from "./logo";
import { adminNav, workNav, type NavItem } from "./nav";
import { useSessionUser } from "./session-context";

function NavLink({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  const t = useTranslations();
  const pathname = usePathname();
  const active = item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`);
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "group relative flex min-h-11 items-center gap-3 rounded-lg px-3 py-1.5 text-sm font-medium leading-snug transition-colors",
        active ? "bg-surface text-fg shadow-xs ring-1 ring-border" : "text-muted hover:bg-surface/60 hover:text-fg",
      )}
    >
      {active ? <span className="absolute inset-y-2.5 start-0 w-[3px] rounded-full bg-primary" aria-hidden="true" /> : null}
      <Icon className={cn("size-[1.125rem] shrink-0", active ? "text-primary" : "text-subtle group-hover:text-muted")} aria-hidden="true" />
      <span className="min-w-0 flex-1 text-pretty">{t(`nav.${item.key}`)}</span>
      {item.phase ? (
        <span className="shrink-0 whitespace-nowrap rounded-md bg-sunken px-1.5 py-0.5 text-xs font-medium text-subtle ring-1 ring-inset ring-border">
          {t("common.phase", { number: item.phase })}
        </span>
      ) : null}
    </Link>
  );
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const t = useTranslations();
  const user = useSessionUser();
  const brand = useBrand();
  const isStaff = user.is_superadmin || user.memberships.some((m) => m.role === "club_admin" || m.role === "coach");
  const isClubAdmin = user.is_superadmin || user.memberships.some((m) => m.role === "club_admin");
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 shrink-0 items-center px-5">
        <Link href="/" onClick={onNavigate} className="flex min-w-0 max-w-full rounded-md" aria-label={brand.org_name || t("meta.appName")}>
          <Logo />
        </Link>
      </div>
      <nav aria-label={t("nav.primary")} className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 pb-4 pt-2">
        <div className="flex flex-col gap-1">
          <p className="px-3 pb-1 text-xs font-medium text-subtle">{t("nav.groupWork")}</p>
          {workNav.filter((item) => (!item.staff || isStaff) && (!item.clubAdmin || isClubAdmin)).map((item) => <NavLink key={item.href} item={item} onNavigate={onNavigate} />)}
        </div>
        {user.is_superadmin ? (
          <div className="flex flex-col gap-1">
            <p className="px-3 pb-1 text-xs font-medium text-subtle">{t("nav.groupAdmin")}</p>
            {adminNav.map((item) => <NavLink key={item.href} item={item} onNavigate={onNavigate} />)}
          </div>
        ) : null}
      </nav>
      <div className="shrink-0 border-t border-border px-5 py-4 text-xs text-subtle">
        <p>{t("common.copyright", { year: new Date().getFullYear() })}</p>
        <p className="mt-1"><MadeBy /></p>
      </div>
    </div>
  );
}
