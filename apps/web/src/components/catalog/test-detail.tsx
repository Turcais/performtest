"use client";

import type { CatalogDetail } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Library, Pause, Play } from "lucide-react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { FigurePlayer, supports3d } from "@/components/figure/figure-player";
import { useCatalogText } from "@/components/work/catalog-text";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Notice } from "@/components/ui/notice";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { NormBadge } from "./catalog-screen";

/**
 * Katalog metni (protokol, adımlar) için küçük, GÜVENLİ biçimlendirici: yalnız **kalın**,
 * boş satırla paragraf, "1." / "-" ile başlayan satırlarla liste. HTML yorumlanmaz (React metin düğümleri).
 */
function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong> : <Fragment key={i}>{part}</Fragment>,
  );
}

export function RichText({ text }: { text: string }) {
  const blocks = text.split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  return (
    <div className="flex flex-col gap-3 text-sm leading-relaxed">
      {blocks.map((b, i) => {
        const lines = b.split("\n").map((l) => l.trim()).filter(Boolean);
        if (lines.every((l) => /^\d+[.)]\s/.test(l)))
          return <ol key={i} className="list-decimal ps-5">{lines.map((l, j) => <li key={j} className="py-0.5">{inline(l.replace(/^\d+[.)]\s/, ""))}</li>)}</ol>;
        if (lines.every((l) => /^[-•]\s/.test(l)))
          return <ul key={i} className="list-disc ps-5">{lines.map((l, j) => <li key={j} className="py-0.5">{inline(l.replace(/^[-•]\s/, ""))}</li>)}</ul>;
        return <p key={i}>{lines.map((l, j) => <Fragment key={j}>{j ? <br /> : null}{inline(l)}</Fragment>)}</p>;
      })}
    </div>
  );
}

export function TestDetailScreen() {
  const t = useTranslations("catalog");
  const { locale } = useCatalogText();
  const name = useSearchParams().get("name") ?? "";
  const detail = useQuery({
    queryKey: ["catalog", "test", locale, name],
    queryFn: () => api.catalog.test(name, locale),
    enabled: !!name,
    staleTime: 5 * 60_000,
    retry: false,
  });
  return (
    <div className="flex flex-col gap-6">
      <Button variant="ghost" asChild className="-ms-3 self-start">
        <Link href="/catalog"><ArrowLeft className="rtl:rotate-180" aria-hidden="true" />{t("backToCatalog")}</Link>
      </Button>
      {detail.isLoading ? (
        <Skeleton className="h-96" />
      ) : !detail.data ? (
        <Card><EmptyState icon={<Library />} title={t("notFound")} /></Card>
      ) : (
        <Detail d={detail.data} />
      )}
    </div>
  );
}

function Detail({ d }: { d: CatalogDetail }) {
  const c = useCatalogText();
  const t = useTranslations("catalog");
  return (
    <>
      <PageHeader
        eyebrow={c.name(d.category)}
        title={c.name(d.name)}
        description={
          <span className="flex flex-wrap gap-1.5 pt-1">
            <Badge tone="primary">{t(`card.${d.card}`)}</Badge>
            <NormBadge norm={d.norm} />
            {d.age_range ? <Badge>{t("ageRange", { min: d.age_range[0] ?? 0, max: d.age_range[1] ?? 0 })}</Badge> : null}
            {d.component ? <Badge>{t(`component.${d.component}`)}</Badge> : null}
          </span>
        }
      />
      {d.closed ? <Notice tone="info">{t("closedNotice")}</Notice> : null}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)]">
        <div className="flex flex-col gap-6">
          {d.protocol ? (
            <Card>
              <CardHeader><CardTitle>{t("protocol")}</CardTitle></CardHeader>
              <CardContent><RichText text={d.protocol} /></CardContent>
            </Card>
          ) : null}
          {d.steps ? (
            <Card>
              <CardHeader><CardTitle>{t("steps")}</CardTitle></CardHeader>
              <CardContent><RichText text={d.steps} /></CardContent>
            </Card>
          ) : null}
          {d.source ? (
            <Card>
              <CardHeader><CardTitle>{t("source")}</CardTitle></CardHeader>
              <CardContent dir="ltr">{/* künye özgün dilinde kalır */}<RichText text={d.source.split("\n").join("\n\n")} /></CardContent>
            </Card>
          ) : null}
        </div>
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader><CardTitle>{t("visual")}</CardTitle></CardHeader>
            <CardContent>
              {d.has_visual ? <Visual name={d.name} note={d.visual_note} /> : <p className="text-sm text-muted">{d.no_visual_reason || t("noVisual")}</p>}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>{t("variables")}</CardTitle></CardHeader>
            <CardContent>
              <ul className="flex flex-col gap-1.5 text-sm">{d.variables.map((v) => <li key={v}>{c.name(v)}</li>)}</ul>
              {!d.bulk_entry ? <p className="mt-3 text-xs text-muted">{t("notBulk")}</p> : null}
            </CardContent>
          </Card>
          {Object.keys(d.battery_info).length ? (
            <Card>
              <CardHeader><CardTitle>{d.battery ? c.name(d.battery) : t("battery")}</CardTitle></CardHeader>
              <CardContent>
                <dl className="flex flex-col gap-3 text-sm">
                  {Object.entries(d.battery_info).map(([k, v]) => (
                    <div key={k}>
                      <dt className="text-xs text-muted">{t.has(`batteryInfo.${k}`) ? t(`batteryInfo.${k}`) : k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
              </CardContent>
            </Card>
          ) : null}
          {d.shelves.length > 1 ? (
            <Card>
              <CardHeader><CardTitle>{t("shelves")}</CardTitle></CardHeader>
              <CardContent>
                <ul className="flex flex-col gap-2 text-sm">
                  {d.shelves.map((s, i) => <li key={i}>{[s.category, s.battery ?? s.branch].flatMap((x) => (x ? [c.name(x)] : [])).join(" · ")}</li>)}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>
    </>
  );
}

/**
 * Test görseli. SVG sunucuda izin listesiyle temizlenir (betik, olay özniteliği, dış bağlantı yok) ve renkleri
 * yalnız --tg-* token değişkenleridir; bu yüzden işaretleme doğrudan yerleştirilir. Hareket azaltma tercihinde
 * ve kullanıcı durdurduğunda durağan sahne gösterilir.
 */
function Visual({ name, note }: { name: string; note?: string | null }) {
  const t = useTranslations("catalog");
  const c = useCatalogText();
  const visual = useQuery({ queryKey: ["catalog", "visual", c.locale, name], queryFn: () => api.catalog.visual(name, c.locale), staleTime: 5 * 60_000, retry: false });
  const [reduced, setReduced] = useState(false);
  const [paused, setPaused] = useState(false);
  const [ended, setEnded] = useState(false);
  const [run, setRun] = useState(0);
  const [solid, setSolid] = useState<boolean | null>(null);   // üç boyutlu gösterim: null = henüz bakılmadı
  useEffect(() => setSolid(supports3d()), []);
  useEffect(() => {
    const m = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(m.matches);
    const on = () => setReduced(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  if (visual.isLoading || solid === null) return <Skeleton className="aspect-[4/3]" />;
  if (!visual.data) return <p className="text-sm text-muted">{t("noVisual")}</p>;
  const animated = !!visual.data.animated && !reduced && !paused;
  const markup = animated ? visual.data.animated : visual.data.static || visual.data.animated;
  const stage = solid ? visual.data.stage : null;
  const stopped = paused || (!!stage && ended);
  const toggle = () => {
    if (!stopped) { setPaused(true); return; }
    setPaused(false);
    setEnded(false);
    setRun(run + 1);
  };
  return (
    <figure className="flex flex-col gap-3">
      <div role="img" aria-label={t("visualAlt", { name: c.name(name) })} className="overflow-hidden rounded-lg border border-border bg-[var(--tg-yuzey)]">
        {stage ? (
          <FigurePlayer stage={stage} animated={animated} run={run} onEnd={() => setEnded(true)} onFail={() => setSolid(false)} />
        ) : (
          <div key={run} className="[&_svg]:h-auto [&_svg]:w-full" dangerouslySetInnerHTML={{ __html: markup }} />
        )}
      </div>
      {visual.data.animated && visual.data.static && !reduced ? (
        <Button variant="secondary" size="sm" className="self-start" onClick={toggle}>
          {stopped ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
          {stopped ? t("play") : t("pause")}
        </Button>
      ) : null}
      {note || visual.data.note ? <figcaption className="text-sm text-muted">{note || visual.data.note}</figcaption> : null}
    </figure>
  );
}
