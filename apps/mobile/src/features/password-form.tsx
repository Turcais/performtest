import { ApiError } from "@performetre/api-client";
import CircleAlert from "lucide-react-native/icons/circle-alert";
import { useState } from "react";
import { useTranslations } from "use-intl";
import { api } from "@/lib/api";
import { Banner, Button, Field } from "@/ui/base";
import { useErrorText } from "@/ui/layout";
import { PasswordInput } from "@/ui/password-input";

export function PasswordForm({ onDone }: { onDone: () => void }) {
  const t = useTranslations();
  const text = useErrorText();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});

  async function submit() {
    setError(null);
    setFields({});
    if (next !== confirm) return setFields({ confirm: t("auth.passwordMismatch") });
    setBusy(true);
    try {
      await api.auth.changePassword(current, next);
      onDone();
    } catch (e) {
      if (e instanceof ApiError && e.fieldErrors.length) {
        const out: Record<string, string> = {};
        for (const f of e.fieldErrors) {
          const key = (f.type.startsWith("password.") ? f.type : "errors.common_validation") as "password.too_short";
          out[f.field] = [out[f.field], t(key)].filter(Boolean).join(" ");
        }
        setFields(out);
      } else if (e instanceof ApiError && e.code === "auth.current_password_wrong") setFields({ current_password: t("errors.auth_current_password_wrong") });
      else setError(text(e));
    }
    setBusy(false);
  }

  return (
    <>
      {error ? <Banner tone="danger" icon={CircleAlert}>{error}</Banner> : null}
      <Field label={t("auth.currentPassword")} error={fields.current_password}><PasswordInput value={current} onChangeText={setCurrent} accessibilityLabel={t("auth.currentPassword")} autoComplete="current-password" /></Field>
      <Field label={t("auth.newPassword")} hint={t("auth.passwordRules")} error={fields.new_password}><PasswordInput value={next} onChangeText={setNext} accessibilityLabel={t("auth.newPassword")} autoComplete="new-password" /></Field>
      <Field label={t("auth.confirmPassword")} error={fields.confirm}><PasswordInput value={confirm} onChangeText={setConfirm} accessibilityLabel={t("auth.confirmPassword")} autoComplete="new-password" /></Field>
      <Button size="lg" title={t("auth.changeSubmit")} loading={busy} disabled={!current || !next || !confirm} onPress={() => void submit()} />
    </>
  );
}
