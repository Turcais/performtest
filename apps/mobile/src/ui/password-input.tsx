import Eye from "lucide-react-native/icons/eye";
import EyeOff from "lucide-react-native/icons/eye-off";
import { useState } from "react";
import { StyleSheet, View, type TextInputProps } from "react-native";
import { useTranslations } from "use-intl";
import { IconButton, Input } from "./base";

export function PasswordInput(props: TextInputProps & { invalid?: boolean }) {
  const t = useTranslations("auth");
  const [shown, setShown] = useState(false);
  return (
    <View>
      <Input secureTextEntry={!shown} autoCapitalize="none" autoCorrect={false} spellCheck={false} {...props} style={styles.input} />
      <IconButton icon={shown ? EyeOff : Eye} tone="muted" label={t(shown ? "hidePassword" : "showPassword")} onPress={() => setShown(!shown)} style={styles.eye} />
    </View>
  );
}
const styles = StyleSheet.create({ input: { paddingEnd: 52 }, eye: { position: "absolute", end: 0, top: 0 } });
