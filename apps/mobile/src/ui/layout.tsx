import { spacing } from "@performetre/tokens";
import X from "lucide-react-native/icons/x";
import ChevronDown from "lucide-react-native/icons/chevron-down";
import Check from "lucide-react-native/icons/check";
import CircleCheck from "lucide-react-native/icons/circle-check";
import CircleAlert from "lucide-react-native/icons/circle-alert";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { FlatList, KeyboardAvoidingView, Modal, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { ApiError } from "@performetre/api-client";
import { fold } from "@performetre/field";
import { useTranslations } from "use-intl";
import { useTheme } from "@/lib/theme";
import { Icon, IconButton, Input, T } from "./base";

/** Kaydırılan sayfa. Tablette içerik okunur genişlikte kalır. */
export function Screen({ children, refreshing, onRefresh, top, footer }: { children: ReactNode; refreshing?: boolean; onRefresh?: () => void; top?: boolean; footer?: ReactNode }) {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: c.canvas }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.page, { paddingTop: (top ? insets.top : 0) + spacing[4], paddingBottom: spacing[8] + (footer ? 0 : insets.bottom) }]}
        refreshControl={onRefresh ? <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} colors={[c.primary]} tintColor={c.primary} progressBackgroundColor={c.surface} /> : undefined}
      >
        {children}
      </ScrollView>
      {footer ? <Footer>{footer}</Footer> : null}
    </KeyboardAvoidingView>
  );
}

export function Footer({ children }: { children: ReactNode }) {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  return <View style={[styles.footer, { backgroundColor: c.surface, borderTopColor: c.border, paddingBottom: Math.max(insets.bottom, 12) }]}>{children}</View>;
}

export function PageTitle({ title, subtitle, action }: { title: string; subtitle?: string | null; action?: ReactNode }) {
  return (
    <View style={styles.titleRow}>
      <View style={styles.flex}>
        <T size="2xl" weight="bold" accessibilityRole="header">{title}</T>
        {subtitle ? <T tone="muted">{subtitle}</T> : null}
      </View>
      {action}
    </View>
  );
}

/** Alttan açılan pencere. `list` verilirse içerik kendi kaydırmasını yapar. */
export function Sheet({ open, title, onClose, children, footer, list }: { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; list?: boolean }) {
  const { c } = useTheme();
  const t = useTranslations("common");
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent navigationBarTranslucent>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === "ios" ? "padding" : "height"}>
        <Pressable style={[styles.backdrop, { backgroundColor: c.overlay }]} onPress={onClose} accessibilityElementsHidden importantForAccessibility="no" />
        <View accessibilityViewIsModal style={[styles.sheet, { backgroundColor: c.surfaceRaised, borderColor: c.border, paddingBottom: Math.max(insets.bottom, 16) }]}>
          <View style={styles.sheetHead}>
            <T size="lg" weight="semibold" accessibilityRole="header" style={styles.flex}>{title}</T>
            <IconButton icon={X} label={t("close")} onPress={onClose} />
          </View>
          {list ? <View style={styles.sheetList}>{children}</View> : <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.sheetBody}>{children}</ScrollView>}
          {footer ? <View style={styles.sheetFooter}>{footer}</View> : null}
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

export type Option = { value: string; label: string; hint?: string };

/** Seçim alanı: dokununca liste açılır; uzun listede arama vardır. */
export function Select({ label, value, options, onChange, placeholder, invalid, disabled }: {
  label: string; value: string; options: Option[]; onChange: (v: string) => void; placeholder?: string; invalid?: boolean; disabled?: boolean;
}) {
  const { c } = useTheme();
  const t = useTranslations();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const current = options.find((o) => o.value === value);
  const shown = useMemo(() => (q.trim() ? options.filter((o) => fold(o.label).includes(fold(q.trim()))) : options), [options, q]);
  const close = () => { setOpen(false); setQ(""); };
  return (
    <>
      <Pressable
        accessibilityRole="combobox" accessibilityLabel={`${label}: ${current?.label ?? placeholder ?? t("common.notSpecified")}`} accessibilityState={{ expanded: open, disabled: !!disabled }}
        disabled={disabled} onPress={() => setOpen(true)}
        style={({ pressed }) => [styles.select, { borderColor: invalid ? c.danger : c.borderStrong, backgroundColor: pressed ? c.surfaceSunken : c.surface }]}
      >
        <T size="base" tone={current ? "text" : "subtle"} numberOfLines={1} style={styles.flex}>{current?.label ?? placeholder ?? t("common.notSpecified")}</T>
        <Icon of={ChevronDown} />
      </Pressable>
      <Sheet open={open} title={label} onClose={close} list>
        {options.length > 12 ? <Input value={q} onChangeText={setQ} placeholder={t("common.search")} accessibilityLabel={t("common.search")} style={styles.sheetSearch} /> : null}
        <FlatList
          data={shown} keyExtractor={(o) => o.value || "-"} keyboardShouldPersistTaps="handled" initialNumToRender={20}
          renderItem={({ item }) => {
            const on = item.value === value;
            return (
              <Pressable accessibilityRole="radio" accessibilityState={{ checked: on }} accessibilityLabel={item.label} onPress={() => { onChange(item.value); close(); }}
                style={({ pressed }) => [styles.option, { backgroundColor: on ? c.primarySoft : pressed ? c.surfaceSunken : "transparent" }]}>
                <View style={styles.flex}>
                  <T size="base" weight={on ? "semibold" : "regular"} tone={on ? "onSoft" : "text"}>{item.label}</T>
                  {item.hint ? <T size="xs" tone="muted">{item.hint}</T> : null}
                </View>
                {on ? <Icon of={Check} tone="onSoft" /> : null}
              </Pressable>
            );
          }}
        />
      </Sheet>
    </>
  );
}

type ToastState = { text: string; tone: "success" | "danger" } | null;
const ToastContext = createContext<(text: string, tone?: "success" | "danger") => void>(() => undefined);

/** Kısa bildirim: ekran okuyucuya da okunur, kendiliğinden kapanır. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  const [toast, setToast] = useState<ToastState>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const show = useCallback((text: string, tone: "success" | "danger" = "success") => {
    if (timer.current) clearTimeout(timer.current);
    setToast({ text, tone });
    timer.current = setTimeout(() => setToast(null), tone === "danger" ? 6_000 : 3_500);
  }, []);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      {toast ? (
        <View pointerEvents="box-none" style={[styles.toastWrap, { top: insets.top + 12 }]}>
          <Pressable onPress={() => setToast(null)} role="alert" accessibilityLiveRegion="assertive"
            style={[styles.toast, { backgroundColor: c.surfaceRaised, borderColor: toast.tone === "danger" ? c.danger : c.success }]}>
            <Icon of={toast.tone === "danger" ? CircleAlert : CircleCheck} tone={toast.tone} />
            <T weight="medium" style={styles.shrink}>{toast.text}</T>
          </Pressable>
        </View>
      ) : null}
    </ToastContext.Provider>
  );
}
export const useToast = () => useContext(ToastContext);

/** API hatasının kullanıcının dilindeki metni; bilinmeyen kod genel metne düşer (ham ileti gösterilmez). */
export function useErrorText() {
  const t = useTranslations("errors");
  return useCallback((e: unknown): string => {
    if (e instanceof ApiError) {
      const key = e.code.replace(".", "_") as "common_generic";
      if (t.has(key)) return t(key);
      if (e.status === 0) return t("common_network");
    }
    return t("common_generic");
  }, [t]);
}
export function useErrorToast() {
  const show = useToast();
  const text = useErrorText();
  return useCallback((e: unknown) => show(text(e), "danger"), [show, text]);
}

const styles = StyleSheet.create({
  flex: { flex: 1, minWidth: 0 },
  shrink: { flexShrink: 1 },
  page: { paddingHorizontal: 16, gap: 20, width: "100%", maxWidth: 760, alignSelf: "center" },
  footer: { borderTopWidth: 1, paddingHorizontal: 16, paddingTop: 12, flexDirection: "row", gap: 12 },
  titleRow: { flexDirection: "row", alignItems: "center", gap: 12 },
  backdrop: { position: "absolute", top: 0, bottom: 0, start: 0, end: 0 },
  sheet: { marginTop: "auto", maxHeight: "88%", width: "100%", maxWidth: 640, alignSelf: "center", borderTopLeftRadius: 20, borderTopRightRadius: 20, borderWidth: 1, borderBottomWidth: 0 },
  sheetHead: { flexDirection: "row", alignItems: "center", paddingStart: 20, paddingEnd: 8, paddingTop: 10, paddingBottom: 4 },
  sheetBody: { paddingHorizontal: 20, paddingVertical: 8, gap: 16 },
  sheetList: { flexShrink: 1, paddingHorizontal: 12 },
  sheetSearch: { marginHorizontal: 8, marginBottom: 8 },
  sheetFooter: { paddingHorizontal: 20, paddingTop: 12, flexDirection: "row", flexWrap: "wrap", gap: 12 },
  select: { minHeight: 48, borderWidth: 1, borderRadius: 10, paddingHorizontal: 14, flexDirection: "row", alignItems: "center", gap: 8 },
  option: { minHeight: 52, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8, flexDirection: "row", alignItems: "center", gap: 12 },
  toastWrap: { position: "absolute", start: 16, end: 16, alignItems: "center" },
  toast: { minHeight: 48, maxWidth: 560, borderWidth: 1, borderRadius: 12, paddingHorizontal: 16, paddingVertical: 12, flexDirection: "row", alignItems: "center", gap: 10, elevation: 6 },
});
