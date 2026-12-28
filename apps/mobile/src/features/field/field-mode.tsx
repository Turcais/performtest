import { ApiError, type DraftCheck } from "@performetre/api-client";
import { todayIso, valueCount, fullName, type DraftEngine, type Payload, type SyncStatus } from "@performetre/field";
import { useQuery } from "@tanstack/react-query";
import { useKeepAwake } from "expo-keep-awake";
import { Stack, useRouter } from "expo-router";
import ArrowRight from "lucide-react-native/icons/arrow-right";
import CircleAlert from "lucide-react-native/icons/circle-alert";
import CircleCheck from "lucide-react-native/icons/circle-check";
import CloudOff from "lucide-react-native/icons/cloud-off";
import CloudUpload from "lucide-react-native/icons/cloud-upload";
import Flag from "lucide-react-native/icons/flag";
import FlaskConical from "lucide-react-native/icons/flask-conical";
import Info from "lucide-react-native/icons/info";
import RefreshCw from "lucide-react-native/icons/refresh-cw";
import TriangleAlert from "lucide-react-native/icons/triangle-alert";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ComponentRef } from "react";
import { ScrollView, StyleSheet, useWindowDimensions, View } from "react-native";
import { useTranslations } from "use-intl";
import { useCatalogText, useDay, useWarningText, useWhen } from "@/features/text";
import { api } from "@/lib/api";
import { useCatalogTests, useRoster } from "@/lib/data";
import { removeLocal } from "@/lib/drafts";
import { useOnline } from "@/lib/online";
import { queryClient } from "@/lib/query";
import { useTheme } from "@/lib/theme";
import { Banner, Button, Chip, Icon, T, type Tone } from "@/ui/base";
import { Footer, Sheet, useErrorToast, useToast } from "@/ui/layout";
import { QueryView } from "@/ui/query-view";
import { NextMode } from "./next-mode";
import { AthletesStep, InfoStep, TestsStep } from "./setup-steps";
import { TableMode } from "./table-mode";

type Step = "tests" | "athletes" | "info" | "values";
const STEPS: Step[] = ["tests", "athletes", "info", "values"];

function SyncBadge({ status }: { status: SyncStatus }) {
  const t = useTranslations("mobile.sync");
  const [icon, tone] = ({
    saved: [CircleCheck, "success"], submitted: [CircleCheck, "success"], dirty: [CloudUpload, "muted"], saving: [CloudUpload, "muted"],
    offline: [CloudOff, "warning"], conflict: [TriangleAlert, "danger"],
  } as const)[status] as [typeof CircleCheck, Tone];
  return (
    <View style={styles.badge} role="status" accessibilityLiveRegion="polite">
      <Icon of={icon} size={18} tone={tone} /><T size="xs" weight="medium" tone={tone}>{t(status)}</T>
    </View>
  );
}

/** Saha modu: Testler → Sporcular → Oturum bilgisi → Değerler. Her değişiklik önce telefona yazılır. */
export function FieldMode({ engine, draftKey, clubId }: { engine: DraftEngine; draftKey: string; clubId: string }) {
  useKeepAwake(undefined, { suppressDeactivateWarnings: true }); // ölçüm sırasında ekran kapanmasın
  const t = useTranslations();
  const { c } = useTheme();
  const cat = useCatalogText();
  const day = useDay();
  const when = useWhen();
  const router = useRouter();
  const toast = useToast();
  const onError = useErrorToast();
  const warnText = useWarningText();
  const online = useOnline();
  const sync = useSyncExternalStore(engine.subscribe, engine.getSnapshot);
  const { payload } = sync;
  const update = useCallback((fn: (p: Payload) => Payload) => engine.update(fn), [engine]);
  const catalog = useCatalogTests();
  const roster = useRoster(clubId);
  const study = useQuery({ queryKey: ["study", payload.study?.id], queryFn: () => api.studies.get(payload.study!.id), enabled: !!payload.study }).data;

  const [step, setStep] = useState<Step>(() => (!payload.tests.length ? "tests" : !payload.athletes.length ? "athletes" : "values"));
  const [mode, setMode] = useState<"next" | "table">("next");
  const [check, setCheck] = useState<DraftCheck | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (online) engine.retry(); }, [engine, online]);

  // Dar ekranda etkin adım çubuğun ortasına kayar; yarım görünmez.
  const { width: screen, height: tall } = useWindowDimensions();
  // Küçük telefonda ölçüm sırasında adım çubuğu gizlenir; test adının yanındaki düğme açar.
  const [stepsOpen, setStepsOpen] = useState(false);
  const hideSteps = tall < 760 && step === "values" && mode === "next";
  const stepScroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const stepX = useRef<Partial<Record<Step, [number, number]>>>({});
  const showStep = (s: Step) => {
    const [x, w] = stepX.current[s] ?? [0, 0];
    stepScroll.current?.scrollTo({ x: Math.max(0, x + w / 2 - screen / 2), animated: true });
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => showStep(step), [step, screen]);

  const names = useMemo(() => Object.fromEntries(roster.list.map((a) => [a.id, fullName(a)])), [roster.list]);
  const measuredOn = payload.info.held_on || todayIso();
  const canGo = (s: Step) => s === "tests" || (payload.tests.length > 0 && (s === "athletes" || payload.athletes.length > 0));
  const title = study && payload.study ? `${study.name} · ${payload.study.time}` : payload.info.name || t("sessions.untitled");
  const next = STEPS[STEPS.indexOf(step) + 1];

  async function openCheck() {
    setBusy(true);
    try {
      if (await engine.flush()) setCheck(await api.sessions.check(engine.getSnapshot().id!));
      else toast(t(engine.getSnapshot().status === "conflict" ? "errors.sessions_draft_conflict" : "mobile.checkOffline"), "danger");
    } catch (e) {
      onError(e);
    }
    setBusy(false);
  }
  async function submit() {
    if (!check || !sync.id) return;
    setBusy(true);
    try {
      const r = await api.sessions.submit(sync.id, engine.currentVersion(), check.warnings.length > 0);
      engine.markSubmitted();
      removeLocal(draftKey);
      for (const k of ["sessions", "drafts", "athlete-results", "results-overview"]) void queryClient.invalidateQueries({ queryKey: [k] });
      toast(t("sessions.submitted", { records: r.records, name: r.session_name }));
      setCheck(null);
      router.replace(`/session/${r.session_id}`);
      return;
    } catch (e) {
      if (e instanceof ApiError && (e.code === "sessions.invalid_values" || e.code === "sessions.confirm_warnings")) setCheck(await api.sessions.check(sync.id).catch(() => check));
      onError(e);
    }
    setBusy(false);
  }

  const ctx = { payload, update, tests: catalog.byName, athletes: roster.byId, measuredOn };
  return (
    <View style={[styles.flex, { backgroundColor: c.canvas }]}>
      <Stack.Screen options={{ title, headerRight: () => <SyncBadge status={sync.status} /> }} />
      {hideSteps && !stepsOpen ? null : <View style={[styles.steps, { backgroundColor: c.surface, borderBottomColor: c.border }]}>
        <ScrollView ref={stepScroll} horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.stepList} accessibilityRole="tablist" accessibilityLabel={t("sessions.stepsLabel")}>
          {STEPS.map((s) => (
            <View key={s} onLayout={(e) => { const { x, width: w } = e.nativeEvent.layout; stepX.current[s] = [x, w]; if (s === step) showStep(s); }}>
              <Chip role="tab" label={t(`sessions.step.${s}`)} selected={s === step} disabled={!canGo(s)} onPress={() => setStep(s)} />
            </View>
          ))}
        </ScrollView>
      </View>}

      {sync.conflict || sync.restorable || sync.error || (study && payload.study && step === "info") ? (
        <View style={styles.banners}>
          {sync.conflict ? (
            <Banner tone="danger" icon={TriangleAlert} actions={<>
              <Button variant="secondary" icon={RefreshCw} title={t("sessions.sync.keepServer")} onPress={() => engine.resolveConflict("server")} />
              <Button title={t("sessions.sync.keepMine")} onPress={() => engine.resolveConflict("mine")} />
            </>}>{t("sessions.sync.conflictBanner")}</Banner>
          ) : null}
          {sync.restorable ? (
            <Banner tone="info" icon={RefreshCw} actions={<>
              <Button variant="secondary" title={t("sessions.sync.discardLocal")} onPress={() => engine.restore(false)} />
              <Button title={t("sessions.sync.restoreLocal")} onPress={() => engine.restore(true)} />
            </>}>{t("sessions.sync.restoreBanner", { when: when(sync.restorable.at) })}</Banner>
          ) : null}
          {sync.error ? <Banner tone="danger" icon={CircleAlert}>{t.has(`errors.${sync.error.replace(".", "_")}` as "errors.common_generic") ? t(`errors.${sync.error.replace(".", "_")}` as "errors.common_generic") : t("errors.common_generic")}</Banner> : null}
          {study && payload.study && step === "info" ? <Banner tone="info" icon={FlaskConical}>{t("sessions.studyBanner", { study: study.name, time: payload.study.time })}</Banner> : null}
        </View>
      ) : null}

      <View style={styles.flex}>
        {step === "tests" ? <QueryView query={catalog}>{() => <TestsStep payload={payload} update={update} tests={catalog.list} byName={catalog.byName} />}</QueryView> : null}
        {step === "athletes" ? <QueryView query={roster}>{() => <AthletesStep payload={payload} update={update} athletes={roster.list} study={study} />}</QueryView> : null}
        {step === "info" ? <InfoStep payload={payload} update={update} /> : null}
        {step === "values" ? (
          <QueryView query={catalog}>
            {() => mode === "next"
              ? <NextMode {...ctx} onSteps={hideSteps ? () => setStepsOpen(!stepsOpen) : undefined} onTable={() => setMode("table")} onFinish={() => void openCheck()} finishing={busy} />
              : <TableMode {...ctx} onNext={() => setMode("next")} />}
          </QueryView>
        ) : null}
      </View>

      {step !== "values" && next ? (
        <Footer><Button size="lg" iconEnd={ArrowRight} title={t("mobile.continueTo", { step: t(`sessions.step.${next}`) })} disabled={!canGo(next)} onPress={() => setStep(next)} style={styles.flex} /></Footer>
      ) : mode === "table" ? (
        <Footer><Button size="lg" icon={Flag} title={t("sessions.checkAndSave")} loading={busy} disabled={!valueCount(payload)} onPress={() => void openCheck()} style={styles.flex} /></Footer>
      ) : null}

      <Sheet open={!!check} title={t("sessions.confirmTitle")} onClose={() => setCheck(null)}
        footer={check ? <>
          <Button variant="secondary" title={t("sessions.keepEditing")} onPress={() => setCheck(null)} style={styles.grow} />
          <Button title={check.warnings.length ? t("sessions.saveWithWarnings") : t("sessions.saveSession")} loading={busy} disabled={!!check.problems.length || !check.records} onPress={() => void submit()} style={styles.grow} />
        </> : null}>
        {check ? <>
          <View style={{ gap: 2 }}>
            <T size="base" weight="semibold">{check.session_name}</T>
            <T tone="muted">{day(check.held_on)}</T>
            <T tone="muted">{t("sessions.detailSummary", { athletes: check.athletes, records: check.records })}</T>
          </View>
          {check.joins ? (
            <Banner tone="info" icon={Info}>
              <T>{t("sessions.joins", { date: day(check.joins.held_on) })}</T>
              {check.joins.already_recorded ? <T>{t("sessions.joinsRepeated", { count: check.joins.already_recorded })}</T> : null}
            </Banner>
          ) : null}
          {check.problems.length ? (
            <Banner tone="danger" icon={CircleAlert}>
              <T weight="semibold">{t("sessions.problemsTitle")}</T>
              {check.problems.map((p, i) => <T key={i}>{[p.athlete_id ? names[p.athlete_id] : null, p.test && cat.name(p.test), p.variable && cat.name(p.variable)].filter(Boolean).join(", ") || study?.name || t("sessions.studyGroup")}: {t(`sessions.problem.${p.code as "not_a_number"}`)}</T>)}
            </Banner>
          ) : null}
          {check.warnings.length ? (
            <Banner tone="warning" icon={TriangleAlert}>
              <T weight="semibold">{t("sessions.warningsTitle", { count: check.warnings.length })}</T>
              {check.warnings.map((w, i) => <T key={i}>{warnText(w, names[w.athlete_id])}</T>)}
            </Banner>
          ) : null}
          {check.derived_notes.length ? <View><T weight="medium">{t("sessions.derivedNotes")}</T>{check.derived_notes.map((n, i) => <T key={i} tone="muted">{names[n.athlete_id]}, {cat.name(n.test)}: {n.text_tr}</T>)}</View> : null}
        </> : null}
      </Sheet>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  grow: { flexGrow: 1 },
  badge: { flexDirection: "row", alignItems: "center", gap: 4, paddingHorizontal: 12 },
  steps: { borderBottomWidth: 1 },
  stepList: { paddingHorizontal: 12, paddingVertical: 8, gap: 8 },
  banners: { padding: 12, paddingBottom: 0, gap: 8 },
});
