import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { PrivacyScreen } from "@/components/privacy/privacy-screen";
import { getCurrentUser } from "@/lib/api-server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("privacy"))("pageTitle") };
}

export default async function PrivacyPage() {
  const user = await getCurrentUser();
  if (!user?.is_superadmin && !user?.memberships.some((m) => m.role === "club_admin")) notFound();
  return <PrivacyScreen />;
}
