import CloudOff from "lucide-react-native/icons/cloud-off";
import RotateCw from "lucide-react-native/icons/rotate-cw";
import type { ReactNode } from "react";
import { ApiError } from "@performetre/api-client";
import { useTranslations } from "use-intl";
import { Button, Empty, Loading } from "./base";
import { useErrorText } from "./layout";

type Q<D> = { data: D | undefined; isError: boolean; error: unknown; fetchStatus: string; refetch: () => unknown };

/** Veri varsa gösterir (çevrimdışı da); yoksa yükleniyor, bağlantı yok ya da hata durumunu açıklar. */
export function QueryView<D>({ query, children }: { query: Q<D>; children: (data: D) => ReactNode }) {
  const t = useTranslations();
  const text = useErrorText();
  if (query.data !== undefined) return <>{children(query.data)}</>;
  const offline = query.fetchStatus === "paused" || (query.error instanceof ApiError && query.error.status === 0);
  if (query.isError || offline) {
    return (
      <Empty
        icon={CloudOff} title={offline ? t("mobile.needsConnection") : text(query.error)} body={offline ? t("mobile.needsConnectionBody") : undefined}
        action={<Button variant="secondary" icon={RotateCw} title={t("common.retry")} onPress={() => void query.refetch()} />}
      />
    );
  }
  return <Loading label={t("common.loading")} />;
}
