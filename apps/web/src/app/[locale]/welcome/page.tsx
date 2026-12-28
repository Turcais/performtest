import type { Metadata } from "next";
import { MadeBy } from "@/components/ui/made-by";
import { getLocale, getTranslations } from "next-intl/server";
import { NormExplorer } from "@/components/landing/norm-explorer";
import { LocaleSwitcher } from "@/components/shell/locale-switcher";
import { Logo } from "@/components/shell/logo";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import { getBrand } from "@/lib/brand";
import { cn } from "@/lib/cn";
import { readTheme } from "@/lib/theme";

/**
 * Herkese açık tanıtım sayfası. Oturumu olmayan ziyaretçi dil kökünde (/tr) bunu görür (src/proxy.ts);
 * oturumu olan aynı adreste çalışma alanına girer.
 * Ekran görüntüleri hayali sporcularla çekilmiştir: public/landing/<ekran>-<dil>.webp.
 */
export async function generateMetadata(): Promise<Metadata> {
  const [t, brand] = await Promise.all([getTranslations("landing"), getBrand()]);
  return { title: { absolute: t("pageTitle", { name: brand.org_name || "Performetre" }) }, description: t("metaDescription") };
}

const AUDIENCES = [
  { key: "coach", shot: "field", width: 780, height: 1560 },
  { key: "club", shot: "club", width: 1600, height: 1081 },
  { key: "parent", shot: "parent", width: 780, height: 1560 },
] as const;
const STEPS = ["choose", "measure", "compare", "share"] as const;
const PRINCIPLES = ["noRanking", "noNames", "notDecision", "sources", "isolation"] as const;

export default async function WelcomePage() {
  const [locale, t, tc, brand, theme] = await Promise.all([getLocale(), getTranslations("landing"), getTranslations("common"), getBrand(), readTheme()]);
  const name = brand.org_name || "Performetre";
  const signIn = (await getTranslations("auth"))("submit");
  const wrap = "mx-auto w-full max-w-6xl px-4 sm:px-8";

  return (
    <div className="min-h-dvh">
      <header className={cn(wrap, "flex h-18 items-center justify-between gap-2")}>
        <Logo />
        <div className="flex shrink-0 items-center gap-1">
          <LocaleSwitcher />
          <ThemeToggle initial={theme} />
          <Button asChild className="ms-1 max-sm:hidden"><Link href="/login">{signIn}</Link></Button>
        </div>
      </header>

      <main>
        <section className={cn(wrap, "pb-20 pt-10 sm:pt-16")}>
          <h1 className="max-w-4xl text-balance text-4xl font-semibold leading-[1.08] tracking-[-0.035em] sm:text-6xl">{t("headline")}</h1>
          <div className="mb-10 mt-6 flex flex-col gap-6 lg:mb-14">
            <p className="max-w-2xl text-pretty text-lg text-muted sm:text-xl sm:leading-relaxed">{t("intro", { name })}</p>
            <Button asChild size="lg" className="sm:hidden"><Link href="/login">{signIn}</Link></Button>
          </div>
          <NormExplorer />
        </section>

        <section className="border-t border-border bg-surface py-20 sm:py-28">
          <div className={wrap}>
            <h2 className="max-w-3xl text-balance text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">{t("audienceTitle")}</h2>
            <div className="mt-14 flex flex-col gap-20 sm:gap-28">
              {AUDIENCES.map(({ key, shot, width, height }) => {
                const phone = height > width;
                return (
                  <article key={key} className={cn("grid items-center gap-8 lg:gap-16",
                    key === "coach" && "lg:grid-cols-[1fr_20rem]", key === "club" && "lg:grid-cols-[1fr_1.7fr]",
                    key === "parent" && "lg:grid-cols-[20rem_1fr]")}>
                    <div className={cn("max-w-xl", key === "parent" && "lg:order-2")}>
                      <h3 className="text-balance text-2xl font-semibold tracking-[-0.02em] sm:text-3xl">{t(`audience.${key}.title`)}</h3>
                      <p className="mt-4 text-pretty text-lg text-muted">{t(`audience.${key}.body`)}</p>
                    </div>
                    {/* eslint-disable-next-line @next/next/no-img-element -- boyutu hazır, küçük webp */}
                    <img src={`/landing/${shot}-${locale}.webp`} alt={t(`audience.${key}.shot`)} width={width} height={height} loading="lazy"
                      className={cn("h-auto w-full border border-border-strong", phone ? "mx-auto max-w-80 rounded-[2rem]" : "rounded-xl")} />
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        <section className="border-t border-border py-20 sm:py-28">
          <div className={wrap}>
            <h2 className="max-w-3xl text-balance text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">{t("stepsTitle")}</h2>
            <ol className="mt-12 grid gap-10 sm:grid-cols-2 lg:grid-cols-4 lg:gap-8">
              {STEPS.map((s, i) => (
                <li key={s}>
                  <span aria-hidden="true" className="tabular text-5xl font-semibold tracking-[-0.04em] text-primary">{i + 1}</span>
                  <h3 className="mt-4 text-lg font-semibold">{t(`steps.${s}.title`)}</h3>
                  <p className="mt-2 text-pretty text-muted">{t(`steps.${s}.body`)}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="border-t border-border bg-surface py-20 sm:py-28">
          <div className={cn(wrap, "grid gap-10 lg:grid-cols-[1fr_1.7fr] lg:gap-16")}>
            <h2 className="text-balance text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">{t("principlesTitle")}</h2>
            <dl className="divide-y divide-border">
              {PRINCIPLES.map((p) => (
                <div key={p} className="py-6 first:pt-1 last:pb-0">
                  <dt className="text-lg font-semibold">{t(`principles.${p}.title`)}</dt>
                  <dd className="mt-1.5 max-w-2xl text-pretty text-muted">{t(`principles.${p}.body`)}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section className="bg-primary text-on-primary">
          <div className={cn(wrap, "flex flex-col gap-8 py-16 sm:py-20 lg:flex-row lg:items-center lg:justify-between")}>
            <div>
              <h2 className="text-balance text-3xl font-semibold tracking-[-0.03em]">{t("closingTitle")}</h2>
              <p className="mt-3 max-w-2xl text-lg">{t("closingBody")}</p>
            </div>
            <Button asChild size="lg" variant="secondary"><Link href="/login">{signIn}</Link></Button>
          </div>
        </section>
      </main>

      <footer className={cn(wrap, "flex flex-wrap justify-between gap-x-6 gap-y-1 py-8 text-sm text-muted")}>
        <span>{tc("copyright", { year: new Date().getFullYear() })}</span>
        <MadeBy />
      </footer>
    </div>
  );
}
