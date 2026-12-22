import { ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { ForcedMfaSetup } from "@/components/auth/forced-mfa-setup";
import { Logo } from "@/components/shell/logo";
import { Card, CardContent } from "@/components/ui/card";
import { redirect } from "@/i18n/navigation";
import { getCurrentUser } from "@/lib/api-server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("mfa"))("title") };
}

/** Sistem yöneticisi iki adımlı doğrulamayı kurmadan uygulamaya giremez (API de reddeder). */
export default async function TwoFactorPage() {
  const locale = await getLocale();
  const user = await getCurrentUser();
  if (!user) return redirect({ href: "/login", locale });
  if (user.must_change_password) return redirect({ href: "/change-password", locale });
  if (!user.mfa_setup_required) return redirect({ href: "/", locale });
  const t = await getTranslations("mfa");
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-8 px-4 py-10">
      <Logo />
      <Card className="w-full max-w-lg animate-slide-up">
        <CardContent className="flex flex-col gap-6 sm:p-8">
          <div className="flex flex-col gap-3">
            <span className="flex size-11 items-center justify-center rounded-xl bg-primary-soft text-on-primary-soft">
              <ShieldCheck className="size-5" aria-hidden="true" />
            </span>
            <h1 className="text-2xl font-semibold tracking-[-0.02em]">{t("forcedTitle")}</h1>
            <p className="text-sm text-muted">{t("forcedBody")}</p>
          </div>
          <ForcedMfaSetup />
        </CardContent>
      </Card>
    </div>
  );
}

export const dynamic = "force-dynamic";
