"use client";

import type { TextItem, TextRef } from "@performetre/api-client";
import { localeInfo, locales, type Locale } from "@performetre/i18n";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Download, Languages, ListChecks, Search, Upload } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";
import { useApiErrorToast } from "@/lib/use-api-error";
import { ConfirmDialog } from "../confirm-dialog";
import { ExportDialog, ImportDialog } from "./file-dialogs";
import { EditedBadge, langProps, TextStatusBadge, useSectionName, useTextsChanged, type Area } from "./shared";
import { TextDialog } from "./text-dialog";

const PAGE = 25;
const STATUSES = ["open", "unreviewed", "outdated", "missing", "reviewed", "edited"] as const;

export function TextsScreen() {
  const t = useTranslations("textsAdmin");
  const tc = useTranslations("common");
  const ui = useLocale() as Locale;
  const sectionName = useSectionName();
  const changed = useTextsChanged();
  const showError = useApiErrorToast();
  const [locale, setLocale] = useState<Locale>(ui === "tr" ? "en" : ui);
  const [area, setArea] = useState<Area>("messages");
  const [section, setSection] = useState("");
  const [status, setStatus] = useState("");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [target, setTarget] = useState<TextRef | null>(null);
  const [dialog, setDialog] = useState<"export" | "import" | "review" | null>(null);

  useEffect(() => {
    const id = setTimeout(() => { setQ(text.trim()); setPage(0); }, 250);
    return () => clearTimeout(id);
  }, [text]);

  const isSource = locale === "tr";
  const shownStatus = isSource && status !== "edited" ? "" : status;
  const overview = useQuery({ queryKey: ["admin", "texts", "overview"], queryFn: () => api.texts.overview() });
  const query = { area, locale, section, q, limit: PAGE, offset: page * PAGE, ...(shownStatus ? { status: shownStatus } : {}) };
  const list = useQuery({ queryKey: ["admin", "texts", "list", query], queryFn: () => api.texts.list(query), placeholderData: keepPreviousData });
  const items = list.data?.items ?? [];
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));
  // Durum süzgeci açıkken onaylanan satırlar listeden düşer: son sayfa boşalırsa geri gel.
  if (list.data && !list.isPlaceholderData && page >= pages) setPage(pages - 1);
  const row = overview.data?.locales.find((r) => r.locale === locale);
  const reviewable = items.filter((i) => i.status === "unreviewed" || i.status === "outdated");

  const review = useMutation({
    mutationFn: () => api.texts.review({ area, locale, items: reviewable.map((i) => ({ key: i.key, fingerprint: i.fingerprint })) }),
    onSuccess: async (r) => {
      toast.success(t("reviewDone", { count: r.reviewed }), r.skipped ? { description: t("reviewSkipped", { count: r.skipped }) } : undefined);
      setDialog(null);
      await changed();
    },
    onError: showError,
  });
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(0); };
  const at = items.findIndex((i) => i.key === target?.key);
  const next = at >= 0 ? items[at + 1] : undefined;

  return (
    <>
      <PageHeader title={t("pageTitle")} description={t("subtitle")} actions={(
        <>
          <Button variant="secondary" onClick={() => setDialog("export")}><Download aria-hidden="true" />{t("export")}</Button>
          <Button variant="secondary" onClick={() => setDialog("import")}><Upload aria-hidden="true" />{t("import")}</Button>
        </>
      )} />

      <div className="mb-5 grid grid-cols-2 gap-2 sm:grid-cols-4 2xl:grid-cols-7" role="radiogroup" aria-label={tc("language")}>
        {locales.map((l) => {
          const r = overview.data?.locales.find((x) => x.locale === l);
          return (
            <button key={l} type="button" role="radio" aria-checked={locale === l} onClick={() => { if (l === "tr" && area === "catalog") { setArea("messages"); setSection(""); } reset(setLocale)(l); }}
              className={cn("flex min-h-16 flex-col items-start justify-center gap-0.5 rounded-xl border px-4 py-2.5 text-start text-sm",
                locale === l ? "border-primary bg-primary-soft text-on-primary-soft ring-1 ring-primary" : "border-border bg-surface hover:border-border-strong")}>
              <span className="font-semibold" lang={l}>{localeInfo[l].nativeName}</span>
              <span className={cn("tabular", locale === l ? "" : "text-muted")}>
                {!r ? "…" : l === "tr" ? t("status.source") : t("progress", { done: r.reviewed, total: r.total })}
              </span>
            </button>
          );
        })}
      </div>
      {row && !isSource ? (
        <p className="mb-4 max-w-3xl text-sm text-muted">{t("statusHint")}{row.outdated ? ` ${t("outdatedCount", { count: row.outdated })}` : ""}{row.missing ? ` ${t("missingCount", { count: row.missing })}` : ""}</p>
      ) : <p className="mb-4 max-w-3xl text-sm text-muted">{t("sourceHint")}</p>}

      <Card>
        <div className="grid gap-3 border-b border-border p-4 sm:grid-cols-2 sm:px-6 xl:grid-cols-[1fr_auto_auto_auto]">
          <label className="relative block">
            <span className="sr-only">{t("search")}</span>
            <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
            <Input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={t("search")} className="ps-9" maxLength={200} />
          </label>
          <Select value={area} aria-label={t("area")} onChange={(e) => { setSection(""); reset(setArea)(e.target.value as Area); }}>
            <option value="messages">{t("areaMessages")}</option>
            <option value="reports">{t("areaReports")}</option>
            {isSource ? null : <option value="catalog">{t("areaCatalog")}</option>}
          </Select>
          <Select value={section} aria-label={t("sectionLabel")} onChange={(e) => reset(setSection)(e.target.value)}>
            <option value="">{t("allSections")}</option>
            {(overview.data?.sections[area] ?? []).map((s) => <option key={s} value={s}>{sectionName(area, s)}</option>)}
          </Select>
          <Select value={shownStatus} aria-label={tc("status")} onChange={(e) => reset(setStatus)(e.target.value)}>
            <option value="">{t("allStatuses")}</option>
            {STATUSES.filter((s) => !isSource || s === "edited").map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
          </Select>
        </div>
        {area === "messages" ? null : <p className="border-b border-border px-4 py-3 text-sm text-muted sm:px-6">{t(area === "reports" ? "reportsHint" : "catalogHint")}</p>}

        {list.isLoading ? <div className="flex flex-col gap-3 p-6">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-16" />)}</div>
          : list.isError ? <div className="p-6"><Notice tone="danger">{t("loadFailed")}</Notice></div>
          : !items.length ? <EmptyState icon={<Languages />} title={t("noMatch")} />
          : (
            <ul className="divide-y divide-border" aria-busy={list.isFetching}>
              {items.map((i) => <Row key={i.key} item={i} locale={locale} name={sectionName(area, i.key.split(".")[0]!)} onEdit={() => setTarget({ area, key: i.key, locale })} />)}
            </ul>
          )}

        {total ? (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-3 text-sm text-muted sm:px-6">
            <span>{t("count", { count: total })}</span>
            <div className="flex flex-wrap items-center gap-2">
              {reviewable.length ? <Button variant="secondary" size="sm" onClick={() => setDialog("review")}><ListChecks aria-hidden="true" />{t("reviewPage", { count: reviewable.length })}</Button> : null}
              <Button variant="ghost" size="icon" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label={tc("previousPage")}><ChevronLeft className="rtl:rotate-180" aria-hidden="true" /></Button>
              <span className="tabular">{tc("pageOf", { page: page + 1, pages })}</span>
              <Button variant="ghost" size="icon" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)} aria-label={tc("nextPage")}><ChevronRight className="rtl:rotate-180" aria-hidden="true" /></Button>
            </div>
          </div>
        ) : null}
      </Card>

      <TextDialog target={target} onClose={() => setTarget(null)} onNext={next ? () => setTarget({ area, key: next.key, locale }) : undefined} />
      <ExportDialog open={dialog === "export"} locale={locale} onClose={() => setDialog(null)} />
      <ImportDialog open={dialog === "import"} locale={locale} onClose={() => setDialog(null)} />
      <ConfirmDialog open={dialog === "review"} busy={review.isPending} title={t("reviewTitle")} confirmLabel={t("reviewConfirm")}
        body={t("reviewBody", { count: reviewable.length })} onConfirm={() => review.mutate()} onCancel={() => setDialog(null)} />
    </>
  );
}

function Row({ item, locale, name, onEdit }: { item: TextItem; locale: Locale; name: string; onEdit: () => void }) {
  const tc = useTranslations("common");
  const t = useTranslations("textsAdmin");
  return (
    <li className="flex flex-col gap-3 px-4 py-4 sm:px-6 lg:flex-row lg:items-start">
      <div className="grid min-w-0 flex-1 gap-3 text-sm md:grid-cols-2">
        {locale === "tr" ? null : <p className="line-clamp-4 whitespace-pre-wrap text-muted" {...langProps("tr")}>{item.source}</p>}
        <p className="line-clamp-4 whitespace-pre-wrap font-medium" {...langProps(locale)}>{item.value ?? "—"}</p>
        <p className="text-muted md:col-span-2">{name} · <code dir="ltr" className="break-all">{item.key}</code></p>
      </div>
      <div className="flex shrink-0 flex-wrap items-center gap-2 lg:w-64 lg:justify-end">
        {item.edited ? <EditedBadge /> : null}
        <TextStatusBadge status={item.status} />
        <Button variant="secondary" size="sm" onClick={onEdit} aria-label={t("editNamed", { key: item.key })}>{tc("edit")}</Button>
      </div>
    </li>
  );
}
