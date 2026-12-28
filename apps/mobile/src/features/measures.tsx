import { View } from "react-native";
import { useCatalogText, useMeasure } from "@/features/text";
import { T } from "@/ui/base";

/** Kayıtlı değerler: tek değişkende de adı görünür (birim addadır). */
export function Measures({ measures }: { measures: Record<string, unknown> }) {
  const c = useCatalogText();
  const num = useMeasure();
  const rows = Object.entries(measures).filter(([, v]) => v !== null && v !== "");
  return (
    <View style={{ maxWidth: "58%", gap: 2, alignItems: "flex-end" }}>
      {rows.map(([k, v]) => <T key={k} tone="muted">{c.name(k)}: <T weight="semibold" tabular>{num(v)}</T></T>)}
    </View>
  );
}
