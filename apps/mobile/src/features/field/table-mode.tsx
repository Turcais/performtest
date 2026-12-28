import { cellState, cellValues, fullName, parseEntry, textOptions, withState, withValues } from "@performetre/field";
import ArrowRight from "lucide-react-native/icons/arrow-right";
import { useState } from "react";
import { FlatList, StyleSheet, View } from "react-native";
import { useTranslations } from "use-intl";
import { useCatalogText } from "@/features/text";
import { Button, Card, Chip, Input, T } from "@/ui/base";
import { Select } from "@/ui/layout";
import type { FieldCtx } from "./types";

/** Tablo kipi: seçilen testte bütün sporcuların değerleri; toplu görme ve düzeltme. */
export function TableMode({ payload, update, tests, athletes, onNext }: FieldCtx & { onNext: () => void }) {
  const t = useTranslations();
  const cat = useCatalogText();
  const [picked, setPicked] = useState(payload.position?.test ?? payload.tests[0] ?? "");
  const test = payload.tests.includes(picked) ? picked : (payload.tests[0] ?? "");
  const variables = tests[test]?.variables ?? [];
  const set = (athlete: string, v: string, value: string) => update((p) => {
    const c = { test, athlete };
    const vals = { ...cellValues(p, c), [v]: value };
    const next = withValues(p, c, vals);
    const any = Object.values(vals).some((x) => x.trim());
    return withState(next, c, any ? "done" : cellState(next, c) === "done" ? undefined : cellState(next, c));
  });
  return (
    <FlatList
      data={payload.athletes} keyExtractor={(x) => x} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page} extraData={payload}
      ListHeaderComponent={
        <View style={styles.head}>
          <Button variant="secondary" iconEnd={ArrowRight} title={t("mobile.openNext")} onPress={onNext} style={{ alignSelf: "flex-start" }} />
          <Select label={t("sessions.testsLabel")} value={test} onChange={setPicked} options={payload.tests.map((x, i) => ({ value: x, label: `${i + 1}. ${cat.name(x)}` }))} />
          <T tone="muted">{t("sessions.tableHint")}</T>
        </View>
      }
      renderItem={({ item: id }) => {
        const cell = { test, athlete: id };
        const vals = cellValues(payload, cell);
        const absent = cellState(payload, cell) === "absent";
        const name = athletes[id] ? fullName(athletes[id]) : "—";
        return (
          <Card>
            <View style={styles.row}>
              <T size="base" weight="semibold" style={{ flex: 1 }}>{name}</T>
              <Chip role="checkbox" label={t("sessions.absent")} selected={absent} onPress={() => update((p) => withState(p, cell, absent ? undefined : "absent"))} />
            </View>
            {absent ? null : (
              <View style={styles.wrap}>
                {variables.map((v) => {
                  const opts = textOptions(v);
                  return (
                    <View key={v} style={styles.cell}>
                      <T size="xs" tone="muted">{cat.name(v)}</T>
                      {opts
                        ? <View style={styles.row}>{opts.map((o) => <Chip key={o} label={cat.option(v, opts, o)} selected={vals[v] === o} onPress={() => set(id, v, vals[v] === o ? "" : o)} />)}</View>
                        : <Input value={vals[v] ?? ""} onChangeText={(x) => set(id, v, x)} keyboardType="decimal-pad" accessibilityLabel={`${name}, ${cat.name(v)}`} invalid={Number.isNaN(parseEntry(vals[v]))} ltr />}
                    </View>
                  );
                })}
              </View>
            )}
          </Card>
        );
      }}
    />
  );
}
const styles = StyleSheet.create({
  page: { padding: 16, gap: 12, width: "100%", maxWidth: 760, alignSelf: "center" },
  head: { gap: 12 },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  cell: { flexGrow: 1, flexBasis: "30%", minWidth: 100, gap: 4, justifyContent: "flex-end" },
});
