import * as Haptics from "expo-haptics";
import Delete from "lucide-react-native/icons/delete";
import RotateCcw from "lucide-react-native/icons/rotate-ccw";
import { useEffect, useRef, useState } from "react";
import { Platform, Pressable, StyleSheet, View, type PressableProps } from "react-native";
import { useTranslations } from "use-intl";
import { useTheme } from "@/lib/theme";
import { Button, Icon, IconButton, T } from "@/ui/base";

export function tap(kind: "key" | "done" | "warn" = "key") {
  if (Platform.OS === "web") return;
  if (kind === "key") void Haptics.selectionAsync();
  else void Haptics.notificationAsync(kind === "done" ? Haptics.NotificationFeedbackType.Success : Haptics.NotificationFeedbackType.Warning);
}

const KEYS = [["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"], [",", "0", "del"]];

/**
 * Ölçüm tuş takımı: telefonun klavyesi yerine hep ekranda, eldivenle ve güneşte kullanılabilecek büyüklükte.
 * Rakamların yeri dile göre değişmez (Arapçada da 1-2-3 soldan sağa).
 */
export function Keypad({ value, onChange, separator, compact }: { compact?: boolean; value: string; onChange: (v: string) => void; separator: string }) {
  const t = useTranslations("mobile.keypad");
  const { c } = useTheme();
  const press = (k: string) => {
    tap();
    if (k === "del") return onChange(value.slice(0, -1));
    if (k === ",") return /[.,]/.test(value) ? undefined : onChange((value || "0") + separator);
    if (value.length < 9) onChange(value + k);
  };
  return (
    <View style={styles.pad}>
      {KEYS.map((row, i) => (
        <View key={i} style={styles.row}>
          {row.map((k) => (
            <Pressable key={k} accessibilityRole="button" accessibilityLabel={k === "del" ? t("delete") : k === "," ? t("decimal") : k} onPress={() => press(k)} onLongPress={k === "del" ? () => { tap(); onChange(""); } : undefined}
              style={({ pressed }) => [styles.key, compact ? styles.keyCompact : null, { backgroundColor: pressed ? c.primarySoft : k === "del" || k === "," ? c.surfaceSunken : c.surface, borderColor: c.borderStrong }]}>
              {k === "del" ? <Icon of={Delete} size={24} tone="text" /> : <T size="2xl" weight="medium" tabular maxFontSizeMultiplier={1.1}>{k === "," ? separator : k}</T>}
            </Pressable>
          ))}
        </View>
      ))}
    </View>
  );
}

/**
 * Dokunma ANINDA çalışan düğme (süre ve atış sayımı parmağın kalkmasını beklemez).
 * Ekran okuyucu ve klavye yalnız `onPress` gönderir: o zaman `onPress` ile çalışır, ikisi birden sayılmaz.
 */
export function PressNow({ onDown, ...props }: Omit<PressableProps, "onPress" | "onPressIn" | "onPressOut"> & { onDown: () => void }) {
  const touched = useRef(false);
  return (
    <Pressable accessibilityRole="button" {...props}
      onPressIn={() => { touched.current = true; onDown(); }}
      onPressOut={() => { setTimeout(() => { touched.current = false; }, 60); }}
      onPress={() => { if (!touched.current) onDown(); }} />
  );
}

/** Kronometre: durdurulunca süre (sn, 2 ondalık) seçili değere yazılabilir. Süre gerçek saatten hesaplanır. */
export function Stopwatch({ onUse, separator, compact }: { compact?: boolean; onUse: (seconds: string) => void; separator: string }) {
  const t = useTranslations("sessions");
  const { c } = useTheme();
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const started = useRef(0);
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setElapsed(performance.now() - started.current), 41);
    return () => clearInterval(id);
  }, [running]);
  // Dokunma ANI ölçülür : parmağın kalkması beklenirse süre sistematik uzar.
  const toggle = () => {
    const now = performance.now();
    if (running) setElapsed(now - started.current);
    else started.current = now - elapsed;
    setRunning(!running);
    tap("done");
  };
  const s = elapsed / 1000;
  return (
    <View style={[styles.watch, compact ? styles.watchCompact : null]}>
      <View style={styles.watchTop}>
        <T size="5xl" weight="semibold" tabular role="timer" maxFontSizeMultiplier={1} style={styles.time}>{Math.floor(s / 60)}:{(s % 60).toFixed(2).padStart(5, "0")}</T>
        <IconButton icon={RotateCcw} label={t("reset")} disabled={running || !elapsed} onPress={() => setElapsed(0)} />
      </View>
      <PressNow accessibilityLabel={running ? t("stop") : t("start")} onDown={toggle} style={[styles.start, { backgroundColor: running ? c.danger : c.primary }]}>
        <T size="xl" weight="bold" style={{ color: running ? c.surface : c.primaryText }}>{running ? t("stop") : t("start")}</T>
      </PressNow>
      <Button variant="secondary" title={t("useTime")} disabled={running || !elapsed} onPress={() => onUse(s.toFixed(2).replace(".", separator))} />
    </View>
  );
}

const styles = StyleSheet.create({
  pad: { gap: 6, direction: "ltr" },
  row: { flexDirection: "row", gap: 6 },
  key: { flex: 1, height: 52, borderRadius: 10, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  keyCompact: { height: 44 },
  watchCompact: { height: 194 },
  watch: { gap: 8, height: 226 },
  watchTop: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8 },
  time: { writingDirection: "ltr" },
  start: { flex: 1, minHeight: 72, borderRadius: 14, alignItems: "center", justifyContent: "center" },
});
