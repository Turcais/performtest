"use client";

import type { CatalogCardCode, CatalogTest } from "@performetre/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { BookOpenCheck, Image as ImageIcon, Library, Search, Users } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useDeferredValue, useState } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { cn } from "@/lib/cn";

export function CatalogScreen() {
  const t = useTranslations("catalog");
  const [q, setQ] = useState("");
  const c = useCatalogText();
  const query = useDeferredValue(q.trim());
  // Sonuçlar ekranından "eksik nitelik" bağlantısı: /catalog?card=<kod>
  const initialCard = useSearchParams().get("card") ?? "";
  const [card, setCard] = useState<CatalogCardCode | "">(initialCard as CatalogCardCode | "");
  const [category, setCategory] = useState("");

  const cards = useQuery({ queryKey: ["catalog", "cards"], queryFn: () => api.catalog.cards(), staleTime: 5 * 60_000 });
  const categories = useQuery({ queryKey: ["catalog", "categories"], queryFn: () => api.catalog.categories(), staleTime: 5 * 60_000 });
  const tests = useQuery({
    queryKey: ["catalog", "tests", c.locale, query, card, category],
    queryFn: () => api.catalog.tests({ q: query || undefined, card: card || undefined, category: category || undefined, limit: 1000, lang: c.locale }),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });

  return (
    <>
      <PageHeader title={t("pageTitle")} description={t("subtitle")} />
      <div className="flex flex-col gap-4 pb-5">
        <div className="flex flex-col gap-3 sm:flex-row">
          <label className="relative block w-full sm:max-w-md">
            <span className="sr-only">{t("search")}</span>
            <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden="true" />
            <Input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} className="ps-9" />
          </label>
          <Select value={category} onChange={(e) => setCategory(e.target.value)} className="w-full sm:w-80" aria-label={t("category")}>
            <option value="">{t("allCategories")}</option>
            {(categories.data ?? []).map((x) => <option key={x.name} value={x.name}>{c.name(x.name)} ({x.count})</option>)}
          </Select>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label={t("qualityFilter")}>
          <Chip active={card === ""} onClick={() => setCard("")}>{t("allQualities")}</Chip>
          {(cards.data ?? []).map((k) => (
            <Chip key={k.code} active={card === k.code} onClick={() => setCard(card === k.code ? "" : (k.code as CatalogCardCode))}>
              {t(`card.${k.code as CatalogCardCode}`)} <span className="tabular text-muted">{k.count}</span>
            </Chip>
          ))}
        </div>
      </div>
      {tests.isLoading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-36" />)}</div>
      ) : !tests.data?.length ? (
        <Card><EmptyState icon={<Library />} title={t("noMatch")} /></Card>
      ) : (
        <>
          <p className="pb-3 text-sm text-muted" aria-live="polite">{t("count", { count: tests.data.length })}</p>
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {tests.data.map((x) => <TestCard key={x.name} test={x} />)}
          </ul>
        </>
      )}
    </>
  );
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex min-h-11 items-center gap-1.5 rounded-full border px-4 text-sm font-medium transition-colors",
        active ? "border-primary bg-primary-soft text-on-primary-soft" : "border-border bg-surface text-fg hover:bg-sunken",
      )}
    >
      {children}
    </button>
  );
}

export function NormBadge({ norm }: { norm: CatalogTest["norm"] }) {
  const t = useTranslations("catalog");
  if (norm === "norm") return <Badge tone="success"><BookOpenCheck aria-hidden="true" />{t("norm.norm")}</Badge>;
  if (norm === "sample") return <Badge tone="info"><Users aria-hidden="true" />{t("norm.sample")}</Badge>;
  return <Badge>{t("norm.none")}</Badge>;
}

function TestCard({ test: x }: { test: CatalogTest }) {
  const c = useCatalogText();
  const t = useTranslations("catalog");
  return (
    <li>
      <Link
        href={{ pathname: "/catalog/test", query: { name: x.name } }}
        className="flex h-full flex-col gap-3 rounded-xl border border-border bg-surface p-4 shadow-xs transition-colors hover:border-primary"
      >
        <div className="flex items-start justify-between gap-3">
          <p className="font-semibold leading-snug">{c.name(x.name)}</p>
          {x.has_visual ? <ImageIcon className="size-4 shrink-0 text-subtle" aria-label={t("hasVisual")} /> : null}
        </div>
        <p className="line-clamp-2 text-sm text-muted">{c.name(x.battery ?? x.branch ?? x.category)}</p>
        <div className="mt-auto flex flex-wrap gap-1.5">
          <Badge tone="primary">{t(`card.${x.card}`)}</Badge>
          <NormBadge norm={x.norm} />
          {x.age_range ? <Badge>{t("ageRange", { min: x.age_range[0] ?? 0, max: x.age_range[1] ?? 0 })}</Badge> : null}
        </div>
      </Link>
    </li>
  );
}
