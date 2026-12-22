"use client";

import type { PlausibilityWarning } from "@performetre/api-client";
import { Building2, TriangleAlert } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { useCatalogText } from "@/components/work/catalog-text";
import { useActiveClub, type WorkClub } from "@/components/shell/club-context";
import { Card } from "@/components/ui/card";
import { EmptyState, Skeleton } from "@/components/ui/misc";

/** Etkin kulüp yoksa (veli ya da üyeliksiz kullanıcı) açıklayıcı boş durum; varsa çocuklara kulübü verir. */
export function WithClub({ children }: { children: (club: WorkClub) => ReactNode }) {
  const t = useTranslations("workspace");
  const { club, loading } = useActiveClub();
  if (loading) return <Skeleton className="h-40" />;
  if (!club)
    return (
      <Card>
        <EmptyState icon={<Building2 />} title={t("noClubTitle")} description={t("noClubBody")} />
      </Card>
    );
  return <>{children(club)}</>;
}

/** Ölçüm değeri: kullanıcının dilinde ondalık ayırıcı, en çok 4 ondalık (eski deger_metni ile aynı hassasiyet). */
export function useMeasureFormat() {
  const f = useFormatter();
  const c = useCatalogText();
  return (v: unknown): string => {
    if (v === null || v === undefined || v === "") return "—";
    if (typeof v === "number") return f.number(v, { maximumFractionDigits: 4 });
    if (typeof v === "object") return (v as { name?: string }).name ?? "—";
    return c.name(String(v)); // hesaplanan sözcük değeri olabilir ("Sağ", "✅ Simetrik")
  };
}

/**
 * Olağandışı değer uyarısı — kayıt ENGELLENMEZ. Metin kullanıcının dilinde kurulur (API yapısal veri verir);
 * test ve değişken adları katalog çevirisinden gelir.
 */
export function useWarningText() {
  const t = useTranslations("warnings");
  const num = useMeasureFormat();
  const c = useCatalogText();
  const f = useFormatter();
  // Sınırlar (norm aralığı, rekor) eski _sayi_kisa gibi: 1 ondalık, 1000 ve üstünde tam sayı.
  const bound = (v: number | null | undefined) =>
    v == null ? "—" : f.number(v, { maximumFractionDigits: Math.abs(v) < 1000 ? 1 : 0 });
  return (w: PlausibilityWarning, athleteName?: string): string => {
    const unit = c.suffix(w.unit);
    const head = t("head", { test: c.name(w.test), variable: c.name(w.variable), value: num(w.value), unit });
    let body: string;
    if (w.kind === "norm") {
      body = t("norm", {
        low: bound(w.low), high: bound(w.high), unit, age: num(w.norm_age), sex: w.sex ?? "other",
      });
    } else if (w.kind === "world_record") {
      body = t("worldRecord", { record: bound(w.record), unit, holder: w.record_holder ?? "", sex: w.sex ?? "other" });
    } else {
      body = t(w.direction === "above" ? "previousAbove" : "previousBelow", {
        previous: num(w.previous), unit, date: w.previous_date ?? "",
      });
    }
    return `${athleteName ? `${athleteName}: ` : ""}${head} ${body}`;
  };
}

export function WarningList({ warnings, names }: { warnings: (PlausibilityWarning & { athlete_id?: string })[]; names?: Record<string, string> }) {
  const text = useWarningText();
  if (!warnings.length) return null;
  return (
    <ul className="flex flex-col gap-2" role="list">
      {warnings.map((w, i) => (
        <li key={i} className="flex items-start gap-2 rounded-lg bg-warning-soft px-3 py-2.5 text-sm text-fg">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
          <span>{text(w, w.athlete_id ? names?.[w.athlete_id] : undefined)}</span>
        </li>
      ))}
    </ul>
  );
}

export function ageOf(a: { birth_date?: string | null; profile_age?: number | null }): number | null {
  if (a.birth_date) {
    const b = new Date(a.birth_date);
    const now = new Date();
    let y = now.getFullYear() - b.getFullYear();
    if (now.getMonth() < b.getMonth() || (now.getMonth() === b.getMonth() && now.getDate() < b.getDate())) y -= 1;
    return y;
  }
  return a.profile_age ?? null;
}

export function fullName(a: { first_name: string; last_name: string }): string {
  return `${a.first_name} ${a.last_name}`.trim();
}
