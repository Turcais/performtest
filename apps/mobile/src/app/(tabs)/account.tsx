import { useQuery } from "@tanstack/react-query";
import { MadeBy } from "@/features/made-by";
import Constants from "expo-constants";
import { useRouter } from "expo-router";
import ChevronRight from "lucide-react-native/icons/chevron-right";
import LogOut from "lucide-react-native/icons/log-out";
import TriangleAlert from "lucide-react-native/icons/triangle-alert";
import { useState } from "react";
import { View } from "react-native";
import { useTranslations } from "use-intl";
import { LanguageSelect } from "@/features/language-select";
import { useWhen } from "@/features/text";
import { api } from "@/lib/api";
import { unsentDrafts } from "@/lib/drafts";
import { useLang } from "@/lib/i18n";
import { useOnline } from "@/lib/online";
import { useSession, useUser } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { Badge, Banner, Button, Card, Chip, Field, Icon, Row, Section, T } from "@/ui/base";
import { PageTitle, Screen, Select, Sheet, useErrorToast, useToast } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

export default function Account() {
  const t = useTranslations();
  const user = useUser();
  const { clubs, club, setClubId, signOut } = useSession();
  const { lang, setLang } = useLang();
  const { choice, setChoice } = useTheme();
  const online = useOnline();
  const router = useRouter();
  const [leaving, setLeaving] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const leave = async () => { setBusy(true); await signOut(); };
  return (
    <Screen top>
      <PageTitle title={t("mobile.tab.account")} />
      <Card>
        <T size="lg" weight="semibold">{user.full_name}</T>
        <T tone="muted">{user.email}</T>
        {user.is_superadmin ? <Badge tone="primary">{t("roles.superadmin")}</Badge> : null}
        {user.memberships.map((m, i) => <T key={i}>{m.club.name} — {t(`roles.${m.role}`)}</T>)}
      </Card>
      {clubs.length > 1 && club ? <Field label={t("workspace.label")}><Select label={t("workspace.label")} value={club.id} onChange={setClubId} options={clubs.map((x) => ({ value: x.id, label: x.name }))} /></Field> : null}
      {club ? (
        <Card padded={false}>
          <Row first title={t("reports.tabs.club")} subtitle={club.name} end={<Icon of={ChevronRight} flip />} onPress={() => router.push({ pathname: "/report", params: { kind: "club", id: club.id, name: club.name } })} />
        </Card>
      ) : null}
      <Section title={t("common.settings")}>
        <Field label={t("common.language")}>
          <LanguageSelect label={t("common.language")} value={lang} onChange={(l) => {
            // Rapor ve e-posta dili için hesaptaki tercih de güncellenir; bağlantı yoksa yalnız telefonda değişir.
            if (online) void api.auth.updateMe({ preferred_locale: l }).catch(() => undefined).finally(() => setLang(l));
            else setLang(l);
          }} />
        </Field>
        <Field label={t("common.theme")}>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }} accessibilityRole="radiogroup">
            {([["light", "themeLight"], ["dark", "themeDark"], ["system", "themeSystem"]] as const).map(([k, l]) => <Chip key={k} role="radio" label={t(`common.${l}`)} selected={choice === k} onPress={() => setChoice(k)} />)}
          </View>
        </Field>
      </Section>
      <Section title={t("settings.sessions")}>
        <T tone="muted">{t("settings.sessionsHint")}</T>
        <Sessions />
      </Section>
      <Card padded={false}><Row first title={t("auth.changeSubmit")} end={<Icon of={ChevronRight} flip />} onPress={() => router.push("/password")} /></Card>
      <Button variant="secondary" icon={LogOut} title={t("common.signOut")} onPress={() => setLeaving(unsentDrafts().length)} />
      <T size="xs" tone="muted" center>{t("mobile.version", { version: Constants.expoConfig?.version ?? "" })}</T>
      <MadeBy />
      <Sheet open={leaving !== null} title={t("mobile.signOutTitle")} onClose={() => setLeaving(null)}
        footer={<>
          <Button variant="secondary" title={t("common.cancel")} onPress={() => setLeaving(null)} style={{ flex: 1 }} />
          <Button variant="danger" title={leaving ? t("mobile.signOutAnyway") : t("common.signOut")} loading={busy} onPress={() => void leave()} style={{ flex: 1 }} />
        </>}>
        {leaving ? <Banner tone="danger" icon={TriangleAlert}>{t("mobile.signOutUnsent", { count: leaving })}</Banner> : null}
        <T>{t("mobile.signOutBody")}</T>
      </Sheet>
    </Screen>
  );
}

function Sessions() {
  const t = useTranslations();
  const when = useWhen();
  const toast = useToast();
  const onError = useErrorToast();
  const q = useQuery({ queryKey: ["my-sessions"], queryFn: api.auth.sessions });
  const [all, setAll] = useState(false);
  const revoke = async (id: string) => {
    try {
      await api.auth.revokeSession(id);
      toast(t("settings.revoked"));
    } catch (e) {
      onError(e);
    }
    void q.refetch();
  };
  return (
    <QueryView query={q}>
      {(rows) => (
        <Card padded={false}>
          {(all ? rows : rows.slice(0, 4)).map((s, i) => (
            <Row key={s.id} first={!i} title={t(s.client === "mobile" ? "settings.mobile" : "settings.web")} subtitle={t("settings.lastActive", { time: when(s.last_seen_at) })}
              end={s.current ? <Badge tone="primary">{t("settings.thisDevice")}</Badge> : <Button variant="ghost" title={t("settings.revoke")} onPress={() => void revoke(s.id)} />} />
          ))}
          {!all && rows.length > 4 ? <Button variant="ghost" title={`${t("common.loadMore")} (${rows.length - 4})`} onPress={() => setAll(true)} /> : null}
        </Card>
      )}
    </QueryView>
  );
}
