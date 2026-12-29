import type { NoteTag, PlausibilityWarning } from "@performetre/api-client";
import { onlineManager } from "@tanstack/react-query";
import {
  NOTE_TAGS, advance, cellMethods, cellState, cellValues, currentCell, fullName, parseEntry, queue, stepBack, textOptions, toApiValues, withMeasured, withNote, withValues, type Cell, type Payload,
} from "@performetre/field";
import { cameraSpec } from "@performetre/field/camera";
import ArrowRight from "lucide-react-native/icons/arrow-right";
import Camera from "lucide-react-native/icons/camera";
import Circle from "lucide-react-native/icons/circle";
import CircleCheck from "lucide-react-native/icons/circle-check";
import CircleDot from "lucide-react-native/icons/circle-dot";
import CircleMinus from "lucide-react-native/icons/circle-minus";
import Flag from "lucide-react-native/icons/flag";
import Grid3x3 from "lucide-react-native/icons/grid-3x3";
import ListOrdered from "lucide-react-native/icons/list-ordered";
import Settings2 from "lucide-react-native/icons/settings-2";
import StickyNote from "lucide-react-native/icons/sticky-note";
import Table2 from "lucide-react-native/icons/table-2";
import Timer from "lucide-react-native/icons/timer";
import TriangleAlert from "lucide-react-native/icons/triangle-alert";
import Undo2 from "lucide-react-native/icons/undo-2";
import { useEffect, useState } from "react";
import { FlatList, Pressable, ScrollView, StyleSheet, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useFormatter, useTranslations } from "use-intl";
import { useCatalogText, useMeasure, useWarningText } from "@/features/text";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { Banner, Button, Chip, Empty, Icon, IconButton, Input, T } from "@/ui/base";
import { Sheet } from "@/ui/layout";
import { CameraSheet } from "./camera-sheet";
import { Keypad, Stopwatch, tap } from "./keypad";
import { SwftPanel } from "./swft-panel";
import type { FieldCtx, Update } from "./types";

/** Denetim yanıtı bu süreden uzun sürerse ölçüm beklemez; aynı denetim gönderimde yeniden yapılır. */
const EVALUATE_MS = 3_500;
const evaluate: typeof api.athletes.evaluate = (id, body) => {
  if (!onlineManager.isOnline()) return Promise.reject(new Error("offline"));
  return Promise.race([api.athletes.evaluate(id, body), new Promise<never>((_, no) => setTimeout(() => no(new Error("slow")), EVALUATE_MS))]);
};

/** Sıradaki kipi: ekranda tek sporcu, tek test. Karşılaştırma ya da önceki değer GÖSTERİLMEZ (çalışma kuralı). */
export function NextMode({ payload, update, tests, athletes, measuredOn, onFinish, onTable, onSteps, finishing }: FieldCtx & { onSteps?: () => void; onFinish: () => void; onTable: () => void; finishing: boolean }) {
  const t = useTranslations();
  const cell = currentCell(payload);
  if (!cell) {
    const absent = queue(payload).filter((x) => cellState(payload, x) === "absent").length;
    return (
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, width: "100%", maxWidth: 560, alignSelf: "center" }}>
        <Empty icon={CircleCheck} title={t("sessions.allDone")} body={[absent ? t("sessions.absentCount", { count: absent }) : null, t("mobile.allDoneHint")].filter(Boolean).join(" ")} />
        <Button size="lg" icon={Flag} title={t("sessions.checkAndSave")} loading={finishing} onPress={onFinish} />
        <Button variant="secondary" icon={Table2} title={t("mobile.openTable")} onPress={onTable} />
      </ScrollView>
    );
  }
  return <Entry key={`${cell.test}::${cell.athlete}`} cell={cell} {...{ payload, update, tests, athletes, measuredOn, onTable, onSteps }} />;
}

function Entry({ cell, payload, update, tests, athletes, measuredOn, onTable, onSteps }: FieldCtx & { cell: Cell; onSteps?: () => void; onTable: () => void }) {
  const t = useTranslations();
  const { c } = useTheme();
  const cat = useCatalogText();
  const num = useMeasure();
  const warnText = useWarningText();
  const f = useFormatter();
  const insets = useSafeAreaInsets();
  const { width, height } = useWindowDimensions();
  const wide = width >= 700 && width > height * 0.9;
  const compact = height < 760;
  const separator = f.number(1.5).includes(",") ? "," : ".";

  const variables = tests[cell.test]?.variables ?? [];
  const numeric = variables.filter((v) => !textOptions(v));
  const choice = variables.filter((v) => textOptions(v));
  const special = tests[cell.test]?.entry === "swft";
  const values = cellValues(payload, cell);
  const athlete = athletes[cell.athlete];

  const [active, setActive] = useState(() => numeric.find((v) => !values[v]?.trim()) ?? numeric[0] ?? "");
  const [tool, setTool] = useState<"keypad" | "stopwatch">("keypad");
  const [message, setMessage] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<PlausibilityWarning[] | null>(null);
  const [derived, setDerived] = useState<Record<string, unknown>>({});
  const [checking, setChecking] = useState(false);
  const [sheet, setSheet] = useState<"order" | "note" | null>(null);

  const [camera, setCamera] = useState(false);
  const features = useSession().user?.features;
  const spec = special || !features?.camera_measurement ? null : cameraSpec(cell.test, active);
  const methods = cellMethods(payload, cell);

  const setValue = (v: string, value: string) => {
    setMessage(null);
    setWarnings(null);
    update((p) => withValues(p, cell, { ...cellValues(p, cell), [v]: value }));
  };

  // Otomatik (türetilen) değerler: yazmayı bırakınca sunucudan; bağlantı yoksa gösterilmez, kayıt etkilenmez.
  const valuesKey = JSON.stringify(values);
  useEffect(() => {
    const parsed = toApiValues(values, variables);
    if (!parsed) return setDerived({});
    let gone = false;
    const id = setTimeout(() => {
      evaluate(cell.athlete, { test_name: cell.test, measured_on: measuredOn, values: parsed }).then((r) => { if (!gone) setDerived(r.derived ?? {}); }).catch(() => { if (!gone) setDerived({}); });
    }, 600);
    return () => { gone = true; clearTimeout(id); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [valuesKey, measuredOn]);

  const q = queue(payload);
  const index = q.findIndex((x) => x.test === cell.test && x.athlete === cell.athlete);
  const doneHere = payload.athletes.filter((a) => cellState(payload, { test: cell.test, athlete: a })).length;
  const complete = () => { tap("done"); update((p) => advance(p, cell, "done")); };
  const emptyVar = numeric.find((v) => v !== active && !values[v]?.trim());

  async function save() {
    if (numeric.some((v) => Number.isNaN(parseEntry(values[v])))) return setMessage(t("sessions.notANumber"));
    if (!variables.some((v) => values[v]?.trim())) return setMessage(t("sessions.enterOrSkip"));
    setChecking(true);
    try {
      const r = await evaluate(cell.athlete, { test_name: cell.test, measured_on: measuredOn, values: toApiValues(values, variables) ?? {} });
      if (r.warnings.length) {
        tap("warn");
        setWarnings(r.warnings);
        return;
      }
    } catch {
      // Bağlantı yok ya da yavaş: olağandışı değer denetimi gönderimde yapılır; ölçüm durmaz.
    } finally {
      setChecking(false);
    }
    complete();
  }

  const note = payload.notes[cell.athlete]?.[cell.test];
  const hasNote = !!note && (!!note.tags?.length || !!note.text);
  const body = (
    <ScrollView style={styles.flex} contentContainerStyle={[styles.body, compact ? { paddingVertical: 8, gap: 8 } : null]} keyboardShouldPersistTaps="handled">
      <View style={styles.titleRow}>
        <View style={styles.flex}>
          <T size={compact ? "xl" : "3xl"} weight="bold" accessibilityRole="header">{athlete ? fullName(athlete) : "—"}</T>
          <T tone="muted">{t("sessions.progress", { done: doneHere, total: payload.athletes.length })}</T>
        </View>
        <IconButton icon={StickyNote} tone={hasNote ? "primary" : "muted"} label={`${t("sessions.note")}${hasNote ? ` (${t("mobile.noteAdded")})` : ""}`} onPress={() => setSheet("note")} />
        <IconButton icon={ListOrdered} tone="muted" label={t("sessions.orderLabel")} onPress={() => setSheet("order")} />
      </View>
      {special ? <SwftPanel values={values} setValue={setValue} weight={athlete?.weight_kg ?? null} /> : (
        <View style={styles.tiles}>
          {numeric.map((v) => {
            const on = v === active;
            const bad = Number.isNaN(parseEntry(values[v]));
            return (
              <Pressable key={v} accessibilityRole="button" accessibilityLabel={`${cat.name(v)}: ${values[v] || t("mobile.noValue")}`} accessibilityState={{ selected: on }} onPress={() => setActive(v)}
                style={[styles.tile, numeric.length === 1 ? styles.tileOne : null, compact ? styles.tileCompact : null, { backgroundColor: c.surface, borderColor: bad ? c.danger : on ? c.primary : c.borderStrong, borderWidth: on ? 2 : 1, padding: on ? 11 : 12 }]}>
                <T weight={on ? "semibold" : "regular"} tone={on ? "primary" : "muted"}>{cat.name(v)}{methods[v] ? ` (${t("camera.badge")})` : ""}</T>
                <T size={compact ? "2xl" : "4xl"} weight="semibold" tabular maxFontSizeMultiplier={1.1} tone={values[v] ? "text" : "subtle"} style={styles.value}>{values[v] || "–"}</T>
              </Pressable>
            );
          })}
        </View>
      )}
      {spec ? <Button variant="secondary" icon={Camera} title={t("camera.measure")} accessibilityLabel={t("camera.measureFor", { variable: cat.name(active) })} onPress={() => setCamera(true)} /> : null}
      {choice.map((v) => {
        const opts = textOptions(v)!;
        return (
          <View key={v} style={{ gap: 6 }}>
            <T weight="medium">{cat.name(v)}</T>
            <View style={styles.wrap}>{opts.map((o) => <Chip key={o} label={cat.option(v, opts, o)} selected={values[v] === o} onPress={() => setValue(v, values[v] === o ? "" : o)} />)}</View>
          </View>
        );
      })}
      {Object.keys(derived).length ? (
        <View role="status">{Object.entries(derived).map(([k, v]) => <T key={k} tone="muted">{cat.name(k)} ({t("sessions.automatic")}): <T weight="semibold" tabular>{num(v)}</T></T>)}</View>
      ) : null}
    </ScrollView>
  );
  const panel = [wide ? styles.side : styles.dock, { backgroundColor: c.surface, borderColor: c.border, paddingBottom: Math.max(insets.bottom, 12) }];
  // Uyarı tuş takımının YERİNE gelir: altında kalıp gözden kaçmasın.
  const dock = warnings ? (
    <View style={panel}>
      <Banner tone="warning" icon={TriangleAlert}>
        <T weight="semibold">{t("sessions.checkValue")}</T>
        {warnings.map((w, i) => <T key={i}>{warnText(w)}</T>)}
      </Banner>
      <Button size="lg" variant="secondary" title={t("sessions.fix")} onPress={() => setWarnings(null)} />
      <Button size="lg" title={t("sessions.yesSave")} onPress={complete} />
    </View>
  ) : (
    <View style={panel}>
      {numeric.length && !special ? (
        <>
          {compact ? (
            // Küçük telefonda etkin alanın tam adı burada (kutularda ad kısalabilir); araç tek düğmeyle değişir.
            <View style={styles.tools}>
              <T weight="semibold" tone="primary" numberOfLines={2} style={styles.flex}>{cat.name(active)}</T>
              <IconButton icon={tool === "keypad" ? Timer : Grid3x3} tone="primary" label={t(tool === "keypad" ? "mobile.stopwatch" : "mobile.keypadTitle")} onPress={() => setTool(tool === "keypad" ? "stopwatch" : "keypad")} />
            </View>
          ) : (
            <View style={styles.tools} accessibilityRole="radiogroup">
              {(["keypad", "stopwatch"] as const).map((k) => <Chip key={k} role="radio" label={t(`mobile.${k === "keypad" ? "keypadTitle" : "stopwatch"}`)} selected={tool === k} onPress={() => setTool(k)} />)}
            </View>
          )}
          {tool === "keypad"
            ? <Keypad value={values[active] ?? ""} separator={separator} compact={compact} onChange={(v) => setValue(active, v)} />
            : <Stopwatch separator={separator} compact={compact} onUse={(s) => { setValue(active, s); if (emptyVar) setActive(emptyVar); }} />}
        </>
      ) : null}
      {message ? <T weight="medium" tone="danger" role="alert" accessibilityLiveRegion="assertive">{message}</T> : null}
      <View style={styles.secondary}>
        {emptyVar && !special ? <Button size="lg" variant="secondary" title={t("mobile.nextField")} onPress={() => setActive(emptyVar)} style={styles.grow} /> : null}
        <Button size="lg" title={t("sessions.saveNext")} iconEnd={ArrowRight} loading={checking} onPress={() => void save()} style={styles.grow} />
      </View>
      <View style={styles.secondary}>
        <Button variant="ghost" icon={Undo2} title={t("sessions.back")} disabled={index <= 0} onPress={() => update((p) => stepBack(p, cell))} style={styles.grow} />
        <Button variant="ghost" title={t("sessions.skipAbsent")} onPress={() => update((p) => advance(p, cell, "absent"))} style={styles.grow} />
      </View>
    </View>
  );

  return (
    <View style={styles.flex}>
      <View style={[styles.test, { backgroundColor: c.surface }]}>
        {onSteps ? <IconButton icon={Settings2} tone="muted" label={t("sessions.stepsLabel")} onPress={onSteps} style={styles.stepsButton} /> : null}
        <T weight="semibold" numberOfLines={2} style={styles.flex}>{cat.name(cell.test)} <T tone="muted">({t("sessions.testOf", { index: payload.tests.indexOf(cell.test) + 1, total: payload.tests.length })})</T></T>
      </View>
      <View style={[styles.track, { backgroundColor: c.surfaceSunken }]} accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: payload.athletes.length, now: doneHere }}>
        <View style={{ height: 4, backgroundColor: c.primary, width: `${payload.athletes.length ? (100 * doneHere) / payload.athletes.length : 0}%` }} />
      </View>
      <View style={[styles.flex, wide ? styles.columns : null]}>{body}{dock}</View>
      {camera && spec ? (
        <CameraSheet spec={spec} title={`${athlete ? fullName(athlete) : "—"}, ${cat.name(active)}`} onClose={() => setCamera(false)}
          onUse={(r) => {
            setMessage(null);
            setWarnings(null);
            update((p) => withMeasured(p, cell, active, String(r.value).replace(".", separator), r.method));
            setCamera(false);
            tap("done");
            if (emptyVar) setActive(emptyVar);
          }} />
      ) : null}
      <Sheet open={sheet === "note"} title={t("sessions.note")} onClose={() => setSheet(null)} footer={<Button title={t("mobile.done")} onPress={() => setSheet(null)} style={styles.grow} />}>
        <NoteEditor payload={payload} update={update} cell={cell} />
      </Sheet>
      <Sheet open={sheet === "order"} title={t("sessions.orderLabel")} onClose={() => setSheet(null)} list footer={<Button variant="secondary" icon={Table2} title={t("mobile.openTable")} onPress={onTable} style={styles.grow} />}>
        <FlatList
          data={payload.athletes} keyExtractor={(x) => x}
          renderItem={({ item: id }) => {
            const s = cellState(payload, { test: cell.test, athlete: id });
            const now = id === cell.athlete;
            const state = now ? t("sessions.stateNow") : s ? t(`sessions.state.${s}`) : t("sessions.statePending");
            return (
              <Pressable accessibilityRole="button" accessibilityLabel={`${athletes[id] ? fullName(athletes[id]) : "—"}, ${state}`}
                // Sırası gelmeyen sporcuya atlanabilir (sahada sıra bozulur); ölçülmüş olan Tablo'da düzeltilir.
                disabled={!!s} onPress={() => { update((p) => ({ ...p, position: { test: cell.test, athlete_id: id } })); setSheet(null); }}
                style={[styles.orderRow, { backgroundColor: now ? c.primarySoft : "transparent" }]}>
                <Icon of={now ? CircleDot : s === "done" ? CircleCheck : s === "absent" ? CircleMinus : Circle} tone={now ? "onSoft" : s === "done" ? "success" : "muted"} />
                <T size="base" weight={now ? "semibold" : "regular"} tone={now ? "onSoft" : "text"} style={styles.flex}>{athletes[id] ? fullName(athletes[id]) : "—"}</T>
                <T tone={now ? "onSoft" : "muted"}>{state}</T>
              </Pressable>
            );
          }}
        />
      </Sheet>
    </View>
  );
}

function NoteEditor({ payload, update, cell }: { payload: Payload; update: Update; cell: Cell }) {
  const t = useTranslations("sessions");
  const note = payload.notes[cell.athlete]?.[cell.test];
  const tags = (note?.tags ?? []) as NoteTag[];
  const text = note?.text ?? "";
  return (
    <>
      <View style={styles.wrap}>
        {NOTE_TAGS.map((tag) => {
          const on = tags.includes(tag);
          return <Chip key={tag} role="checkbox" label={t(`noteTag.${tag}`)} selected={on} onPress={() => update((p) => withNote(p, cell, { tags: NOTE_TAGS.filter((x) => (x === tag ? !on : tags.includes(x))), text }))} />;
        })}
      </View>
      <Input value={text} maxLength={500} placeholder={t("notePlaceholder")} accessibilityLabel={t("noteText")} multiline onChangeText={(v) => update((p) => withNote(p, cell, { tags, text: v }))} />
    </>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  grow: { flexGrow: 1 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  test: { paddingHorizontal: 16, paddingVertical: 6, minHeight: 40, flexDirection: "row", alignItems: "center" },
  stepsButton: { marginStart: -12, marginVertical: -6 },
  track: { height: 4 },
  columns: { flexDirection: "row" },
  body: { padding: 16, gap: 14 },
  titleRow: { flexDirection: "row", alignItems: "center" },
  tiles: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  tile: { flexGrow: 1, flexBasis: "30%", minWidth: 104, minHeight: 84, borderRadius: 12, justifyContent: "space-between" },
  tileCompact: { minHeight: 64, flexDirection: "column-reverse", justifyContent: "flex-end" },
  tileOne: { flexBasis: "100%" },
  value: { writingDirection: "ltr" },
  dock: { borderTopWidth: 1, paddingHorizontal: 12, paddingTop: 8, gap: 8, width: "100%", maxWidth: 560, alignSelf: "center" },
  side: { borderStartWidth: 1, width: 360, padding: 12, gap: 8, justifyContent: "flex-end" },
  tools: { flexDirection: "row", gap: 8, alignItems: "center" },
  secondary: { flexDirection: "row", gap: 8 },
  orderRow: { minHeight: 52, borderRadius: 8, paddingHorizontal: 12, flexDirection: "row", alignItems: "center", gap: 12 },
});
