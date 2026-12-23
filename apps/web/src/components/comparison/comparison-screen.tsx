"use client";

import { Building2, CalendarRange, Users } from "lucide-react";
import { useTranslations } from "next-intl";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { WorkClub } from "@/components/shell/club-context";
import { useSessionUser } from "@/components/shell/session-context";
import { PageHeader } from "@/components/ui/misc";
import { WithClub } from "@/components/work/common";
import { cn } from "@/lib/cn";
import { ClubsTab } from "./clubs-tab";
import { GeneralTab } from "./general-tab";
import { SessionsTab } from "./sessions-tab";

const TABS = ["general", "sessions", "clubs"] as const;
type Tab = (typeof TABS)[number];
const ICON: Record<Tab, React.ReactNode> = { general: <Users />, sessions: <CalendarRange />, clubs: <Building2 /> };

/** Karşılaştırma (eski Sonuçlar → Karşılaştırma): Genel · Oturumlar arası · Kulüpler arası. Sekme adreste (?tab=). */
export function ComparisonScreen() {
  return <WithClub>{(club) => <Comparison key={club.id} club={club} />}</WithClub>;
}

function Comparison({ club }: { club: WorkClub }) {
  const t = useTranslations("comparison");
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const raw = params.get("tab");
  const { features } = useSessionUser();
  const tabs = TABS.filter((k) => k !== "clubs" || features.club_comparison);
  const tab: Tab = tabs.includes(raw as Tab) ? (raw as Tab) : "general";
  const go = (k: Tab) => router.replace(`${pathname}?tab=${k}`, { scroll: false });
  return (
    <>
      <PageHeader eyebrow={club.name} title={t("title")} description={t("subtitle")} />
      <div className="flex min-w-0 flex-col gap-5">
        <div className="-mx-1 min-w-0 overflow-x-auto px-1 pb-1">
          <div className="inline-flex rounded-lg border border-border bg-sunken p-1" role="tablist" aria-label={t("title")}>
            {tabs.map((k) => (
              <button key={k} type="button" role="tab" id={`cmp-tab-${k}`} aria-controls={`cmp-panel-${k}`}
                aria-selected={tab === k} onClick={() => go(k)}
                className={cn("flex min-h-11 items-center gap-2 whitespace-nowrap rounded-md px-4 text-sm",
                  tab === k ? "bg-surface font-semibold shadow-xs" : "text-muted hover:text-fg")}>
                <span aria-hidden="true" className="[&>svg]:size-4">{ICON[k]}</span>{t(`tabs.${k}`)}
              </button>
            ))}
          </div>
        </div>
        <div role="tabpanel" id={`cmp-panel-${tab}`} aria-labelledby={`cmp-tab-${tab}`} className="min-w-0">
          {tab === "general" ? <GeneralTab club={club} /> : null}
          {tab === "sessions" ? <SessionsTab club={club} /> : null}
          {tab === "clubs" ? <ClubsTab club={club} /> : null}
        </div>
      </div>
    </>
  );
}
