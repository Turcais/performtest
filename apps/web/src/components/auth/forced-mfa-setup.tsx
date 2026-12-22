"use client";

import { LogOut } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api-browser";
import { MfaSetupFlow } from "./mfa-setup";

export function ForcedMfaSetup() {
  const locale = useLocale();
  const t = useTranslations("common");
  return (
    <div className="flex flex-col gap-6">
      <MfaSetupFlow onDone={() => window.location.assign(`/${locale}`)} />
      <Button
        variant="ghost"
        className="self-start"
        onClick={async () => {
          await api.auth.logout().catch(() => undefined);
          window.location.assign(`/${locale}/login?signedOut=1`);
        }}
      >
        <LogOut className="rtl:rotate-180" aria-hidden="true" />{t("signOut")}
      </Button>
    </div>
  );
}
