"use client";

import type { Athlete } from "@performetre/api-client";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ChevronLeft, ChevronRight, FileUp, Plus, Search, UsersRound } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useDeferredValue, useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Avatar, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Switch } from "@/components/ui/switch";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { ageOf, fullName, WithClub } from "@/components/work/common";
import type { WorkClub } from "@/components/shell/club-context";
import { useSessionUser } from "@/components/shell/session-context";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { AthleteFormDialog, useOptionLabel } from "./athlete-form";

const PAGE = 50;

export function AthletesScreen() {
  return <WithClub>{(club) => <AthleteList key={club.id} club={club} />}</WithClub>;
}

function AthleteList({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const { features } = useSessionUser();
  const f = useFormatter();
  const qc = useQueryClient();
  const router = useRouter();
  const { label } = useOptionLabel();
  const [q, setQ] = useState("");
  const query = useDeferredValue(q.trim());
  const [archived, setArchived] = useState(false);
  const [page, setPage] = useState(0);
  const [creating, setCreating] = useState(false);

  const list = useQuery({
    queryKey: ["athletes", club.id, query, archived, page],
    queryFn: () => api.athletes.list(club.id, { q: query || undefined, include_archived: archived, limit: PAGE, offset: page * PAGE }),
    placeholderData: keepPreviousData,
  });
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));

  return (
    <>
      <PageHeader
        eyebrow={club.name}
        title={t("athletes.pageTitle")}
        description={t("athletes.subtitle")}
        actions={
          <>
            {features.athlete_import ? (
              <Button variant="secondary" asChild>
                <Link href="/athletes/import"><FileUp aria-hidden="true" />{t("athletes.import")}</Link>
              </Button>
            ) : null}
            <Button onClick={() => setCreating(true)}><Plus aria-hidden="true" />{t("athletes.new")}</Button>
          </>
        }
      />
      <Card>
        <div className="flex flex-col gap-3 border-b border-border px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <label className="relative block w-full sm:max-w-sm">
            <span className="sr-only">{t("athletes.search")}</span>
            <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
            <Input
              type="search"
              value={q}
              onChange={(e) => { setQ(e.target.value); setPage(0); }}
              placeholder={t("athletes.search")}
              className="ps-9"
            />
          </label>
          <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-muted">
            {t("athletes.showArchived")}
            <Switch checked={archived} onCheckedChange={(v) => { setArchived(v); setPage(0); }} aria-label={t("athletes.showArchived")} />
          </label>
        </div>
        {list.isLoading ? (
          <div className="flex flex-col gap-3 p-6">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : !list.data?.items.length ? (
          <EmptyState
            icon={<UsersRound />}
            title={query ? t("athletes.noMatch") : t("athletes.empty")}
            description={query ? undefined : t("athletes.emptyHint")}
            action={query ? undefined : (
              <div className="flex flex-wrap justify-center gap-2">
                <Button onClick={() => setCreating(true)}><Plus aria-hidden="true" />{t("athletes.new")}</Button>
                {features.athlete_import ? <Button variant="secondary" asChild><Link href="/athletes/import"><FileUp aria-hidden="true" />{t("athletes.import")}</Link></Button> : null}
              </div>
            )}
          />
        ) : (
          <>
            <Table>
              <THead>
                <tr>
                  <TH>{t("athletes.colName")}</TH>
                  <TH className="text-end">{t("athletes.colAge")}</TH>
                  <TH className="hidden sm:table-cell">{t("athletes.colSex")}</TH>
                  <TH className="hidden md:table-cell">{t("athletes.colSport")}</TH>
                  <TH className="hidden lg:table-cell">{t("athletes.colGroup")}</TH>
                  <TH className="hidden text-end lg:table-cell">{t("athletes.colHeightWeight")}</TH>
                </tr>
              </THead>
              <TBody>
                {list.data.items.map((a) => (
                  <TR key={a.id} className={a.archived_at ? "opacity-70" : undefined}>
                    <TD>
                      <Link href={`/athletes/${a.id}`} className="flex min-h-11 items-center gap-3 rounded-md font-medium hover:text-primary">
                        <Avatar name={fullName(a)} />
                        <span className="min-w-0">
                          <span className="block truncate">{fullName(a)}</span>
                          {a.archived_at ? <Badge className="mt-0.5"><Archive aria-hidden="true" />{t("common.archived")}</Badge> : null}
                        </span>
                      </Link>
                    </TD>
                    <TD className="text-end tabular">{ageOf(a) ?? "—"}</TD>
                    <TD className="hidden text-muted sm:table-cell">{t(`athletes.sexValue.${a.sex as "female" | "male"}`)}</TD>
                    <TD className="hidden text-muted md:table-cell">{a.sport ? label("sports", a.sport) : "—"}</TD>
                    <TD className="hidden text-muted lg:table-cell">{a.group_name || "—"}</TD>
                    <TD className="hidden text-end tabular text-muted lg:table-cell">
                      {a.height_cm != null ? f.number(a.height_cm) : "—"} / {a.weight_kg != null ? f.number(a.weight_kg) : "—"}
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            <div className="flex items-center justify-between gap-3 border-t border-border px-4 py-3 text-sm text-muted sm:px-6">
              <span className="tabular" aria-live="polite">{t("athletes.count", { count: total })}</span>
              {pages > 1 ? (
                <div className="flex items-center gap-1">
                  <Button variant="ghost" size="icon" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label={t("common.previousPage")}>
                    <ChevronLeft className="rtl:rotate-180" aria-hidden="true" />
                  </Button>
                  <span className="tabular">{t("common.pageOf", { page: page + 1, pages })}</span>
                  <Button variant="ghost" size="icon" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)} aria-label={t("common.nextPage")}>
                    <ChevronRight className="rtl:rotate-180" aria-hidden="true" />
                  </Button>
                </div>
              ) : null}
            </div>
          </>
        )}
      </Card>
      <AthleteFormDialog
        clubId={club.id}
        athlete={null}
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(a: Athlete) => {
          setCreating(false);
          toast.success(t("athletes.created"));
          void qc.invalidateQueries({ queryKey: ["athletes", club.id] });
          router.push(`/athletes/${a.id}`);
        }}
      />
    </>
  );
}
