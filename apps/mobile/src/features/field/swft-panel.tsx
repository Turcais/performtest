import { dummyWeight, parseEntry, phaseAt, SWFT_DUMMY, SWFT_HR0, SWFT_HR1, SWFT_PERIODS, type SwftPhase } from "@performetre/field";
import Minus from "lucide-react-native/icons/minus";
import Plus from "lucide-react-native/icons/plus";
import TriangleAlert from "lucide-react-native/icons/triangle-alert";
import Weight from "lucide-react-native/icons/weight";
import { useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { useFormatter, useTranslations } from "use-intl";
import { useCatalogText } from "@/features/text";
import { useTheme } from "@/lib/theme";
import { Banner, Button, Field, Icon, IconButton, Input, T } from "@/ui/base";
import { PressNow, tap } from "./keypad";

/** SWFT girişi (web `swft-panel` ile aynı akış): evre zamanlayıcısı, atış sayaçları, manken önerisi, iki nabız. */
export function SwftPanel({ values, setValue, weight }: { values: Record<string, string>; setValue: (v: string, value: string) => void; weight: number | null }) {
  const t = useTranslations();
  const f = useFormatter();
  const cat = useCatalogText();
  const { c } = useTheme();
  const [elapsed, setElapsed] = useState<number | null>(null);
  const started = useRef(0);
  const now = elapsed === null ? null : phaseAt(elapsed);
  const running = !!now;
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setElapsed((performance.now() - started.current) / 1000), 200);
    return () => clearInterval(id);
  }, [running]);
  const phase: SwftPhase | null = now?.phase ?? null;
  const phaseKey = phase ? `${phase.kind}${phase.n}` : elapsed === null ? "" : "end";
  useEffect(() => { if (phaseKey) tap("warn"); }, [phaseKey]); // evre değişince titreşim: ekrana bakmadan anlaşılır
  const label = elapsed === null ? t("swft.phase.ready") : !phase ? t("swft.phase.done") : phase.kind === "work" ? t("swft.phase.work", { n: phase.n }) : t(`swft.phase.${phase.kind}`);
  const suggested = weight ? dummyWeight(weight) : null;
  const add = (v: string, d: 1 | -1) => {
    const n = parseEntry(values[v]);
    tap();
    setValue(v, String(Math.max(0, (n === null || Number.isNaN(n) ? 0 : n) + d)));
  };
  return (
    <View style={{ gap: 14 }}>
      <View style={[styles.timer, { backgroundColor: phase?.kind === "work" ? c.primarySoft : c.surfaceSunken }]}>
        <T size="5xl" weight="bold" tabular role="timer" maxFontSizeMultiplier={1} style={styles.left}>{now ? now.left : elapsed === null ? 30 : 0}</T>
        <View style={styles.flex}><T weight="semibold" role="status" accessibilityLiveRegion="assertive">{label}</T></View>
        <Button variant={running ? "secondary" : "primary"} title={elapsed === null ? t("sessions.start") : t("mobile.resetTimer")}
          onPress={() => { if (elapsed !== null) return setElapsed(null); started.current = performance.now(); setElapsed(0); }} />
      </View>
      <View style={styles.periods}>
        {SWFT_PERIODS.map((v, i) => {
          const on = phase?.kind === "work" && phase.n === i + 1;
          return (
            <View key={v} style={[styles.period, { borderColor: on ? c.primary : c.border, backgroundColor: on ? c.primarySoft : c.surface }]}>
              <T weight="medium" center>{t("swft.period", { n: i + 1 })}</T>
              <T size="4xl" weight="semibold" tabular center maxFontSizeMultiplier={1.1}>{values[v] || "–"}</T>
              <PressNow accessibilityLabel={t("swft.add", { n: i + 1 })} onDown={() => add(v, 1)} style={({ pressed }) => [styles.add, { backgroundColor: pressed ? c.primaryHover : c.primary }]}>
                <Icon of={Plus} size={32} tone="onPrimary" />
              </PressNow>
              <IconButton icon={Minus} label={t("swft.subtract", { n: i + 1 })} onPress={() => add(v, -1)} style={{ alignSelf: "center" }} />
            </View>
          );
        })}
      </View>
      {suggested
        ? <Banner tone="info" icon={Weight} actions={values[SWFT_DUMMY] ? null : <Button variant="secondary" title={t("swft.dummyUse")} onPress={() => setValue(SWFT_DUMMY, String(suggested))} />}>{t("swft.dummy", { weight: f.number(weight!), dummy: suggested })}</Banner>
        : <Banner tone="warning" icon={TriangleAlert}>{t("swft.dummyUnknown")}</Banner>}
      {[SWFT_HR0, SWFT_HR1, SWFT_DUMMY].map((v) => (
        <Field key={v} label={cat.name(v)}><Input value={values[v] ?? ""} onChangeText={(x) => setValue(v, x)} keyboardType="decimal-pad" accessibilityLabel={cat.name(v)} invalid={Number.isNaN(parseEntry(values[v]))} ltr /></Field>
      ))}
      {[...SWFT_PERIODS, SWFT_HR0, SWFT_HR1].every((v) => values[v]?.trim()) ? null : <T tone="muted">{t("swft.partial")}</T>}
    </View>
  );
}
const styles = StyleSheet.create({
  flex: { flex: 1 },
  timer: { flexDirection: "row", alignItems: "center", gap: 12, borderRadius: 12, padding: 12 },
  left: { minWidth: 64, writingDirection: "ltr" },
  periods: { flexDirection: "row", gap: 8 },
  period: { flex: 1, borderWidth: 1, borderRadius: 12, padding: 8, gap: 6 },
  add: { height: 88, borderRadius: 12, alignItems: "center", justifyContent: "center" },
});
