import RotateCw from "lucide-react-native/icons/rotate-cw";
import ShieldCheck from "lucide-react-native/icons/shield-check";
import { useTranslations } from "use-intl";
import { PasswordForm } from "@/features/password-form";
import { useSession, useUser } from "@/lib/session";
import { Button, Empty } from "@/ui/base";
import { PageTitle, Screen } from "@/ui/layout";

/** Hesap kullanılmadan önce tamamlanması gereken adım: geçici parolayı değiştirme ya da (web'de) iki adımlı doğrulama. */
export default function AccountSetup() {
  const t = useTranslations();
  const user = useUser();
  const { reload, signOut } = useSession();
  return (
    <Screen top>
      {user.must_change_password ? (
        <>
          <PageTitle title={t("auth.changeTitle")} subtitle={t("auth.changeSubtitle")} />
          <PasswordForm onDone={() => void reload()} />
        </>
      ) : (
        <Empty icon={ShieldCheck} title={t("mfa.forcedTitle")} body={t("mobile.mfaOnWeb")} action={<Button icon={RotateCw} title={t("common.retry")} onPress={() => void reload()} />} />
      )}
      <Button variant="ghost" title={t("common.signOut")} onPress={() => void signOut()} />
    </Screen>
  );
}
