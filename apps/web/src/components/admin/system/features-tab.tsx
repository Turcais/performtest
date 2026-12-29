"use client";

import type { Features } from "@performetre/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api-browser";
import { useApiErrorToast } from "@/lib/use-api-error";
import { Loaded } from "./shared";

const KEY = ["admin", "system", "features"];
const ORDER: (keyof Features)[] = ["parent_reports", "club_comparison", "athlete_import", "server_pdf", "camera_measurement"];

export function FeaturesTab() {
  const t = useTranslations("system");
  const qc = useQueryClient();
  const router = useRouter();
  const showError = useApiErrorToast();
  const q = useQuery({ queryKey: KEY, queryFn: () => api.system.features() });
  const save = useMutation({
    mutationFn: (v: Features) => api.system.saveFeatures(v),
    onSuccess: (r) => { qc.setQueryData(KEY, r); toast.success(t("saved")); router.refresh(); },
    onError: showError,
  });
  return (
    <Loaded query={q}>
      {(data) => (
        <Card>
          <CardHeader className="pb-5">
            <CardTitle>{t("tab.features")}</CardTitle>
            <CardDescription>{t("feature.about")}</CardDescription>
          </CardHeader>
          <ul className="divide-y divide-border border-t border-border">
            {ORDER.map((k) => (
              <li key={k}>
                <label className="flex min-h-11 cursor-pointer items-center justify-between gap-6 px-5 py-4 text-sm sm:px-6">
                  <span className="min-w-0">
                    <span className="font-medium">{t(`feature.${k}`)}</span>
                    <span className="block text-muted">{t(`feature.${k}Hint`)}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-3">
                    <span className="text-muted">{t(data[k] ? "on" : "offState")}</span>
                    <Switch checked={data[k]} disabled={save.isPending} onCheckedChange={(on) => save.mutate({ ...data, [k]: on })} />
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </Loaded>
  );
}
