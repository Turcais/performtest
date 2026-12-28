import type { DraftSummary } from "@performetre/api-client";
import { valueCount } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import ChevronRight from "lucide-react-native/icons/chevron-right";
import CloudOff from "lucide-react-native/icons/cloud-off";
import CloudUpload from "lucide-react-native/icons/cloud-upload";
import Plus from "lucide-react-native/icons/plus";
import Trash2 from "lucide-react-native/icons/trash-2";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { View } from "react-native";
import { useTranslations } from "use-intl";
import { useDay, useWhen } from "@/features/text";
import { api } from "@/lib/api";
import { useCatalogTests, useRoster } from "@/lib/data";
import { dropClosed, localDrafts, removeLocal, startDraft, subscribeDrafts, syncDrafts, type LocalDraft } from "@/lib/drafts";
import { useOnline } from "@/lib/online";
import { queryClient } from "@/lib/query";
import type { WorkClub } from "@/lib/session";
import { useSession } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { Badge, Banner, Button, Card, Icon, IconButton, Row, Section, T } from "@/ui/base";
import { PageTitle, Screen, Select, Sheet, useErrorToast, useToast } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

type Item = { key: string; id: string | null; name: string; tests: number; athletes: number; values: number; at: string; unsent: boolean };

/** Sunucudaki açık taslaklar + bu telefondaki gönderilmemişler; aynı taslak bir kez, daha yeni (yerel) hâliyle. */
function mergeDrafts(server: DraftSummary[], local: LocalDraft[]): Item[] {
  const fromLocal = local.filter((d) => d.backup.dirty).map<Item>((d) => ({
    key: d.key, id: d.backup.id, name: d.backup.payload.info.name, tests: d.backup.payload.tests.length, athletes: d.backup.payload.athletes.length,
    values: valueCount(d.backup.payload), at: d.backup.at, unsent: true,
  }));
  const seen = new Map(fromLocal.filter((d) => d.id).map((d) => [d.id, d]));
  for (const s of server) {
    const mine = seen.get(s.id);
    if (mine) mine.name ||= s.name;
    else fromLocal.push({ key: s.id, id: s.id, name: s.name, tests: s.tests, athletes: s.athletes, values: s.values, at: s.updated_at, unsent: false });
  }
  return fromLocal.sort((a, b) => b.at.localeCompare(a.at));
}

/** Ana sekme: yeni ölçüm, yarım kalan ölçümler, kaydedilmiş oturumlar. */
export function MeasureHome({ club }: { club: WorkClub }) {
  const t = useTranslations();
  const { c } = useTheme();
  const router = useRouter();
  const day = useDay();
  const when = useWhen();
  const toast = useToast();
  const onError = useErrorToast();
  const online = useOnline();
  const { clubs, setClubId } = useSession();
  // Sahada bağlantı olmayabilir: sporcu listesi ve katalog bu ekran açılınca telefona alınır.
  const roster = useRoster(club.id);
  const catalog = useCatalogTests();
  const drafts = useQuery({ queryKey: ["drafts", club.id], queryFn: () => api.sessions.drafts(club.id) });
  const sessions = useQuery({ queryKey: ["sessions", club.id], queryFn: () => api.sessions.list(club.id) });
  const local = useSyncExternalStore(subscribeDrafts, localDrafts);
  const items = useMemo(() => mergeDrafts(drafts.data ?? [], local.filter((d) => d.clubId === club.id)), [club.id, drafts.data, local]);
  const unsent = items.filter((d) => d.unsent).length;
  const [removing, setRemoving] = useState<Item | null>(null);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [shown, setShown] = useState(10);

  useEffect(() => {
    if (drafts.data && !drafts.isFetching) dropClosed(club.id, new Set(drafts.data.map((d) => d.id)));
  }, [club.id, drafts.data, drafts.isFetching]);

  const reload = async () => {
    setRefreshing(true);
    await syncDrafts();
    await Promise.all([drafts.refetch(), sessions.refetch(), roster.refetch()]);
    setRefreshing(false);
  };
  const remove = async (d: Item) => {
    setBusy(true);
    try {
      if (d.id) await api.sessions.deleteDraft(d.id);
      removeLocal(d.key);
      toast(t("sessions.draftDeleted"));
    } catch (e) {
      onError(e);
    }
    await queryClient.invalidateQueries({ queryKey: ["drafts", club.id] });
    setBusy(false);
    setRemoving(null);
  };

  return (
    <Screen top refreshing={refreshing} onRefresh={() => void reload()}>
      <PageTitle title={t("mobile.tab.measure")} subtitle={clubs.length > 1 ? null : club.name} />
      {clubs.length > 1 ? <Select label={t("workspace.label")} value={club.id} onChange={setClubId} options={clubs.map((x) => ({ value: x.id, label: x.name }))} /> : null}
      {!online ? <Banner tone="warning" icon={CloudOff}>{t("mobile.offline")}</Banner> : null}
      {online && unsent ? (
        <Banner tone="info" icon={CloudUpload} actions={<Button variant="secondary" title={t("mobile.sendNow")} loading={refreshing} onPress={() => void reload()} />}>
          {t("mobile.unsentCount", { count: unsent })}
        </Banner>
      ) : null}
      <Button size="lg" icon={Plus} title={t("sessions.new")} disabled={!roster.data || !catalog.data} onPress={() => router.push(`/draft/${startDraft(club.id)}`)} />

      {items.length ? (
        <Section title={t("sessions.openDrafts")}>
          <Card padded={false}>
            {items.map((d, i) => (
              <View key={d.key} style={{ flexDirection: "row", alignItems: "center", borderTopWidth: i ? 1 : 0, borderTopColor: c.border }}>
                <View style={{ flex: 1 }}>
                  <Row first title={d.name || t("sessions.untitled")} onPress={() => router.push(`/draft/${d.key}`)}
                    subtitle={`${t("sessions.draftSummary", { tests: d.tests, athletes: d.athletes, values: d.values })}\n${t("sessions.lastSaved", { when: when(d.at) })}`}
                    end={null} />
                  {d.unsent ? <View style={{ alignItems: "flex-start", paddingHorizontal: 16, paddingBottom: 12 }}><Badge tone="warning" icon={CloudOff}>{t("mobile.unsent")}</Badge></View> : null}
                </View>
                <IconButton icon={Trash2} tone="muted" label={`${t("sessions.deleteDraft")}: ${d.name || t("sessions.untitled")}`} onPress={() => setRemoving(d)} />
              </View>
            ))}
          </Card>
        </Section>
      ) : null}

      <Section title={t("sessions.saved")}>
        <QueryView query={sessions}>
          {(rows) => !rows.length ? (
            <Card><T weight="semibold">{t("sessions.empty")}</T><T tone="muted">{t("sessions.emptyHint")}</T></Card>
          ) : (
            <Card padded={false}>
              {rows.slice(0, shown).map((s, i) => (
                <Row key={s.id} first={!i} title={s.name} subtitle={`${day(s.held_on)}\n${t("sessions.detailSummary", { athletes: s.athlete_count, records: s.result_count })}`}
                  end={<Icon of={ChevronRight} flip />} onPress={() => router.push(`/session/${s.id}`)} />
              ))}
              {rows.length > shown ? <Button variant="ghost" title={t("common.loadMore")} onPress={() => setShown(shown + 30)} /> : null}
            </Card>
          )}
        </QueryView>
      </Section>

      <Sheet open={!!removing} title={t("sessions.deleteDraftTitle")} onClose={() => setRemoving(null)}
        footer={<>
          <Button variant="secondary" title={t("common.cancel")} onPress={() => setRemoving(null)} style={{ flex: 1 }} />
          <Button variant="danger" title={t("sessions.deleteDraft")} loading={busy} onPress={() => removing && void remove(removing)} style={{ flex: 1 }} />
        </>}>
        <T>{t("sessions.deleteDraftBody")}</T>
      </Sheet>
    </Screen>
  );
}
