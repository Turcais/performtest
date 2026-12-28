import { ApiError, type Draft } from "@performetre/api-client";
import type { DraftEngine } from "@performetre/field";
import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import CircleCheck from "lucide-react-native/icons/circle-check";
import CloudOff from "lucide-react-native/icons/cloud-off";
import RotateCw from "lucide-react-native/icons/rotate-cw";
import { useEffect, useState } from "react";
import { useTranslations } from "use-intl";
import { FieldMode } from "@/features/field/field-mode";
import { api } from "@/lib/api";
import { dropUntouched, findLocal, holdEngine, openEngine, removeLocal, whenIdle } from "@/lib/drafts";
import { useOnline } from "@/lib/online";
import { useSession } from "@/lib/session";
import { Button, Empty, Loading } from "@/ui/base";
import { Screen, useErrorText } from "@/ui/layout";

type State =
  | { kind: "loading" }
  | { kind: "open"; engine: DraftEngine; draftKey: string; clubId: string }
  | { kind: "submitted"; sessionId: string | null }
  | { kind: "error"; error: unknown };

/** Taslağı açar: bu telefondaki yedek + (bağlantı varsa) sunucudaki son hâli. Bağlantı yoksa yedekten devam edilir. */
export default function DraftScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTranslations();
  const router = useRouter();
  const online = useOnline();
  const { club } = useSession();
  const text = useErrorText();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let gone = false;
    let release = () => {};
    let engine: DraftEngine | null = null;
    void (async () => {
      const first = findLocal(id);
      if (first) await whenIdle(first.key);
      const local = findLocal(id) ?? first;
      const serverId = local ? local.backup.id : id;
      let draft: Draft | null = null;
      if (serverId && (online || !local)) {
        try {
          draft = await api.sessions.draft(serverId);
        } catch (e) {
          // Sunucuya ulaşılamıyorsa telefondaki yedekle sürer; taslak silinmişse ya da yedek yoksa söylenir.
          if (!local || (e instanceof ApiError && e.status === 404)) {
            if (!gone) setState({ kind: "error", error: e });
            return;
          }
        }
      }
      if (gone) return;
      if (draft?.status === "submitted") {
        removeLocal(id);
        setState({ kind: "submitted", sessionId: draft.submitted_session_id ?? null });
        return;
      }
      const clubId = draft?.club_id ?? local?.clubId ?? club?.id ?? "";
      const key = local?.key ?? id;
      engine = openEngine(clubId, key, draft);
      release = holdEngine(key, engine);
      engine.start();
      setState({ kind: "open", engine, draftKey: key, clubId });
    })();
    return () => {
      gone = true;
      engine?.retry(); // ekrandan çıkarken bekleyen değişiklik hemen gönderilir
      engine?.stop();
      release();
      dropUntouched(id);
    };
    // Bağlantı durumu değişince ekran yeniden açılmaz; eşitleyici kendisi yeniden dener.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, attempt]);

  if (state.kind === "open") return <FieldMode key={state.draftKey} engine={state.engine} draftKey={state.draftKey} clubId={state.clubId} />;
  if (state.kind === "loading") return <Loading label={t("common.loading")} />;
  if (state.kind === "submitted") {
    return (
      <Screen>
        <Stack.Screen options={{ title: t("sessions.detailTitle") }} />
        <Empty icon={CircleCheck} title={t("errors.sessions_draft_submitted")}
          action={state.sessionId ? <Button title={t("sessions.openSession")} onPress={() => router.replace(`/session/${state.sessionId}`)} /> : undefined} />
      </Screen>
    );
  }
  const missing = state.error instanceof ApiError && state.error.status === 404;
  const local = findLocal(id);
  return (
    <Screen>
      <Empty icon={CloudOff} title={missing ? text(state.error) : t("mobile.needsConnection")} body={missing ? undefined : t("mobile.draftNeedsConnection")}
        action={missing
          ? <Button variant="secondary" title={local ? t("sessions.deleteDraft") : t("sessions.backToList")} onPress={() => { removeLocal(id); router.back(); }} />
          : <Button icon={RotateCw} title={t("common.retry")} onPress={() => { setState({ kind: "loading" }); setAttempt(attempt + 1); }} />} />
    </Screen>
  );
}
