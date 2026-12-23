"use client";

import * as D from "@radix-ui/react-dialog";
import type { Me } from "@performetre/api-client";
import { Menu, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ClubProvider, ClubSwitcher } from "./club-context";
import { ImpersonationBanner } from "./impersonation-banner";
import { LocaleSwitcher } from "./locale-switcher";
import { Logo } from "./logo";
import { SessionProvider } from "./session-context";
import { SidebarContent } from "./sidebar";
import { ThemeToggle, type Theme } from "./theme-toggle";
import { UserMenu } from "./user-menu";

export function AppShell({ user, theme, children }: { user: Me; theme: Theme; children: ReactNode }) {
  const t = useTranslations("common");
  const [open, setOpen] = useState(false);

  return (
    <SessionProvider user={user}>
      <ClubProvider>
      <a
        href="#main"
        className="sr-only z-[100] rounded-md bg-primary px-4 py-3 text-on-primary focus:not-sr-only focus:fixed focus:start-4 focus:top-4"
      >
        {t("skipToContent")}
      </a>
      <div className="flex min-h-dvh">
        <aside className="fixed inset-y-0 start-0 z-30 hidden w-[17rem] border-e border-border bg-sunken/70 lg:block">
          <SidebarContent />
        </aside>

        <D.Root open={open} onOpenChange={setOpen}>
          <D.Portal>
            <D.Overlay className="fixed inset-0 z-40 bg-[var(--pf-overlay)] data-[state=open]:animate-fade-in lg:hidden" />
            <D.Content className="fixed inset-y-0 start-0 z-50 w-[min(19rem,85vw)] border-e border-border bg-canvas shadow-lg data-[state=open]:animate-fade-in focus:outline-none lg:hidden">
              <D.Title className="sr-only">{t("openMenu")}</D.Title>
              <D.Close asChild>
                <Button variant="ghost" size="icon" className="absolute end-2 top-2.5" aria-label={t("closeMenu")}>
                  <X aria-hidden="true" />
                </Button>
              </D.Close>
              <SidebarContent onNavigate={() => setOpen(false)} />
            </D.Content>
          </D.Portal>
        </D.Root>

        <div className="flex min-w-0 flex-1 flex-col lg:ps-[17rem]">
          <div className="sticky top-0 z-20">
          <ImpersonationBanner />
          <header className="flex h-16 items-center gap-2 border-b border-border bg-canvas/85 px-3 backdrop-blur-md sm:px-6">
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label={t("openMenu")} onClick={() => setOpen(true)}>
              <Menu aria-hidden="true" />
            </Button>
            <span className="lg:hidden"><Logo compact /></span>
            <div className="flex-1" />
            <ClubSwitcher />
            <LocaleSwitcher persist />
            <ThemeToggle initial={theme} />
            <div className="mx-1 hidden h-6 w-px bg-border sm:block" aria-hidden="true" />
            <UserMenu />
          </header>
          </div>
          <main id="main" tabIndex={-1} className="flex-1 px-4 py-6 focus:outline-none sm:px-6 lg:px-10 lg:py-8">
            <div className="mx-auto w-full max-w-6xl animate-slide-up">{children}</div>
          </main>
        </div>
      </div>
      </ClubProvider>
    </SessionProvider>
  );
}
