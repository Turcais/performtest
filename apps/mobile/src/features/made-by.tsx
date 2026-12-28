import { Linking, Pressable } from "react-native";
import { useTranslations } from "use-intl";
import { T } from "@/ui/base";

/** Geliştirici imzası: tarayıcıda 2187labs sitesini açar. */
export function MadeBy() {
  const t = useTranslations("common");
  return (
    <Pressable accessibilityRole="link" accessibilityLabel={t("madeBy")} onPress={() => void Linking.openURL("https://web.2187labs.com").catch(() => undefined)}
      style={({ pressed }) => ({ minHeight: 44, justifyContent: "center", alignSelf: "center", paddingHorizontal: 12, opacity: pressed ? 0.6 : 1 })}>
      <T size="xs" tone="muted" center style={{ textDecorationLine: "underline" }}>{t("madeBy")}</T>
    </Pressable>
  );
}
