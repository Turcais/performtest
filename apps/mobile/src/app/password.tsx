import { useRouter } from "expo-router";
import { useTranslations } from "use-intl";
import { PasswordForm } from "@/features/password-form";
import { T } from "@/ui/base";
import { Screen, useToast } from "@/ui/layout";

export default function Password() {
  const t = useTranslations();
  const router = useRouter();
  const toast = useToast();
  return (
    <Screen>
      <T tone="muted">{t("settings.securityHint")}</T>
      <PasswordForm onDone={() => { toast(t("auth.passwordChanged")); router.back(); }} />
    </Screen>
  );
}
