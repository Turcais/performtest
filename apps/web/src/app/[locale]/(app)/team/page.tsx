import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { TeamScreen } from "@/components/team/team-screen";
import { getCurrentUser } from "@/lib/api-server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("team"))("pageTitle") };
}

export default async function TeamPage() {
  const user = await getCurrentUser();
  if (!user?.is_superadmin && !user?.memberships.some((m) => m.role === "club_admin")) notFound();
  return <TeamScreen />;
}
