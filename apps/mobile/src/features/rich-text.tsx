import { StyleSheet, View } from "react-native";
import { T } from "@/ui/base";

const inline = (s: string) => s.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith("**") && p.endsWith("**") ? <T key={i} weight="semibold">{p.slice(2, -2)}</T> : p));

/** Katalog metni: yalnız **kalın**, boş satırla paragraf, "1." / "-" ile liste (web `RichText` ile aynı kural). */
export function RichText({ text, ltr }: { text: string; ltr?: boolean }) {
  return (
    <View style={styles.gap}>
      {text.split(/\n{2,}/).map((b) => b.trim()).filter(Boolean).map((b, i) => {
        const lines = b.split("\n").map((l) => l.trim()).filter(Boolean);
        const list = lines.every((l) => /^(\d+[.)]|[-•])\s/.test(l));
        if (!list) return <T key={i} style={ltr ? styles.ltr : null}>{inline(lines.join("\n"))}</T>;
        return (
          <View key={i} style={styles.list}>
            {lines.map((l, j) => {
              const [, mark = "", rest = ""] = /^(\d+[.)]|[-•])\s+(.*)$/.exec(l) ?? [];
              return <View key={j} style={styles.item}><T tone="muted" tabular style={styles.mark}>{/\d/.test(mark) ? mark : "•"}</T><T style={styles.flex}>{inline(rest)}</T></View>;
            })}
          </View>
        );
      })}
    </View>
  );
}
const styles = StyleSheet.create({ gap: { gap: 12 }, list: { gap: 6 }, item: { flexDirection: "row", gap: 6 }, mark: { minWidth: 20 }, flex: { flex: 1 }, ltr: { writingDirection: "ltr", textAlign: "left" } });
