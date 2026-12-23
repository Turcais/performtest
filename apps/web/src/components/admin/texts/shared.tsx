"use client";

import { ApiError, type TextItem, type TextProblem } from "@performetre/api-client";
import { localeInfo, type Locale } from "@performetre/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, CircleDashed, History, PenLine } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback } from "react";
import { Badge } from "@/components/ui/badge";
import { useRouter } from "@/i18n/navigation";

export type Area = TextItem["area"];

/** Menüde de adı olan bölümler o adı kullanır; ötekilerin adı `textsAdmin.section.*`. */
const FROM_NAV = new Set(["dashboard", "athletes", "sessions", "catalog", "results", "reports", "users", "clubs", "audit",
  "settings", "corrections", "comparison", "team", "privacy", "catalogAdmin", "textsAdmin", "system"]);

export function useSectionName() {
  const t = useTranslations();
  return useCallback(
    (area: Area, section: string) => {
      if (area === "messages" && FROM_NAV.has(section)) return t(`nav.${section}` as "nav.users");
      const key = `textsAdmin.section.${area === "reports" ? `r_${section}` : area === "catalog" ? `c_${section}` : section}` as "textsAdmin.section.common";
      return t.has(key) ? t(key) : section;
    },
    [t],
  );
}

export function TextStatusBadge({ status }: { status: TextItem["status"] }) {
  const t = useTranslations("textsAdmin.status");
  if (status === "reviewed") return <Badge tone="success"><CircleCheck aria-hidden="true" />{t("reviewed")}</Badge>;
  if (status === "outdated") return <Badge tone="warning"><History aria-hidden="true" />{t("outdated")}</Badge>;
  if (status === "missing") return <Badge tone="danger"><CircleAlert aria-hidden="true" />{t("missing")}</Badge>;
  if (status === "source") return <Badge>{t("source")}</Badge>;
  return <Badge><CircleDashed aria-hidden="true" />{t("unreviewed")}</Badge>;
}

export function EditedBadge() {
  const t = useTranslations("textsAdmin.status");
  return <Badge tone="info"><PenLine aria-hidden="true" />{t("edited")}</Badge>;
}

/** Metin kendi dilinde ve yönünde (Arapça sağdan sola). */
export const langProps = (locale: Locale) => ({ lang: locale, dir: localeInfo[locale].dir });

export function TextProblems({ problems }: { problems: TextProblem[] }) {
  const t = useTranslations("textsAdmin");
  return (
    <ul className="flex flex-col gap-1">
      {problems.map((p, i) => {
        const key = `problem.${p.code}` as "problem.syntax";
        return (
          <li key={i}>
            {p.key ? <code dir="ltr" className="me-1 break-all font-medium">{p.key}:</code> : null}
            {t.has(key) ? t(key, { names: (p.names ?? []).join("  "), count: p.count ?? 0 }) : p.code}
          </li>
        );
      })}
    </ul>
  );
}

export const textProblemsOf = (e: unknown): TextProblem[] =>
  e instanceof ApiError && e.code === "texts.invalid" ? ((e.details as { problems?: TextProblem[] }).problems ?? []) : [];

/** Kayıttan sonra: editör listeleri yenilenir, açık sayfanın kendi metinleri de sunucudan yeniden gelir. */
export function useTextsChanged() {
  const qc = useQueryClient();
  const router = useRouter();
  return useCallback(async () => {
    router.refresh();
    void qc.invalidateQueries({ queryKey: ["catalog"] }); // test adları ve protokoller de düzeltilmiş olabilir
    await qc.invalidateQueries({ queryKey: ["admin", "texts"] });
  }, [qc, router]);
}
