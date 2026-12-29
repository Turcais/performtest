import type { Athlete } from "@performetre/api-client";
import { ageOf, fullName } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import ChevronRight from "lucide-react-native/icons/chevron-right";
import ClipboardList from "lucide-react-native/icons/clipboard-list";
import Pencil from "lucide-react-native/icons/pencil";
import { useMemo, useState } from "react";
import { ScrollView, View } from "react-native";
import { useFormatter, useTranslations } from "use-intl";
import { Measures } from "@/features/measures";
import { Results } from "@/features/results";
import { useCatalogText, useDay, useOptionLabel } from "@/features/text";
import { api } from "@/lib/api";
import { useRoster } from "@/lib/data";
import { queryClient } from "@/lib/query";
import { useSession } from "@/lib/session";
import { Avatar, Badge, Button, Card, Chip, Empty, Icon, Row, T } from "@/ui/base";
import { PageTitle, Screen, useErrorToast, useToast } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";

const TABS = ["results", "measurements", "profile", "reports"] as const;

export default function AthleteScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { club } = useSession();
  // Kulüp listesinde varsa oradan (çevrimdışı da); yoksa tek tek okunur.
  const roster = useRoster(club?.id);
  const single = useQuery({ queryKey: ["athlete", id], queryFn: () => api.athletes.get(id), enabled: !roster.byId[id] && !roster.isLoading });
  const a = roster.byId[id];
  return <Screen>{a ? <Detail a={a} /> : <QueryView query={single}>{(x) => <Detail a={x} />}</QueryView>}</Screen>;
}

function Detail({ a }: { a: Athlete }) {
  const t = useTranslations();
  const router = useRouter();
  const { label } = useOptionLabel();
  const [tab, setTab] = useState<(typeof TABS)[number]>("results");
  const age = ageOf(a);
  const name = { results: t("nav.results"), measurements: t("athletes.measurements"), profile: t("athletes.profile"), reports: t("reports.title") };
  return (
    <>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
        <Avatar name={fullName(a)} />
        <View style={{ flex: 1 }}>
          <PageTitle title={fullName(a)} subtitle={[age != null ? t("sessions.ageShort", { age }) : null, t(`athletes.sexValue.${a.sex as "female"}`), a.sport ? label("sports", a.sport) : null, a.group_name || null].filter(Boolean).join(", ")} />
        </View>
        {a.archived_at ? <Badge>{t("common.archived")}</Badge> : null}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }} accessibilityRole="tablist">
        {TABS.map((k) => <Chip key={k} role="tab" label={name[k]} selected={tab === k} onPress={() => setTab(k)} />)}
      </ScrollView>
      {tab === "results" ? <Results athleteId={a.id} firstName={a.first_name} /> : null}
      {tab === "measurements" ? <Measurements id={a.id} /> : null}
      {tab === "profile" ? <Profile a={a} /> : null}
      {tab === "reports" ? (
        <Card padded={false}>
          {(["parent", "coach"] as const).map((kind, i) => (
            <Row key={kind} first={!i} title={t(`reports.tabs.${kind}`)} subtitle={t(`reports.about.${kind}`)} end={<Icon of={ChevronRight} flip />}
              onPress={() => router.push({ pathname: "/report", params: { kind, id: a.id, name: fullName(a) } })} />
          ))}
        </Card>
      ) : null}
    </>
  );
}

function Measurements({ id }: { id: string }) {
  const t = useTranslations("athletes");
  const c = useCatalogText();
  const day = useDay();
  const q = useQuery({ queryKey: ["athlete-results", id], queryFn: () => api.athletes.results(id) });
  return (
    <QueryView query={q}>
      {(rows) => !rows.length ? <Empty icon={ClipboardList} title={t("noMeasurements")} body={t("noMeasurementsHint")} /> : (
        <Card padded={false}>
          {[...rows].sort((x, y) => y.measured_on.localeCompare(x.measured_on) || x.test_name.localeCompare(y.test_name)).map((r, i) => (
            <Row key={r.id} first={!i} title={c.name(r.test_name)} subtitle={[day(r.measured_on), r.session?.name].filter(Boolean).join("\n")} end={<Measures measures={r.measures} methods={r.methods} />} />
          ))}
        </Card>
      )}
    </QueryView>
  );
}

function Profile({ a }: { a: Athlete }) {
  const t = useTranslations();
  const f = useFormatter();
  const day = useDay();
  const router = useRouter();
  const { label } = useOptionLabel();
  const toast = useToast();
  const onError = useErrorToast();
  const [busy, setBusy] = useState(false);
  const age = ageOf(a);
  const facts = useMemo<[string, string][]>(() => [
    [t("athletes.age"), age != null ? String(age) : "—"], [t("athletes.birthDate"), day(a.birth_date)],
    [t("athletes.height"), a.height_cm != null ? f.number(a.height_cm) : "—"], [t("athletes.weight"), a.weight_kg != null ? f.number(a.weight_kg) : "—"],
    [t("athletes.sport"), a.sport ? label("sports", a.sport) : "—"], [t("athletes.level"), a.level ? label("levels", a.level) : "—"],
    [t("athletes.group"), a.group_name || "—"], [t("athletes.training"), label("training", a.weekly_training)],
  ], [a, age, day, f, label, t]);
  const toggle = async () => {
    setBusy(true);
    try {
      const next = a.archived_at ? await api.athletes.unarchive(a.id) : await api.athletes.archive(a.id);
      await queryClient.invalidateQueries({ queryKey: ["athletes"] });
      toast(t(next.archived_at ? "athletes.archivedToast" : "athletes.unarchivedToast"));
    } catch (e) {
      onError(e);
    }
    setBusy(false);
  };
  return (
    <>
      <Card padded={false}>{facts.map(([k, v], i) => <Row key={k} first={!i} title={v} subtitle={k} />)}</Card>
      {a.anonymized_at ? null : (
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 12 }}>
          <Button icon={Pencil} title={t("common.edit")} onPress={() => router.push({ pathname: "/athlete/edit", params: { id: a.id } })} />
          <Button variant="secondary" title={t(a.archived_at ? "athletes.unarchive" : "athletes.archive")} loading={busy} onPress={() => void toggle()} />
        </View>
      )}
    </>
  );
}
