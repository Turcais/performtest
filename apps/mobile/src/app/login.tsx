import { ApiError } from "@performetre/api-client";
import { MadeBy } from "@/features/made-by";
import { accents, palette } from "@performetre/tokens";
import CircleAlert from "lucide-react-native/icons/circle-alert";
import Info from "lucide-react-native/icons/info";
import { useRef, useState, type ComponentRef } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View, type TextInput } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useTranslations } from "use-intl";
import { LanguageSelect } from "@/features/language-select";
import { api } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { Banner, Button, Field, Input, T } from "@/ui/base";
import { CentileArt } from "@/ui/centile-art";
import { useErrorText } from "@/ui/layout";
import { LogoMark } from "@/ui/logo";
import { PasswordInput } from "@/ui/password-input";

export default function Login() {
  const { c, brandName } = useTheme();
  const t = useTranslations();
  const { lang, setLang } = useLang();
  const { signIn, expired } = useSession();
  const insets = useSafeAreaInsets();
  const text = useErrorText();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needCode, setNeedCode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const passwordRef = useRef<ComponentRef<typeof TextInput>>(null);

  async function submit() {
    if (busy || !email.trim() || !password) return;
    setBusy(true);
    setError(null);
    try {
      signIn(await api.auth.login(email.trim(), password, "mobile", needCode ? code.trim() : undefined));
      return;
    } catch (e) {
      if (e instanceof ApiError && e.code === "auth.mfa_required") setNeedCode(true);
      else {
        if (e instanceof ApiError && e.code === "auth.mfa_invalid") setCode("");
        if (e instanceof ApiError && e.code === "auth.invalid_credentials") setPassword("");
        setError(text(e));
      }
    }
    setBusy(false);
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: c.canvas }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1 }}>
        <View style={[styles.hero, { backgroundColor: palette.petrol[950], paddingTop: insets.top + 20 }]}>
          <View style={StyleSheet.absoluteFill}><CentileArt /></View>
          <View style={styles.brand}>
            <LogoMark size={36} />
            <T size="lg" weight="semibold" style={{ color: accents.petrol.light.primaryText }}>{brandName}</T>
          </View>
        </View>
        <View style={[styles.form, { paddingBottom: insets.bottom + 24 }]}>
          <View style={{ gap: 4 }}>
            <T size="2xl" weight="bold" accessibilityRole="header">{needCode ? t("mfa.title") : t("auth.pageTitle")}</T>
            <T tone="muted">{needCode ? t("mfa.loginBody") : t("auth.subtitle")}</T>
          </View>
          {error ? <Banner tone="danger" icon={CircleAlert}>{error}</Banner> : expired ? <Banner tone="info" icon={Info}>{t("mobile.sessionExpired")}</Banner> : null}
          {needCode ? (
            <>
              <Field label={t("mfa.code")} hint={t("mfa.codeOrRecoveryHint")}>
                <Input value={code} onChangeText={setCode} autoFocus autoComplete="one-time-code" autoCapitalize="none" ltr accessibilityLabel={t("mfa.code")} returnKeyType="go" onSubmitEditing={() => void submit()} />
              </Field>
              <Button size="lg" title={t("mfa.verify")} loading={busy} disabled={!code.trim()} onPress={() => void submit()} />
              <Button variant="ghost" title={t("mfa.backToLogin")} onPress={() => { setNeedCode(false); setCode(""); setPassword(""); setError(null); }} />
            </>
          ) : (
            <>
              <Field label={t("auth.email")}>
                <Input value={email} onChangeText={setEmail} placeholder={t("auth.emailPlaceholder")} accessibilityLabel={t("auth.email")} keyboardType="email-address" autoCapitalize="none" autoCorrect={false}
                  autoComplete="email" textContentType="username" ltr returnKeyType="next" onSubmitEditing={() => passwordRef.current?.focus()} submitBehavior="submit" />
              </Field>
              <Field label={t("auth.password")} hint={t("auth.forgotHint")}>
                <PasswordInput value={password} onChangeText={setPassword} accessibilityLabel={t("auth.password")} autoComplete="current-password" textContentType="password" returnKeyType="go" onSubmitEditing={() => void submit()} />
              </Field>
              <Button size="lg" title={t("auth.submit")} loading={busy} disabled={!email.trim() || !password} onPress={() => void submit()} />
              <Field label={t("common.language")}><LanguageSelect label={t("common.language")} value={lang} onChange={setLang} /></Field>
            </>
          )}
          <T size="xs" tone="muted">{t("mobile.securityNote")}</T>
          <MadeBy />
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  hero: { height: 236, overflow: "hidden", paddingHorizontal: 20 },
  brand: { flexDirection: "row", alignItems: "center", gap: 10 },
  form: { flex: 1, padding: 20, gap: 20, width: "100%", maxWidth: 480, alignSelf: "center" },
});
