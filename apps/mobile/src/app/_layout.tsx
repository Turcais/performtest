import "@/lib/polyfills";
import { PersistQueryClientProvider } from "@tanstack/react-query-persist-client";
import { onlineManager } from "@tanstack/react-query";
import Constants from "expo-constants";
import { useFonts } from "expo-font";
import { DefaultTheme, Stack, ThemeProvider as NavThemeProvider } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import * as SystemUI from "expo-system-ui";
import CloudOff from "lucide-react-native/icons/cloud-off";
import RotateCw from "lucide-react-native/icons/rotate-cw";
import { useEffect, useMemo } from "react";
import { AppState, View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { useTranslations } from "use-intl";
import { syncDrafts } from "@/lib/drafts";
import { LanguageProvider } from "@/lib/i18n";
import { CACHE_MAX_AGE, connectManagers, persister, queryClient, shouldPersist } from "@/lib/query";
import { SessionProvider, useSession } from "@/lib/session";
import { clearReports } from "@/lib/share-pdf";
import { ThemeProvider, useTheme } from "@/lib/theme";
import { Button, Empty, Loading, useFont } from "@/ui/base";
import { ToastProvider } from "@/ui/layout";

void SplashScreen.preventAutoHideAsync().catch(() => undefined);
clearReports();

export default function Root() {
  const [ready, fontError] = useFonts({
    "Inter-Regular": require("@expo-google-fonts/inter/400Regular/Inter_400Regular.ttf"),
    "Inter-Medium": require("@expo-google-fonts/inter/500Medium/Inter_500Medium.ttf"),
    "Inter-SemiBold": require("@expo-google-fonts/inter/600SemiBold/Inter_600SemiBold.ttf"),
    "Inter-Bold": require("@expo-google-fonts/inter/700Bold/Inter_700Bold.ttf"),
    "Plex-Regular": require("@expo-google-fonts/ibm-plex-sans-arabic/400Regular/IBMPlexSansArabic_400Regular.ttf"),
    "Plex-Medium": require("@expo-google-fonts/ibm-plex-sans-arabic/500Medium/IBMPlexSansArabic_500Medium.ttf"),
    "Plex-SemiBold": require("@expo-google-fonts/ibm-plex-sans-arabic/600SemiBold/IBMPlexSansArabic_600SemiBold.ttf"),
    "Plex-Bold": require("@expo-google-fonts/ibm-plex-sans-arabic/700Bold/IBMPlexSansArabic_700Bold.ttf"),
  });
  useEffect(connectManagers, []);
  if (!ready && !fontError) return null;
  return (
    <PersistQueryClientProvider
      client={queryClient}
      persistOptions={{ persister, maxAge: CACHE_MAX_AGE, buster: Constants.expoConfig?.version ?? "", dehydrateOptions: { shouldDehydrateQuery: shouldPersist } }}
    >
      <SafeAreaProvider>
        <ThemeProvider>
          <LanguageProvider>
            <SessionProvider>
              <ToastProvider><Navigator /></ToastProvider>
            </SessionProvider>
          </LanguageProvider>
        </ThemeProvider>
      </SafeAreaProvider>
    </PersistQueryClientProvider>
  );
}

/** Bağlantı dönünce ve uygulama öne gelince gönderilmemiş taslaklar gönderilir. */
function useDraftSync(active: boolean) {
  useEffect(() => {
    if (!active) return;
    const run = () => {
      if (!onlineManager.isOnline()) return;
      void syncDrafts().then(() => queryClient.invalidateQueries({ queryKey: ["drafts"] }));
    };
    run();
    const online = onlineManager.subscribe((on) => { if (on) run(); });
    const app = AppState.addEventListener("change", (s) => { if (s === "active") run(); });
    return () => {
      online();
      app.remove();
    };
  }, [active]);
}

function Navigator() {
  const { c, scheme } = useTheme();
  const font = useFont();
  const t = useTranslations();
  const s = useSession();
  const active = !!s.user && !s.user.must_change_password && !s.user.mfa_setup_required;
  useDraftSync(active);
  useEffect(() => { void SystemUI.setBackgroundColorAsync(c.canvas); }, [c.canvas]);
  useEffect(() => { if (!s.loading) void SplashScreen.hideAsync().catch(() => undefined); }, [s.loading]);
  const nav = useMemo(() => ({
    ...DefaultTheme, dark: scheme === "dark",
    colors: { primary: c.primary, background: c.canvas, card: c.surface, text: c.text, border: c.border, notification: c.accent },
  }), [c, scheme]);

  let body;
  if (s.loading) body = <Loading label={t("common.loading")} />;
  else if (s.unreachable) {
    body = (
      <View style={{ flex: 1, justifyContent: "center" }}>
        <Empty icon={CloudOff} title={t("mobile.needsConnection")} body={t("mobile.firstOpenOffline")}
          action={<>
            <Button icon={RotateCw} title={t("common.retry")} onPress={() => void s.reload()} />
            <Button variant="ghost" title={t("common.signOut")} onPress={() => void s.signOut()} />
          </>} />
      </View>
    );
  } else {
    body = (
      <Stack screenOptions={{
        headerStyle: { backgroundColor: c.surface }, headerTintColor: c.primary, headerShadowVisible: false,
        headerTitleStyle: { fontFamily: font("semibold"), fontSize: 18, color: c.text }, headerBackButtonDisplayMode: "minimal",
        contentStyle: { backgroundColor: c.canvas }, title: "",
      }}>
        <Stack.Protected guard={!s.user}><Stack.Screen name="login" options={{ headerShown: false, animation: "fade" }} /></Stack.Protected>
        <Stack.Protected guard={!!s.user && !active}><Stack.Screen name="account-setup" options={{ headerShown: false }} /></Stack.Protected>
        <Stack.Protected guard={active}>
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="draft/[id]" options={{ title: t("sessions.fieldMode"), gestureEnabled: false }} />
          <Stack.Screen name="session/[id]" options={{ title: t("sessions.detailTitle") }} />
          <Stack.Screen name="athlete/[id]" options={{ title: t("athletes.detailTitle") }} />
          <Stack.Screen name="athlete/edit" options={{ title: t("athletes.newTitle") }} />
          <Stack.Screen name="test" options={{ title: t("catalog.detailTitle") }} />
          <Stack.Screen name="report" options={{ title: t("reports.title") }} />
          <Stack.Screen name="password" options={{ title: t("auth.changeSubmit") }} />
        </Stack.Protected>
      </Stack>
    );
  }
  return (
    <NavThemeProvider value={nav}>
      <StatusBar style={scheme === "dark" ? "light" : "dark"} />
      <View style={{ flex: 1, backgroundColor: c.canvas }}>{body}</View>
    </NavThemeProvider>
  );
}
