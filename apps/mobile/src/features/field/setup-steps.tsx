import type { Athlete, CatalogTest, Study } from "@performetre/api-client";
import { ageOf, fold, fullName, prune, type Payload } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import ArrowDown from "lucide-react-native/icons/arrow-down";
import ArrowUp from "lucide-react-native/icons/arrow-up";
import Check from "lucide-react-native/icons/check";
import Info from "lucide-react-native/icons/info";
import Plus from "lucide-react-native/icons/plus";
import X from "lucide-react-native/icons/x";
import { useDeferredValue, useMemo, useState } from "react";
import { FlatList, Pressable, StyleSheet, View } from "react-native";
import { useTranslations } from "use-intl";
import { useCatalogText } from "@/features/text";
import { api } from "@/lib/api";
import { useTheme } from "@/lib/theme";
import { Banner, Button, Card, Field, Icon, IconButton, Input, T } from "@/ui/base";
import { DateField } from "@/ui/date-field";
import { Screen, Select } from "@/ui/layout";
import type { Update } from "./types";

const MAX_TESTS = 40, MAX_ATHLETES = 300; // sunucudaki sınırlar

export function TestsStep({ payload, update, tests, byName }: { payload: Payload; update: Update; tests: CatalogTest[]; byName: Record<string, CatalogTest> }) {
  const t = useTranslations();
  const { c } = useTheme();
  const cat = useCatalogText();
  const [q, setQ] = useState("");
  const query = fold(useDeferredValue(q.trim()));
  const available = useMemo(
    () => tests.filter((x) => x.bulk_entry && !x.closed && !payload.tests.includes(x.name) && (!query || fold([x.name, x.category, x.battery ?? ""].flatMap((s) => [s, cat.name(s)]).join(" ")).includes(query))),
    [cat, payload.tests, query, tests],
  );
  const order = useQuery({ queryKey: ["order", payload.tests], queryFn: () => api.catalog.orderWarnings(payload.tests), enabled: payload.tests.length > 1, staleTime: Infinity });
  const move = (i: number, d: -1 | 1) => update((p) => {
    const list = [...p.tests];
    [list[i], list[i + d]] = [list[i + d]!, list[i]!];
    return { ...p, tests: list };
  });
  return (
    <FlatList
      data={available} keyExtractor={(x) => x.name} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page} initialNumToRender={12}
      ListHeaderComponent={
        <View style={styles.head}>
          <T size="lg" weight="semibold" accessibilityRole="header">{t("sessions.selectedTests", { count: payload.tests.length })}</T>
          {payload.tests.length ? (
            <Card padded={false}>
              {payload.tests.map((name, i) => {
                const label = cat.name(name);
                return (
                  <View key={name} style={[styles.selected, i ? { borderTopWidth: 1, borderTopColor: c.border } : null]}>
                    <T tone="muted" tabular style={styles.num}>{i + 1}.</T>
                    <T weight="medium" style={styles.flex} tone={byName[name] ? "text" : "muted"}>{label}</T>
                    <IconButton icon={ArrowUp} tone="muted" disabled={!i} label={t("sessions.moveUp", { name: label })} onPress={() => move(i, -1)} style={styles.tight} />
                    <IconButton icon={ArrowDown} tone="muted" disabled={i === payload.tests.length - 1} label={t("sessions.moveDown", { name: label })} onPress={() => move(i, 1)} style={styles.tight} />
                    <IconButton icon={X} tone="muted" label={t("sessions.removeTest", { name: label })} onPress={() => update((p) => prune({ ...p, tests: p.tests.filter((x) => x !== name) }))} style={styles.tight} />
                  </View>
                );
              })}
            </Card>
          ) : null}
          {order.data?.length ? (
            <Banner tone="info" icon={Info}>
              <T weight="medium">{t("sessions.orderTitle")}</T>
              {order.data.map((w, i) => (
                <T key={i}>{t("sessions.orderWarning", { earlier: cat.name(w.earlier), later: cat.name(w.later), earlierComponent: t(`catalog.component.${w.earlier_component}`), laterComponent: t(`catalog.component.${w.later_component}`) })}</T>
              ))}
            </Banner>
          ) : null}
          <T size="lg" weight="semibold" accessibilityRole="header">{t("sessions.addTests")}</T>
          <Input value={q} onChangeText={setQ} placeholder={t("catalog.search")} accessibilityLabel={t("catalog.search")} autoCorrect={false} />
        </View>
      }
      ListEmptyComponent={<T tone="muted" style={styles.empty}>{t("catalog.noMatch")}</T>}
      renderItem={({ item: x }) => (
        <Pressable accessibilityRole="button" accessibilityLabel={`${t("sessions.addTests")}: ${cat.name(x.name)}`} disabled={payload.tests.length >= MAX_TESTS}
          onPress={() => update((p) => (p.tests.includes(x.name) ? p : { ...p, tests: [...p.tests, x.name] }))} style={({ pressed }) => [styles.option, { backgroundColor: pressed ? c.surfaceSunken : "transparent", borderBottomColor: c.border }]}>
          <View style={styles.flex}><T size="base" weight="medium">{cat.name(x.name)}</T><T tone="muted">{cat.name(x.battery ?? x.branch ?? x.category)}</T></View>
          <Icon of={Plus} tone="primary" size={22} />
        </Pressable>
      )}
    />
  );
}

export function AthletesStep({ payload, update, athletes, study }: { payload: Payload; update: Update; athletes: Athlete[]; study?: Study }) {
  const t = useTranslations();
  const { c } = useTheme();
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("");
  const [studyGroup, setStudyGroup] = useState("");
  const query = fold(useDeferredValue(q.trim()));
  const order = useMemo(() => new Map(payload.athletes.map((id, i) => [id, i + 1])), [payload.athletes]);
  const groups = useMemo(() => [...new Set(athletes.map((a) => a.group_name).filter(Boolean))].sort(), [athletes]);
  const visible = useMemo(
    () => athletes.filter((a) => (!a.archived_at || order.has(a.id)) && (!group || a.group_name === group) && (!studyGroup || study?.assignments[a.id] === studyGroup) && (!query || fold(fullName(a)).includes(query))),
    [athletes, group, order, query, study, studyGroup],
  );
  const toggle = (id: string) => update((p) => prune({ ...p, athletes: p.athletes.includes(id) ? p.athletes.filter((x) => x !== id) : [...p.athletes, id].slice(0, MAX_ATHLETES) }));
  const all = visible.length > 0 && visible.every((a) => order.has(a.id));
  return (
    <FlatList
      data={visible} keyExtractor={(a) => a.id} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page} extraData={order} initialNumToRender={14}
      ListHeaderComponent={
        <View style={styles.head}>
          <View><T size="lg" weight="semibold" accessibilityRole="header">{t("sessions.selectedAthletes", { count: payload.athletes.length })}</T><T tone="muted">{t("sessions.athletesHint")}</T></View>
          <Input value={q} onChangeText={setQ} placeholder={t("athletes.search")} accessibilityLabel={t("athletes.search")} autoCorrect={false} />
          {groups.length ? <Select label={t("athletes.group")} value={group} onChange={setGroup} options={[{ value: "", label: t("sessions.allGroups") }, ...groups.map((g) => ({ value: g, label: g }))]} /> : null}
          {study?.groups.length ? <Select label={t("sessions.studyGroup")} value={studyGroup} onChange={setStudyGroup} options={[{ value: "", label: t("sessions.studyGroup") }, ...study.groups.map((g) => ({ value: g, label: g }))]} /> : null}
          <Button variant="secondary" title={all ? t("sessions.clearSelection") : t("sessions.selectAll")} style={{ alignSelf: "flex-start" }}
            onPress={() => update((p) => all
              ? prune({ ...p, athletes: p.athletes.filter((id) => !visible.some((a) => a.id === id)) })
              : { ...p, athletes: [...p.athletes, ...visible.map((a) => a.id).filter((id) => !p.athletes.includes(id))].slice(0, MAX_ATHLETES) })} />
        </View>
      }
      ListEmptyComponent={<T tone="muted" style={styles.empty}>{athletes.length ? t("athletes.noMatch") : t("sessions.noAthletes")}</T>}
      renderItem={({ item: a }) => {
        const n = order.get(a.id);
        const age = ageOf(a);
        return (
          <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: !!n }} accessibilityLabel={fullName(a)} onPress={() => toggle(a.id)}
            style={({ pressed }) => [styles.option, { backgroundColor: n ? c.primarySoft : pressed ? c.surfaceSunken : "transparent", borderBottomColor: c.border }]}>
            <View style={[styles.box, { borderColor: n ? c.primary : c.borderStrong, backgroundColor: n ? c.primary : c.surface }]}>{n ? <Icon of={Check} size={16} tone="onPrimary" /> : null}</View>
            <View style={styles.flex}>
              <T size="base" weight="medium" tone={n ? "onSoft" : "text"}>{fullName(a)}</T>
              <T tone={n ? "onSoft" : "muted"}>{[age != null ? t("sessions.ageShort", { age }) : null, t(`athletes.sexValue.${a.sex as "female"}`), study?.assignments[a.id] || a.group_name || null].filter(Boolean).join(", ")}</T>
            </View>
            {n ? <T weight="semibold" tone="onSoft" tabular>{n}</T> : null}
          </Pressable>
        );
      }}
    />
  );
}

export function InfoStep({ payload, update }: { payload: Payload; update: Update }) {
  const t = useTranslations("sessions");
  const { info } = payload;
  const set = (k: "name" | "location" | "administrator") => (v: string) => update((p) => ({ ...p, info: { ...p.info, [k]: v } }));
  return (
    <Screen>
      <T tone="muted">{t("infoHint")}</T>
      {payload.study ? null : <Field label={t("name")} hint={t("nameHint")}><Input value={info.name} onChangeText={set("name")} maxLength={200} placeholder={t("namePlaceholder")} accessibilityLabel={t("name")} /></Field>}
      <Field label={t("date")} hint={t("dateHint")}><DateField label={t("date")} value={info.held_on ?? ""} onChange={(v) => update((p) => ({ ...p, info: { ...p.info, held_on: v || null } }))} /></Field>
      <Field label={t("location")}><Input value={info.location} onChangeText={set("location")} maxLength={200} accessibilityLabel={t("location")} /></Field>
      <Field label={t("administrator")}><Input value={info.administrator} onChangeText={set("administrator")} maxLength={200} accessibilityLabel={t("administrator")} /></Field>
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  page: { padding: 16, paddingBottom: 32, width: "100%", maxWidth: 760, alignSelf: "center" },
  head: { gap: 12, paddingBottom: 8 },
  selected: { flexDirection: "row", alignItems: "center", paddingStart: 12, minHeight: 52 },
  num: { width: 26 },
  tight: { width: 44 },
  option: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 60, paddingHorizontal: 12, paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth, borderRadius: 8 },
  box: { width: 26, height: 26, borderRadius: 6, borderWidth: 1.5, alignItems: "center", justifyContent: "center" },
  empty: { padding: 16 },
});
