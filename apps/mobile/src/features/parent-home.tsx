import { fullName } from "@performetre/field";
import { useQueries } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import ChevronRight from "lucide-react-native/icons/chevron-right";
import Lock from "lucide-react-native/icons/lock";
import UserRound from "lucide-react-native/icons/user-round";
import { useTranslations } from "use-intl";
import { api } from "@/lib/api";
import { useUser } from "@/lib/session";
import { Avatar, Card, Empty, Icon, Loading, Row } from "@/ui/base";
import { PageTitle, Screen } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

/** Veli: bağlı olduğu sporcular (veritabanı yalnız onları gösterir) → veli raporu. */
export function ParentHome() {
  const t = useTranslations("reports");
  const router = useRouter();
  const user = useUser();
  const clubs = user.memberships.filter((m) => m.role === "parent").map((m) => m.club);
  const queries = useQueries({ queries: clubs.map((c) => ({ queryKey: ["athletes", c.id, "linked"], queryFn: () => api.athletes.list(c.id, { limit: 100 }) })) });
  const list = queries.flatMap((q) => q.data?.items ?? []);
  const failed = queries.find((q) => q.data === undefined);
  return (
    <Screen top refreshing={queries.some((q) => q.isRefetching)} onRefresh={() => queries.forEach((q) => void q.refetch())}>
      <PageTitle title={t("title")} subtitle={t("parentSubtitle")} />
      {!user.features.parent_reports ? <Empty icon={Lock} title={t("parentOff")} />
        : list.length ? (
          <Card padded={false}>
            {list.map((a, i) => (
              <Row key={a.id} first={!i} start={<Avatar name={fullName(a)} />} title={fullName(a)} subtitle={t("tabs.parent")} end={<Icon of={ChevronRight} flip />}
                onPress={() => router.push({ pathname: "/report", params: { kind: "parent", id: a.id, name: fullName(a) } })} />
            ))}
          </Card>
        ) : failed ? <QueryView query={failed}>{() => <Loading />}</QueryView> : <Empty icon={UserRound} title={t("parentNone")} />}
    </Screen>
  );
}
