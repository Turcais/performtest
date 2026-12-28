import { Tabs } from "expo-router";
import CircleUser from "lucide-react-native/icons/circle-user";
import FileText from "lucide-react-native/icons/file-text";
import Library from "lucide-react-native/icons/library";
import Timer from "lucide-react-native/icons/timer";
import UsersRound from "lucide-react-native/icons/users-round";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useTranslations } from "use-intl";
import { useSession } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { useFont } from "@/ui/base";

/** Personel: Ölçüm · Sporcular · Testler · Hesap. Veli: Raporlar · Testler · Hesap. */
export default function TabsLayout() {
  const { c } = useTheme();
  const font = useFont();
  const insets = useSafeAreaInsets();
  const t = useTranslations("mobile.tab");
  const { clubs } = useSession();
  const staff = clubs.length > 0;
  return (
    <Tabs screenOptions={{
      headerShown: false, sceneStyle: { backgroundColor: c.canvas },
      tabBarActiveTintColor: c.primary, tabBarInactiveTintColor: c.textMuted, tabBarAllowFontScaling: false,
      tabBarStyle: { backgroundColor: c.surface, borderTopColor: c.border, height: 60 + insets.bottom }, tabBarLabelStyle: { fontFamily: font("medium"), fontSize: 14, lineHeight: 18 }, tabBarLabelPosition: "below-icon",
    }}>
      <Tabs.Screen name="index" options={{ title: staff ? t("measure") : t("reports"), tabBarIcon: ({ color }) => (staff ? <Timer color={color} size={24} /> : <FileText color={color} size={24} />) }} />
      <Tabs.Screen name="athletes" options={{ title: t("athletes"), href: staff ? undefined : null, tabBarIcon: ({ color }) => <UsersRound color={color} size={24} /> }} />
      <Tabs.Screen name="tests" options={{ title: t("tests"), tabBarIcon: ({ color }) => <Library color={color} size={24} /> }} />
      <Tabs.Screen name="account" options={{ title: t("account"), tabBarIcon: ({ color }) => <CircleUser color={color} size={24} /> }} />
    </Tabs>
  );
}
