import { onlineManager } from "@tanstack/react-query";
import { parseCameraResult, type CameraResult, type CameraSpec } from "@performetre/field/camera";
import CloudOff from "lucide-react-native/icons/cloud-off";
import RotateCw from "lucide-react-native/icons/rotate-cw";
import X from "lucide-react-native/icons/x";
import { useState } from "react";
import { Modal, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useTranslations } from "use-intl";
import { API_URL } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { Button, Empty, IconButton, T } from "@/ui/base";
import { CameraView } from "@/ui/camera-view";

/** Kamerayla ölçüm: tam ekran açılır, onaylanan sayı alana yazılır. Kapatılınca hiçbir şey değişmez. */
export function CameraSheet({ spec, title, onUse, onClose }: { spec: CameraSpec; title: string; onUse: (r: CameraResult) => void; onClose: () => void }) {
  const t = useTranslations();
  const { lang } = useLang();
  const { c, scheme } = useTheme();
  const insets = useSafeAreaInsets();
  const [failed, setFailed] = useState(!onlineManager.isOnline());
  const query = `mode=${spec.mode}${spec.seconds ? `&seconds=${spec.seconds}` : ""}&theme=${scheme === "dark" ? "dark" : "light"}`;
  return (
    <Modal visible animationType="slide" onRequestClose={onClose} statusBarTranslucent navigationBarTranslucent>
      <View style={{ flex: 1, backgroundColor: c.canvas, paddingTop: insets.top, paddingBottom: insets.bottom }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 8, paddingStart: 16, backgroundColor: c.surface }}>
          <T weight="semibold" numberOfLines={2} style={{ flex: 1 }}>{title}</T>
          <IconButton icon={X} tone="muted" label={t("common.close")} onPress={onClose} />
        </View>
        {failed ? (
          <View style={{ flex: 1, justifyContent: "center" }}>
            <Empty icon={CloudOff} title={t("mobile.needsConnection")} body={t("camera.offline")}
              action={<Button icon={RotateCw} title={t("common.retry")} onPress={() => setFailed(!onlineManager.isOnline())} />} />
          </View>
        ) : (
          <CameraView url={`${API_URL}/${lang}/camera?${query}`} origin={API_URL} title={title} background={c.canvas}
            onResult={(raw) => { const r = parseCameraResult(raw, spec.mode); if (r) onUse(r); }} onFail={() => setFailed(true)} />
        )}
      </View>
    </Modal>
  );
}
