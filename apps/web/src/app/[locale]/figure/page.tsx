import type { Metadata } from "next";
import { EmbeddedFigure } from "@/components/figure/embedded";

export const metadata: Metadata = { robots: { index: false } };

/**
 * Telefon uygulamasının üç boyutlu test görseli (WebView). Oturum istemez, çünkü kendisi hiçbir veri okumaz: çizilecek
 * sahneyi uygulama cihaz içinde verir. Tarayıcıda açılırsa boştur.
 */
export default async function FigurePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { theme } = await searchParams;
  return <EmbeddedFigure theme={theme === "dark" || theme === "light" ? theme : null} />;
}
