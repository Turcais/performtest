import type { SessionDetail } from "@performetre/api-client";
import { fullName } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import ClipboardList from "lucide-react-native/icons/clipboard-list";
import { useMemo } from "react";
import { useTranslations } from "use-intl";
import { Measures } from "@/features/measures";
import { useCatalogText, useDay } from "@/features/text";
import { api } from "@/lib/api";
import { useRoster } from "@/lib/data";
import { useSession } from "@/lib/session";
import { Card, Empty, Row, Section, T } from "@/ui/base";
import { PageTitle, Screen } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

export default function SessionScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const q = useQuery({ queryKey: ["session", id], queryFn: () => api.sessions.get(id) });
  return <Screen refreshing={q.isRefetching} onRefresh={() => void q.refetch()}><QueryView query={q}>{(d) => <Detail d={d} />}</QueryView></Screen>;
}

function Detail({ d }: { d: SessionDetail }) {
  const t = useTranslations();
  const c = useCatalogText();
  const day = useDay();
  const router = useRouter();
  const { club } = useSession();
  const { byId } = useRoster(club?.id);
  const groups = useMemo(() => {
    const m = new Map<string, typeof d.results>();
    for (const r of d.results) m.set(r.athlete_id, [...(m.get(r.athlete_id) ?? []), r]);
    return [...m].map(([id, rows]) => ({ id, name: byId[id] ? fullName(byId[id]) : "—", rows })).sort((a, b) => a.name.localeCompare(b.name, "tr"));
  }, [byId, d]);
  return (
    <>
      <PageTitle title={d.name} subtitle={[day(d.held_on), d.location, d.administrator].filter(Boolean).join(", ")} />
      <T tone="muted">{t("sessions.detailSummary", { athletes: d.athlete_count, records: d.result_count })}</T>
      {!groups.length ? <Empty icon={ClipboardList} title={t("sessions.noRecords")} /> : groups.map((g) => (
        <Section key={g.id} title={g.name}>
          <Card padded={false}>
            {g.rows.map((r, i) => <Row key={r.id} first={!i} title={c.name(r.test_name)} end={<Measures measures={r.measures} methods={r.methods} />} subtitle={r.notes || null} onPress={() => router.push(`/athlete/${g.id}`)} />)}
          </Card>
        </Section>
      ))}
    </>
  );
}
