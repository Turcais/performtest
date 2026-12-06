import { ArrowRight, Building2, CircleCheck, CircleDashed, KeyRound, ShieldAlert, ShieldX, Users } from "lucide-react";
import type { Metadata } from "next";
import { getFormatter, getTranslations } from "next-intl/server";
import { ActivityList } from "@/components/activity-list";
import { StatTile } from "@/components/dashboard/stat-tile";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { Link } from "@/i18n/navigation";
import { serverApi } from "@/lib/api-server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("dashboard"))("pageTitle") };
}

const MODULES = [
  { key: "moduleIdentity", phase: 0 },
  { key: "moduleAdmin", phase: 0 },
  { key: "moduleI18n", phase: 0 },
  { key: "moduleAthletes", phase: 1 },
  { key: "moduleField", phase: 2 },
  { key: "moduleAnalysis", phase: 3 },
  { key: "moduleReports", phase: 3 },
] as const;
/** Tamamlanan son faz (docs/YOL_HARITASI.md). */
const DONE_PHASE = 3;

function greetingKey(date: Date) {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone: "Europe/Istanbul" }).format(date));
  return hour < 12 ? "greetingMorning" : hour < 18 ? "greetingAfternoon" : "greetingEvening";
}

export default async function DashboardPage() {
  const t = await getTranslations();
  const format = await getFormatter();
  const data = await (await serverApi()).dashboard();
  const { user, overview } = data;
  const firstName = user.full_name.split(" ")[0] ?? user.full_name;
  const n = (v: number) => format.number(v);

  return (
    <>
      <PageHeader
        eyebrow={format.dateTime(new Date(), { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
        title={t(`dashboard.${greetingKey(new Date())}`, { name: firstName })}
        description={t("dashboard.subtitle")}
      />

      {overview ? (
        <section aria-label={t("dashboard.pageTitle")} className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatTile icon={Building2} label={t("dashboard.statClubs")} value={n(overview.clubs_active)}
            hint={t("dashboard.statClubsArchived", { count: overview.clubs_archived })} />
          <StatTile icon={Users} label={t("dashboard.statUsers")} value={n(overview.users_active)}
            hint={t("dashboard.statUsersInactive", { count: overview.users_inactive })} />
          <StatTile icon={KeyRound} label={t("dashboard.statSessions")} value={n(overview.sessions_active)}
            hint={t("dashboard.statSessionsHint")} />
          <StatTile
            icon={overview.denied_24h > 0 ? ShieldX : ShieldAlert}
            tone={overview.failed_logins_24h + overview.denied_24h > 0 ? "attention" : "neutral"}
            label={t("dashboard.statSecurity")}
            value={n(overview.failed_logins_24h + overview.denied_24h)}
            hint={t("dashboard.statSecurityHint", { failed: overview.failed_logins_24h, denied: overview.denied_24h })}
          />
        </section>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader className="flex-row items-center justify-between gap-3">
            <CardTitle className="shrink-0">{t("dashboard.activity")}</CardTitle>
            {user.is_superadmin ? (
              <Link
                href="/admin/audit"
                aria-label={t("dashboard.viewAudit")}
                className="inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap text-sm font-medium text-primary hover:underline"
              >
                <span className="sm:hidden">{t("dashboard.viewAll")}</span>
                <span className="hidden sm:inline">{t("dashboard.viewAudit")}</span>
                <ArrowRight className="size-4 rtl:rotate-180" aria-hidden="true" />
              </Link>
            ) : null}
          </CardHeader>
          <div className="mt-3 border-t border-border">
            <ActivityList items={data.recent_activity} emptyText={t("dashboard.activityEmpty")} />
          </div>
        </Card>

        <div className="flex flex-col gap-6 lg:col-span-2">
          {!user.is_superadmin ? (
            <Card>
              <CardHeader>
                <CardTitle>{t("dashboard.myClubs")}</CardTitle>
              </CardHeader>
              <CardContent className="pt-3">
                {user.memberships.length ? (
                  <ul className="flex flex-col gap-2">
                    {user.memberships.map((m) => (
                      <li key={m.club.id} className="flex items-center justify-between gap-3 rounded-lg bg-sunken px-3.5 py-3">
                        <span className="truncate text-sm font-medium">{m.club.name}</span>
                        <Badge tone="primary">{t(`roles.${m.role}`)}</Badge>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-muted">{t("dashboard.myClubsEmpty")}</p>
                )}
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>{t("dashboard.roadmapTitle")}</CardTitle>
              <CardDescription>{t("dashboard.roadmapSubtitle")}</CardDescription>
            </CardHeader>
            <CardContent className="pt-4">
              <ol className="flex flex-col">
                {MODULES.map((m, i) => {
                  const ready = m.phase <= DONE_PHASE;
                  return (
                    <li key={m.key} className="relative flex gap-3 pb-4 last:pb-0">
                      {i < MODULES.length - 1 ? (
                        <span className="absolute start-[0.6875rem] top-6 h-[calc(100%-1rem)] w-px bg-border" aria-hidden="true" />
                      ) : null}
                      {ready ? (
                        <CircleCheck className="relative size-[1.375rem] shrink-0 text-success" aria-hidden="true" />
                      ) : (
                        <CircleDashed className="relative size-[1.375rem] shrink-0 text-subtle" aria-hidden="true" />
                      )}
                      <div className="flex min-w-0 flex-1 items-start justify-between gap-3">
                        <span className={ready ? "min-w-0 pt-px text-sm font-medium text-fg" : "min-w-0 pt-px text-sm text-muted"}>{t(`dashboard.${m.key}`)}</span>
                        {ready ? (
                          <Badge tone="success" className="shrink-0">{t("dashboard.moduleReady")}</Badge>
                        ) : (
                          <Badge className="shrink-0">{t("common.phase", { number: m.phase })}</Badge>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}

export const dynamic = "force-dynamic";
