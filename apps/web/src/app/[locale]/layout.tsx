import "@fontsource-variable/inter";
import "@fontsource/ibm-plex-sans-arabic/400.css";
import "@fontsource/ibm-plex-sans-arabic/500.css";
import "@fontsource/ibm-plex-sans-arabic/600.css";
import "@fontsource/ibm-plex-sans-arabic/700.css";

import { localeInfo, locales, isLocale } from "@performetre/i18n";
import type { Metadata, Viewport } from "next";
import { NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { Providers } from "@/components/providers/providers";
import { BrandProvider } from "@/components/shell/brand-context";
import { getBrand } from "@/lib/brand";
import { readTheme } from "@/lib/theme";

export function generateStaticParams() {
  return locales.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });
  return {
    title: { default: t("appName"), template: t("titleTemplate", { page: "%s" }) },
    description: t("tagline"),
    applicationName: t("appName"),
    robots: { index: false, follow: false }, // uygulama alanı arama motorlarına kapalı
    icons: { icon: "/favicon.svg" },
  };
}

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#FBFBFA" },
    { media: "(prefers-color-scheme: dark)", color: "#0F0F0E" },
  ],
};

export default async function LocaleLayout({ children, params }: { children: ReactNode; params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  setRequestLocale(locale);
  const { dir } = localeInfo[locale];
  const [theme, brand] = await Promise.all([readTheme(), getBrand()]);

  return (
    <html lang={locale} dir={dir} data-theme={theme} data-accent={brand.accent} suppressHydrationWarning>
      <body>
        <NextIntlClientProvider>
          <Providers dir={dir}>
            <BrandProvider brand={brand}>{children}</BrandProvider>
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
