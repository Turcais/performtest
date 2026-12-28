import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import Share2 from "lucide-react-native/icons/share-2";
import { useState } from "react";
import { View } from "react-native";
import { useTranslations } from "use-intl";
import { LanguageSelect } from "@/features/language-select";
import { api } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useUser } from "@/lib/session";
import { sharePdf } from "@/lib/share-pdf";
import { useTheme } from "@/lib/theme";
import { Button, Chip, T } from "@/ui/base";
import { HtmlView } from "@/ui/html-view";
import { Footer, useErrorToast } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

type Kind = "parent" | "coach" | "club";

/** Rapor: sunucuda üretilen belge; dil seçilir, PDF olarak paylaşılır. Telefonda saklanmaz. */
export default function Report() {
  const p = useLocalSearchParams<{ kind: Kind; id: string; name: string }>();
  const kind: Kind = p.kind === "coach" || p.kind === "club" ? p.kind : "parent";
  const t = useTranslations("reports");
  const m = useTranslations("mobile");
  const { c } = useTheme();
  const { features } = useUser();
  const { lang: ui } = useLang();
  const [lang, setLang] = useState(ui);
  const [roster, setRoster] = useState(false);
  const [busy, setBusy] = useState(false);
  const onError = useErrorToast();
  const q = useQuery({
    queryKey: ["report", kind, p.id, lang, roster], gcTime: 5 * 60_000,
    queryFn: () => (kind === "club" ? api.reports.club(p.id, roster, lang) : kind === "coach" ? api.reports.coach(p.id, lang) : api.reports.parent(p.id, lang)),
  });
  const share = async () => {
    setBusy(true);
    try {
      const path = kind === "club" ? `/api/v1/clubs/${encodeURIComponent(p.id)}/reports/club?roster=${roster}&` : `/api/v1/athletes/${encodeURIComponent(p.id)}/reports/${kind}?`;
      const safe = `${t(`tabs.${kind}`)} ${p.name ?? ""}`.replace(/[\\/:*?"<>|\s.]+/g, "_").replace(/^_|_$/g, "").slice(0, 80);
      await sharePdf(`${path}lang=${lang}&format=pdf`, `${safe}.pdf`, t(`tabs.${kind}`));
    } catch (e) {
      onError(e);
    }
    setBusy(false);
  };
  return (
    <View style={{ flex: 1, backgroundColor: c.canvas }}>
      <View style={{ padding: 16, gap: 12 }}>
        <T size="lg" weight="semibold" accessibilityRole="header">{t(`tabs.${kind}`)}</T>
        {p.name ? <T tone="muted">{p.name}</T> : null}
        <LanguageSelect label={t("language")} value={lang} onChange={setLang} />
        {kind === "club" ? <View style={{ gap: 4 }}><Chip role="checkbox" label={t("roster")} selected={roster} onPress={() => setRoster(!roster)} /><T size="xs" tone="muted">{t("rosterHint")}</T></View> : null}
      </View>
      <View style={{ flex: 1 }}>
        <QueryView query={q}>{(html) => <HtmlView html={html} title={t("frameTitle", { report: t(`tabs.${kind}`), name: p.name ?? "" })} background={c.surface} />}</QueryView>
      </View>
      {features.server_pdf ? <Footer><Button icon={Share2} title={busy ? t("preparingPdf") : m("sharePdf")} loading={busy} disabled={!q.data} onPress={() => void share()} style={{ flex: 1 }} /></Footer> : null}
    </View>
  );
}
