import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Notice } from "@/components/ui/notice";
import { getCurrentUser } from "@/lib/api-server";
import { SettingsScreen } from "@/components/settings/settings-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("settings"))("pageTitle") };
}

export default async function SettingsPage() {
  // Kullanıcı gibi görürken kişinin hesabına (parola, oturumlar, doğrulama) ait ekran açılmaz.
  if ((await getCurrentUser())?.impersonation) {
    const t = await getTranslations("errors");
    return <Notice tone="info">{t("auth_impersonation_read_only")}</Notice>;
  }
  return <SettingsScreen />;
}
