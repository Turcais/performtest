"use client";

import type { SystemHealth } from "@performetre/api-client";
import { useQuery } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, CircleMinus, CircleX, RefreshCw } from "lucide-react";
import { useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api-browser";
import { Loaded, useSystemFormat } from "./shared";

type Check = SystemHealth["checks"][number];

function StatusBadge({ status }: { status: Check["status"] }) {
  const t = useTranslations("system.status");
  if (status === "ok") return <Badge tone="success"><CircleCheck aria-hidden="true" />{t("ok")}</Badge>;
  if (status === "warning") return <Badge tone="warning"><CircleAlert aria-hidden="true" />{t("warning")}</Badge>;
  if (status === "error") return <Badge tone="danger"><CircleX aria-hidden="true" />{t("error")}</Badge>;
  return <Badge><CircleMinus aria-hidden="true" />{t("off")}</Badge>;
}

function useCheckText() {
  const t = useTranslations();
  const f = useSystemFormat();
  return (c: Check): string => {
    const d = c.data as Record<string, string | number | null>;
    const values: Record<string, string> = {};
    for (const [k, v] of Object.entries(d)) {
      if (v === null) values[k] = "—";
      else if (k.endsWith("_bytes")) values[k] = f.bytes(Number(v));
      else if (k === "at") values[k] = f.time(String(v));
      else if (k === "error") values[k] = t(`errors.system_email_${v}`);
      else values[k] = typeof v === "number" ? f.number(v) : v;
    }
    return t(`system.check.${c.name}_${c.code}`, values);
  };
}

export function HealthTab() {
  const t = useTranslations("system");
  const f = useSystemFormat();
  const text = useCheckText();
  const q = useQuery({ queryKey: ["admin", "system", "health"], queryFn: () => api.system.health(), refetchInterval: 60_000 });
  return (
    <Loaded query={q}>
      {(data) => {
        const worst = data.checks.some((c) => c.status === "error") ? "error" : data.checks.some((c) => c.status === "warning") ? "warning" : "ok";
        return (
          <Card>
            <CardHeader className="gap-3 pb-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-col gap-1">
                <CardTitle className="flex flex-wrap items-center gap-2">{t(`summary.${worst}`)}</CardTitle>
                <CardDescription>{t("checkedAt", { time: f.time(data.checked_at), version: data.version })}</CardDescription>
              </div>
              <Button variant="secondary" loading={q.isFetching} onClick={() => q.refetch()}>
                {q.isFetching ? null : <RefreshCw aria-hidden="true" />}{t("refresh")}
              </Button>
            </CardHeader>
            <ul className="divide-y divide-border border-t border-border">
              {data.checks.map((c) => (
                <li key={c.name} className="flex flex-col gap-2 px-5 py-4 sm:flex-row sm:items-center sm:gap-4 sm:px-6">
                  <p className="text-sm font-medium sm:w-52 sm:shrink-0">{t(`name.${c.name}`)}</p>
                  <p className="min-w-0 flex-1 text-sm text-muted">{text(c)}</p>
                  <StatusBadge status={c.status} />
                </li>
              ))}
            </ul>
          </Card>
        );
      }}
    </Loaded>
  );
}
