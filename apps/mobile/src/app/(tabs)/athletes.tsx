import { ageOf, fold, fullName } from "@performetre/field";
import { useRouter } from "expo-router";
import ChevronRight from "lucide-react-native/icons/chevron-right";
import UserPlus from "lucide-react-native/icons/user-plus";
import UsersRound from "lucide-react-native/icons/users-round";
import { useDeferredValue, useMemo, useState } from "react";
import { FlatList, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useTranslations } from "use-intl";
import { useOptionLabel } from "@/features/text";
import { useRoster } from "@/lib/data";
import { useSession } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { Avatar, Badge, Button, Chip, Empty, Icon, Input, Row, T } from "@/ui/base";
import { PageTitle, Select } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

export default function Athletes() {
  const { club } = useSession();
  return club ? <List key={club.id} clubId={club.id} name={club.name} /> : null;
}

function List({ clubId, name }: { clubId: string; name: string }) {
  const t = useTranslations();
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { label } = useOptionLabel();
  const roster = useRoster(clubId);
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("");
  const [archived, setArchived] = useState(false);
  const query = fold(useDeferredValue(q.trim()));
  const groups = useMemo(() => [...new Set(roster.list.map((a) => a.group_name).filter(Boolean))].sort(), [roster.list]);
  const rows = useMemo(
    () => roster.list.filter((a) => (archived || !a.archived_at) && (!group || a.group_name === group) && (!query || fold(fullName(a)).includes(query))),
    [archived, group, query, roster.list],
  );
  return (
    <View style={{ flex: 1, backgroundColor: c.canvas, paddingTop: insets.top + 16 }}>
      <View style={styles.head}>
        <PageTitle title={t("athletes.pageTitle")} subtitle={name} action={<Button icon={UserPlus} title={t("athletes.new")} onPress={() => router.push("/athlete/edit")} />} />
        <Input value={q} onChangeText={setQ} placeholder={t("athletes.search")} accessibilityLabel={t("athletes.search")} autoCorrect={false} />
        <View style={styles.filters}>
          {groups.length ? <View style={{ flex: 1, minWidth: 160 }}><Select label={t("athletes.group")} value={group} onChange={setGroup} options={[{ value: "", label: t("sessions.allGroups") }, ...groups.map((g) => ({ value: g, label: g }))]} /></View> : null}
          {roster.list.some((a) => a.archived_at) ? <Chip role="checkbox" label={t("athletes.showArchived")} selected={archived} onPress={() => setArchived(!archived)} /> : null}
        </View>
      </View>
      <QueryView query={roster}>
        {() => (
          <FlatList
            data={rows} keyExtractor={(a) => a.id} keyboardShouldPersistTaps="handled" refreshing={roster.isRefetching} onRefresh={() => void roster.refetch()}
            contentContainerStyle={styles.list}
            ListHeaderComponent={rows.length ? <T tone="muted" style={{ padding: 16, paddingBottom: 8 }} accessibilityLiveRegion="polite">{t("athletes.count", { count: rows.length })}</T> : undefined}
            ListEmptyComponent={<Empty icon={UsersRound} title={roster.list.length ? t("athletes.noMatch") : t("athletes.empty")} body={roster.list.length ? undefined : t("mobile.athletesEmpty")} />}
            renderItem={({ item: a, index }) => (
              <Row first={!index} start={<Avatar name={fullName(a)} />} title={fullName(a)}
                subtitle={[ageOf(a) != null ? t("sessions.ageShort", { age: ageOf(a)! }) : null, a.sport ? label("sports", a.sport) : null, a.group_name || null].filter(Boolean).join(", ")}
                end={<>{a.archived_at ? <Badge>{t("common.archived")}</Badge> : null}<Icon of={ChevronRight} flip /></>}
                onPress={() => router.push(`/athlete/${a.id}`)} />
            )}
          />
        )}
      </QueryView>
    </View>
  );
}
const styles = StyleSheet.create({
  head: { paddingHorizontal: 16, gap: 12, width: "100%", maxWidth: 760, alignSelf: "center" },
  filters: { flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "center" },
  list: { paddingBottom: 32, width: "100%", maxWidth: 760, alignSelf: "center" },
});
