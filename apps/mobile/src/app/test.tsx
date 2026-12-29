import type { CatalogDetail } from "@performetre/api-client";
import { onlineManager, useQuery } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import Info from "lucide-react-native/icons/info";
import Pause from "lucide-react-native/icons/pause";
import Play from "lucide-react-native/icons/play";
import { useEffect, useState } from "react";
import { AccessibilityInfo, View } from "react-native";
import { useTranslations } from "use-intl";
import { RichText } from "@/features/rich-text";
import { useCatalogText } from "@/features/text";
import { api, API_URL } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { Badge, Banner, Button, Card, Section, T } from "@/ui/base";
import { FigureView } from "@/ui/figure-view";
import { HtmlView } from "@/ui/html-view";
import { PageTitle, Screen } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

export default function TestScreen() {
  const { name = "" } = useLocalSearchParams<{ name: string }>();
  const { locale } = useCatalogText();
  const q = useQuery({ queryKey: ["test-detail", locale, name], queryFn: () => api.catalog.test(name, locale), staleTime: 5 * 60_000 });
  return <Screen><QueryView query={q}>{(d) => <Detail d={d} />}</QueryView></Screen>;
}

function Detail({ d }: { d: CatalogDetail }) {
  const t = useTranslations("catalog");
  const c = useCatalogText();
  return (
    <>
      <PageTitle title={c.name(d.name)} subtitle={c.name(d.battery ?? d.category)} />
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>
        <Badge tone="primary">{t(`card.${d.card}`)}</Badge>
        <Badge tone={d.norm === "norm" ? "success" : d.norm === "sample" ? "info" : "neutral"}>{t(`norm.${d.norm}`)}</Badge>
        {d.age_range ? <Badge>{t("ageRange", { min: d.age_range[0] ?? 0, max: d.age_range[1] ?? 0 })}</Badge> : null}
        {d.component ? <Badge>{t(`component.${d.component}`)}</Badge> : null}
      </View>
      {d.closed ? <Banner tone="info" icon={Info}>{t("closedNotice")}</Banner> : null}
      <Section title={t("visual")}>{d.has_visual ? <Visual name={d.name} note={d.visual_note} /> : <T tone="muted">{d.no_visual_reason || t("noVisual")}</T>}</Section>
      {d.protocol ? <Section title={t("protocol")}><RichText text={d.protocol} /></Section> : null}
      {d.steps ? <Section title={t("steps")}><RichText text={d.steps} /></Section> : null}
      <Section title={t("variables")}>
        <Card>{d.variables.map((v) => <T key={v}>{c.name(v)}</T>)}</Card>
        {!d.bulk_entry ? <T tone="muted">{t("notBulk")}</T> : null}
      </Section>
      {d.source ? <Section title={t("source")}><RichText ltr text={d.source.split("\n").join("\n\n")} /></Section> : null}
    </>
  );
}

/** Görsel sunucuda izin listesiyle temizlenir; renkleri token'dan gelir. Hareket azaltma tercihinde durağan. */
function Visual({ name, note }: { name: string; note?: string | null }) {
  const t = useTranslations("catalog");
  const c = useCatalogText();
  const { visual, c: color, scheme } = useTheme();
  const { lang } = useLang();
  const q = useQuery({ queryKey: ["test-visual", c.locale, name], queryFn: () => api.catalog.visual(name, c.locale), staleTime: 5 * 60_000 });
  const [reduced, setReduced] = useState(false);
  const [paused, setPaused] = useState(false);
  const [ended, setEnded] = useState(false);
  const [run, setRun] = useState(0);
  const [solid, setSolid] = useState(() => onlineManager.isOnline());   // üç boyutlu gösterim bağlantı ister
  useEffect(() => {
    void AccessibilityInfo.isReduceMotionEnabled().then(setReduced);
    const s = AccessibilityInfo.addEventListener("reduceMotionChanged", setReduced);
    return () => s.remove();
  }, []);
  return (
    <QueryView query={q}>
      {(v) => {
        const svg = v.animated && !reduced && !paused ? v.animated : v.static || v.animated || "";
        const [, , w = 4, h = 3] = (/viewBox="([^"]+)"/.exec(svg)?.[1] ?? "0 0 4 3").trim().split(/[\s,]+/).map(Number);
        const vars = Object.entries(visual).map(([k, x]) => `--tg-${k}:${x}`).join(";");
        const html = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><style>:root{${vars}}body{margin:0;background:var(--tg-yuzey);font-family:sans-serif}svg{display:block;width:100%;height:auto}</style>${svg}`;
        const stage = solid ? v.stage : null;
        const stopped = paused || ended;
        const toggle = () => {
          if (!stopped) { setPaused(true); return; }
          setPaused(false);
          setEnded(false);
          setRun(run + 1);
        };
        return (
          <View style={{ gap: 12 }}>
            <View style={{ aspectRatio: w / h || 4 / 3, borderWidth: 1, borderColor: color.border, borderRadius: 12, overflow: "hidden" }}>
              <HtmlView key={run} html={html} title={t("visualAlt", { name: c.name(name) })} background={visual.yuzey ?? color.surface} />
              {stage ? (
                <FigureView url={`${API_URL}/${lang}/figure?theme=${scheme === "dark" ? "dark" : "light"}`} origin={API_URL} title={t("visualAlt", { name: c.name(name) })}
                  stage={stage} animated={!reduced && !paused} run={run} onEnd={() => setEnded(true)} onFail={() => setSolid(false)} />
              ) : null}
            </View>
            {v.animated && v.static && !reduced ? <Button variant="secondary" icon={stopped ? Play : Pause} title={t(stopped ? "play" : "pause")} onPress={toggle} style={{ alignSelf: "flex-start" }} /> : null}
            {note || v.note ? <T tone="muted">{note || v.note}</T> : null}
          </View>
        );
      }}
    </QueryView>
  );
}
