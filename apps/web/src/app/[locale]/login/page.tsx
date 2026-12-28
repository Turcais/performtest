import { Check } from "lucide-react";
import { MadeBy } from "@/components/ui/made-by";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { CentileArt } from "@/components/auth/centile-art";
import { LoginForm } from "@/components/auth/login-form";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { BrandMark, BrandName, Logo } from "@/components/shell/logo";
import { ServiceDown } from "@/components/shell/service-down";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import { Link, redirect } from "@/i18n/navigation";
import { getSession } from "@/lib/api-server";
import { getBrand } from "@/lib/brand";
import { readTheme } from "@/lib/theme";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("auth");
  return { title: t("pageTitle") };
}

export default async function LoginPage() {
  const locale = await getLocale();
  const { user, down } = await getSession();
  if (user) return redirect({ href: "/", locale });
  const t = await getTranslations();
  const [theme, brand] = await Promise.all([readTheme(), getBrand()]);

  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      {/* Marka paneli: temadan bağımsız koyu petrol zemin */}
      <section className="relative hidden overflow-hidden bg-[#04201F] text-white lg:flex lg:flex-col" aria-hidden="false">
        <div
          className="pointer-events-none absolute inset-0 opacity-60"
          style={{ background: "radial-gradient(80% 60% at 85% 10%, rgba(79,179,169,0.22), transparent 60%), radial-gradient(60% 50% at 0% 100%, rgba(232,168,58,0.10), transparent 60%)" }}
        />
        <div className="relative flex items-center gap-2.5 px-12 pt-10 xl:px-16">
          <BrandMark />
          <BrandName />
        </div>
        <div className="relative flex flex-1 flex-col justify-center gap-10 px-12 py-10 xl:px-16">
          <div className="flex max-w-lg flex-col gap-4">
            <h1 className="text-4xl font-semibold leading-[1.1] tracking-[-0.03em] xl:text-5xl">{t("auth.brandHeadline")}</h1>
            <p className="text-lg text-white/70">{t("auth.brandBody")}</p>
          </div>
          <div dir="ltr" className="-mx-2 max-w-xl">
            <CentileArt className="w-full" />
          </div>
          <ul className="flex max-w-lg flex-col gap-3">
            {(["brandPoint1", "brandPoint2", "brandPoint3"] as const).map((k) => (
              <li key={k} className="flex items-center gap-3 text-sm text-white/80">
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-white/10 ring-1 ring-inset ring-white/15">
                  <Check className="size-3.5 text-[#A7D8D3]" aria-hidden="true" />
                </span>
                {t(`auth.${k}`)}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative flex flex-wrap justify-between gap-x-6 gap-y-1 px-12 pb-8 text-xs text-white/60 xl:px-16">
          <span>{t("common.copyright", { year: new Date().getFullYear() })}</span>
          <MadeBy />
        </p>
      </section>

      {/* Form */}
      <section className="flex min-w-0 flex-col">
        <header className="flex h-16 items-center justify-between gap-2 px-4 sm:px-8">
          <span className="flex min-w-0 lg:invisible"><Logo /></span>
          <div className="flex shrink-0 items-center gap-1">
            <LocaleSwitcher showLabel />
            <ThemeToggle initial={theme} />
          </div>
        </header>
        <main className="flex flex-1 items-center justify-center px-4 py-10 sm:px-8">
          <div className="w-full max-w-[25rem] animate-slide-up">
            <div className="mb-8 flex flex-col gap-2">
              <h2 className="text-3xl font-semibold tracking-[-0.025em]">{t("auth.title")}</h2>
              <p className="text-muted">{t("auth.subtitle")}</p>
            </div>
            {down ? (
              <ServiceDown />
            ) : (
              <Suspense>
                <LoginForm />
              </Suspense>
            )}
            <p className="mt-8 text-center">
              <Link href="/welcome" className="inline-flex min-h-11 items-center text-sm font-medium text-primary underline-offset-4 hover:underline">
                {t("landing.whatIs", { name: brand.org_name || "Performetre" })}
              </Link>
            </p>
          </div>
        </main>
        <footer className="px-4 pb-6 text-center text-xs text-subtle lg:hidden">
          <p>{t("common.copyright", { year: new Date().getFullYear() })}</p>
          <p className="mt-1"><MadeBy /></p>
        </footer>
      </section>
    </div>
  );
}

export const dynamic = "force-dynamic";
