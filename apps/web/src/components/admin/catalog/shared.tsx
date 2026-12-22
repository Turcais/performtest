"use client";

import { ApiError, type AdminCatalogChange, type AdminCatalogProblem } from "@performetre/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { CircleDashed, PenLine, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback } from "react";
import { Badge } from "@/components/ui/badge";
import { useApiErrorToast } from "@/lib/use-api-error";

export type EditStatus = "builtin" | "modified" | "new" | "removed";

export const testHref = (name: string) => `/admin/catalog/test?name=${encodeURIComponent(name)}`;
export const normHref = (test: string, variable: string) =>
  `/admin/catalog/norm?test=${encodeURIComponent(test)}&variable=${encodeURIComponent(variable)}`;

export function StatusBadge({ status }: { status: EditStatus }) {
  const t = useTranslations("catalogAdmin.status");
  if (status === "builtin") return <Badge>{t("builtin")}</Badge>;
  if (status === "new") return <Badge tone="success"><Plus aria-hidden="true" />{t("new")}</Badge>;
  if (status === "removed") return <Badge tone="danger"><Trash2 aria-hidden="true" />{t("removed")}</Badge>;
  return <Badge tone="info"><PenLine aria-hidden="true" />{t("modified")}</Badge>;
}

export function PendingBadge() {
  const t = useTranslations("catalogAdmin");
  return <Badge tone="warning"><CircleDashed aria-hidden="true" />{t("pending")}</Badge>;
}

/** Sunucunun yapısal sorunu → kullanıcının dilinde tek satır. */
export function useProblemText() {
  const t = useTranslations("catalogAdmin");
  return useCallback(
    (p: AdminCatalogProblem) => {
      const key = `problem.${p.code}`;
      const text = t.has(key as "problem.no_rows")
        ? t(key as "problem.bad_cell", {
            variable: p.variable ?? "", age: p.age ?? 0, sex: p.sex ?? "female", line: p.line ?? 0, column: p.column ?? "",
            value: p.value || "—", count: p.count ?? 0, ranges: p.ranges ?? "", composite: p.composite ?? "",
          })
        : p.code;
      const where = [p.test, p.variable].filter(Boolean).join(" · ");
      return { where, text };
    },
    [t],
  );
}

export function ProblemList({ problems }: { problems: AdminCatalogProblem[] }) {
  const text = useProblemText();
  return (
    <ul className="flex flex-col gap-1">
      {problems.map((p, i) => {
        const { where, text: line } = text(p);
        return <li key={i}>{where ? <span className="font-medium"><bdi>{where}</bdi>: </span> : null}{line}</li>;
      })}
    </ul>
  );
}

export const problemsOf = (e: unknown): AdminCatalogProblem[] =>
  e instanceof ApiError && Array.isArray((e.details as { problems?: unknown })?.problems)
    ? ((e.details as { problems: AdminCatalogProblem[] }).problems)
    : [];

export function ChangeList({ changes }: { changes: AdminCatalogChange[] }) {
  const t = useTranslations("catalogAdmin");
  return (
    <ul className="flex flex-col divide-y divide-border">
      {changes.map((c, i) => (
        <li key={i} className="flex flex-col gap-0.5 py-2.5 text-sm">
          <span className="font-medium">
            {t(`change.${c.kind}`)}: <bdi>{c.test}{c.variable ? ` · ${c.variable}` : ""}</bdi>
          </span>
          {c.fields.length ? <span className="text-muted">{t("changedFields", { fields: c.fields.map((f) => (t.has(`field.${f}` as "field.unit") ? t(`field.${f}` as "field.unit") : f)).join(", ") })}</span> : null}
          {c.impact && c.impact.results ? <span className="text-muted">{t("impact", { results: c.impact.results, athletes: c.impact.athletes })}</span> : null}
        </li>
      ))}
    </ul>
  );
}

/** Taslak değişince ekrandaki bütün yönetim listeleri; çakışmada güncel taslak getirilir. */
export function useDraftSaved() {
  const qc = useQueryClient();
  const showError = useApiErrorToast();
  const refresh = useCallback(() => qc.invalidateQueries({ queryKey: ["admin", "catalog"] }), [qc]);
  const onError = useCallback(
    (e: unknown) => {
      if (!problemsOf(e).length) showError(e); // sorun listesi formun içinde gösterilir
      if (e instanceof ApiError && e.code === "catalog_admin.draft_conflict") void refresh();
    },
    [refresh, showError],
  );
  return { refresh, onError };
}
