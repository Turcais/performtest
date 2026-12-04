import type { AuditEvent } from "@performetre/api-client";
import { Ban, CircleCheck, CircleX } from "lucide-react";
import { getFormatter, getTranslations } from "next-intl/server";
import { Badge } from "@/components/ui/badge";

export async function outcomeBadge(outcome: string) {
  const t = await getTranslations("activity");
  if (outcome === "success") return <Badge tone="success"><CircleCheck aria-hidden="true" />{t("outcome_success")}</Badge>;
  if (outcome === "denied") return <Badge tone="danger"><Ban aria-hidden="true" />{t("outcome_denied")}</Badge>;
  return <Badge tone="warning"><CircleX aria-hidden="true" />{t("outcome_failure")}</Badge>;
}

export async function ActivityList({ items, emptyText }: { items: AuditEvent[]; emptyText: string }) {
  const t = await getTranslations("activity");
  const format = await getFormatter();
  const now = new Date();
  if (!items.length) return <p className="px-5 py-8 text-center text-sm text-muted sm:px-6">{emptyText}</p>;
  return (
    <ul className="divide-y divide-border">
      {await Promise.all(
        items.map(async (e) => {
          const base = e.action.replace(".", "_");
          const key = e.outcome !== "success" && t.has(`${base}_${e.outcome}`) ? `${base}_${e.outcome}` : base;
          return (
            <li key={e.id} className="flex items-center gap-3 px-5 py-3.5 sm:px-6">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-fg">{t.has(key) ? t(key) : t("unknown")}</p>
                <p className="flex min-w-0 flex-wrap items-baseline gap-x-1.5 text-xs text-muted">
                  <span className="min-w-0 truncate" dir="ltr">{e.actor_email || t("system")}</span>
                  <span aria-hidden="true">·</span>
                  <time className="shrink-0 whitespace-nowrap" dateTime={e.occurred_at}>
                    {format.relativeTime(new Date(e.occurred_at), now)}
                  </time>
                </p>
              </div>
              {e.outcome !== "success" ? <span className="shrink-0">{await outcomeBadge(e.outcome)}</span> : null}
            </li>
          );
        }),
      )}
    </ul>
  );
}
