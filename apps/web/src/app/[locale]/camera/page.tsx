import type { CameraMode } from "@performetre/field/camera";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { EmbeddedCamera } from "@/components/camera/embedded";

const MODES: readonly string[] = ["jump", "pushup", "situp", "pullup"] satisfies CameraMode[];

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("camera");
  return { title: t("measure") };
}

/**
 * Telefon uygulamasının ölçüm sayfası (WebView). Oturum istemez, çünkü hiçbir veri göstermez ve göndermez:
 * adresinde yalnız ölçüm türü ve süre vardır, sonuç uygulamaya cihaz içinde iletilir.
 */
export default async function CameraPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const q = await searchParams;
  const t = await getTranslations("camera");
  const mode = (typeof q.mode === "string" && MODES.includes(q.mode) ? q.mode : "jump") as CameraMode;
  const seconds = q.seconds === "30" || q.seconds === "60" ? Number(q.seconds) : null;
  const theme = q.theme === "dark" || q.theme === "light" ? q.theme : null;
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-2xl flex-col gap-4 px-4 py-5">
      <h1 className="text-xl font-semibold">{t(`title.${mode}`)}</h1>
      <EmbeddedCamera spec={{ mode, seconds: mode === "jump" ? null : seconds }} theme={theme} />
    </main>
  );
}
