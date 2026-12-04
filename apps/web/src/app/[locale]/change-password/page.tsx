import { KeyRound } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { ForcedPasswordChange } from "@/components/auth/forced-password-change";
import { Logo } from "@/components/shell/logo";
import { Card, CardContent } from "@/components/ui/card";
import { redirect } from "@/i18n/navigation";
import { getCurrentUser } from "@/lib/api-server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("auth"))("changeTitle") };
}

export default async function ChangePasswordPage() {
  const locale = await getLocale();
  const user = await getCurrentUser();
  if (!user) return redirect({ href: "/login", locale });
  if (!user.must_change_password) return redirect({ href: "/", locale });
  const t = await getTranslations("auth");
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-8 px-4 py-10">
      <Logo />
      <Card className="w-full max-w-md animate-slide-up">
        <CardContent className="flex flex-col gap-6 sm:p-8">
          <div className="flex flex-col gap-3">
            <span className="flex size-11 items-center justify-center rounded-xl bg-primary-soft text-on-primary-soft">
              <KeyRound className="size-5" aria-hidden="true" />
            </span>
            <h1 className="text-2xl font-semibold tracking-[-0.02em]">{t("changeTitle")}</h1>
            <p className="text-sm text-muted">{t("changeSubtitle")}</p>
          </div>
          <ForcedPasswordChange />
        </CardContent>
      </Card>
    </div>
  );
}

export const dynamic = "force-dynamic";
