"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { PageHeader } from "@/components/ui/misc";
import { useRouter } from "@/i18n/navigation";
import { cn } from "@/lib/cn";
import { BackupTab } from "./backup-tab";
import { BrandTab } from "./brand-tab";
import { EmailTab } from "./email-tab";
import { FeaturesTab } from "./features-tab";
import { HealthTab } from "./health-tab";

const TABS = { health: HealthTab, backup: BackupTab, email: EmailTab, brand: BrandTab, features: FeaturesTab };
type Tab = keyof typeof TABS;
const ORDER = Object.keys(TABS) as Tab[];

/** Sistem (yalnız sistem yöneticisi): Sağlık · Yedek · E-posta · Marka · Özellikler. Sekme adreste (?tab=). */
export function SystemScreen() {
  const t = useTranslations();
  const router = useRouter();
  const wanted = useSearchParams().get("tab") as Tab | null;
  const tab: Tab = wanted && ORDER.includes(wanted) ? wanted : "health";
  const Panel = TABS[tab];
  return (
    <>
      <PageHeader title={t("nav.system")} description={t("system.subtitle")} />
      <div className="mb-5 flex w-fit max-w-full overflow-x-auto rounded-lg border border-border bg-sunken p-1" role="tablist" aria-label={t("nav.system")}>
        {ORDER.map((k) => (
          <button key={k} type="button" role="tab" id={`sys-tab-${k}`} aria-controls="sys-panel" aria-selected={tab === k}
            onClick={() => router.replace(`/admin/system?tab=${k}`)}
            className={cn("h-11 shrink-0 whitespace-nowrap rounded-md px-4 text-sm font-medium", tab === k ? "bg-surface text-fg shadow-xs" : "text-muted hover:text-fg")}>
            {t(`system.tab.${k}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="sys-panel" aria-labelledby={`sys-tab-${tab}`}><Panel /></div>
    </>
  );
}
