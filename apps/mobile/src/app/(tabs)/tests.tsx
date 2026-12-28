import type { CatalogCardCode } from "@performetre/api-client";
import { fold } from "@performetre/field";
import { useRouter } from "expo-router";
import ChevronRight from "lucide-react-native/icons/chevron-right";
import Library from "lucide-react-native/icons/library";
import { useDeferredValue, useMemo, useState } from "react";
import { FlatList, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useTranslations } from "use-intl";
import { useCatalogText } from "@/features/text";
import { useCatalogTests } from "@/lib/data";
import { useTheme } from "@/lib/theme";
import { Empty, Icon, Input, Row, T } from "@/ui/base";
import { PageTitle, Select } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

/** Test kataloğu: süzme telefonda yapılır, çevrimdışı da çalışır. */
export default function Tests() {
  const t = useTranslations("catalog");
  const { c } = useTheme();
  const cat = useCatalogText();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const tests = useCatalogTests();
  const [q, setQ] = useState("");
  const [card, setCard] = useState("");
  const query = fold(useDeferredValue(q.trim()));
  const cards = useMemo(() => {
    const n = new Map<string, number>();
    for (const x of tests.list) n.set(x.card, (n.get(x.card) ?? 0) + 1);
    return [...n];
  }, [tests.list]);
  const rows = useMemo(
    () => tests.list.filter((x) => (!card || x.card === card) && (!query || fold([x.name, x.category, x.battery ?? "", x.branch ?? ""].flatMap((s) => [s, cat.name(s)]).join(" ")).includes(query))),
    [card, cat, query, tests.list],
  );
  return (
    <View style={{ flex: 1, backgroundColor: c.canvas, paddingTop: insets.top + 16 }}>
      <View style={styles.head}>
        <PageTitle title={t("pageTitle")} />
        <Input value={q} onChangeText={setQ} placeholder={t("search")} accessibilityLabel={t("search")} autoCorrect={false} />
        <Select label={t("qualityFilter")} value={card} onChange={setCard}
          options={[{ value: "", label: `${t("allQualities")} (${tests.list.length})` }, ...cards.map(([k, n]) => ({ value: k, label: `${t(`card.${k as CatalogCardCode}`)} (${n})` }))]} />
      </View>
      <QueryView query={tests}>
        {() => (
          <FlatList
            data={rows} keyExtractor={(x) => x.name} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.list} initialNumToRender={12}
            ListHeaderComponent={rows.length ? <T tone="muted" style={{ padding: 16, paddingBottom: 8 }} accessibilityLiveRegion="polite">{t("count", { count: rows.length })}</T> : undefined}
            ListEmptyComponent={<Empty icon={Library} title={t("noMatch")} />}
            renderItem={({ item: x, index }) => (
              <Row first={!index} title={cat.name(x.name)} subtitle={`${cat.name(x.battery ?? x.branch ?? x.category)}\n${t(`card.${x.card}`)}, ${t(`norm.${x.norm}`).toLocaleLowerCase(cat.locale)}`}
                end={<Icon of={ChevronRight} flip />} onPress={() => router.push({ pathname: "/test", params: { name: x.name } })} />
            )}
          />
        )}
      </QueryView>
    </View>
  );
}
const styles = StyleSheet.create({
  head: { paddingHorizontal: 16, gap: 12, width: "100%", maxWidth: 760, alignSelf: "center" },
  list: { paddingBottom: 32, width: "100%", maxWidth: 760, alignSelf: "center" },
});
