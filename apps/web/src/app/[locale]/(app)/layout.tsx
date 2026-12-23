import { getLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { AppShell } from "@/components/shell/app-shell";
import { ServiceDownPage } from "@/components/shell/service-down";
import { redirect } from "@/i18n/navigation";
import { getSession } from "@/lib/api-server";
import { readTheme } from "@/lib/theme";

export default async function AppLayout({ children }: { children: ReactNode }) {
  const locale = await getLocale();
  const { user, down } = await getSession();
  if (down) return <ServiceDownPage />;
  if (!user) return redirect({ href: "/login", locale });
  if (user.must_change_password) return redirect({ href: "/change-password", locale });
  if (user.mfa_setup_required) return redirect({ href: "/two-factor", locale });
  return (
    <AppShell user={user} theme={await readTheme()}>
      {children}
    </AppShell>
  );
}
