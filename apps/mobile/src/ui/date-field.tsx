import DateTimePicker from "@react-native-community/datetimepicker";
import CalendarDays from "lucide-react-native/icons/calendar-days";
import X from "lucide-react-native/icons/x";
import { useState } from "react";
import { Platform, Pressable, StyleSheet, View } from "react-native";
import { useTranslations } from "use-intl";
import { useDay } from "@/features/text";
import { useLang } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { Button, Icon, IconButton, T } from "./base";
import { Sheet } from "./layout";

const toIso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** Takvimle tarih (YYYY-AA-GG); gelecekteki gün seçilemez. */
export function DateField({ label, value, onChange, invalid }: { label: string; value: string; onChange: (iso: string) => void; invalid?: boolean }) {
  const { c, scheme } = useTheme();
  const { lang } = useLang();
  const t = useTranslations();
  const day = useDay();
  const [open, setOpen] = useState(false);
  const current = value ? new Date(`${value}T00:00:00`) : new Date();
  const picker = (
    <DateTimePicker
      value={current} mode="date" maximumDate={new Date()} minimumDate={new Date(1920, 0, 1)} locale={lang} themeVariant={scheme} accentColor={c.primary}
      display={Platform.OS === "ios" ? "inline" : "default"}
      onValueChange={(_, d) => { if (Platform.OS !== "ios") setOpen(false); onChange(toIso(d)); }}
      onDismiss={() => setOpen(false)}
    />
  );
  return (
    <View style={styles.row}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${label}: ${value ? day(value) : t("common.notSpecified")}`} onPress={() => setOpen(true)}
        style={({ pressed }) => [styles.box, { borderColor: invalid ? c.danger : c.borderStrong, backgroundColor: pressed ? c.surfaceSunken : c.surface }]}>
        <T size="base" tone={value ? "text" : "subtle"} style={styles.flex}>{value ? day(value) : t("mobile.pickDate")}</T>
        <Icon of={CalendarDays} />
      </Pressable>
      {value ? <IconButton icon={X} label={t("mobile.clearDate")} onPress={() => onChange("")} /> : null}
      {Platform.OS === "ios" ? (
        <Sheet open={open} title={label} onClose={() => setOpen(false)} footer={<Button title={t("common.close")} onPress={() => setOpen(false)} style={styles.flex} />}>{picker}</Sheet>
      ) : open ? picker : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 4 },
  flex: { flex: 1 },
  box: { flex: 1, minHeight: 48, borderWidth: 1, borderRadius: 10, paddingHorizontal: 14, flexDirection: "row", alignItems: "center", gap: 8 },
});
