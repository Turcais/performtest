import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { InviteScreen } from "@/components/auth/invite-screen";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { Logo } from "@/components/shell/logo";
import { Card, CardContent } from "@/components/ui/card";
import { getCurrentUser } from "@/lib/api-server";

export async function generateMetadata(): Promise<Metadata> {
  // Davet sayfası arama motorlarına ve yönlendiren başlığına kapalı.
  return { title: (await getTranslations("invite"))("pageTitle"), robots: { index: false }, referrer: "no-referrer" };
}

export default async function InvitePage() {
  const user = await getCurrentUser();
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-16 items-center justify-between gap-2 px-4 sm:px-8">
        <Logo />
        <LocaleSwitcher showLabel />
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <Card className="w-full max-w-md animate-slide-up">
          <CardContent className="sm:p-8">
            <InviteScreen signedInEmail={user?.email ?? null} />
          </CardContent>
        </Card>
      </main>
    </div>
  );
}

export const dynamic = "force-dynamic";
