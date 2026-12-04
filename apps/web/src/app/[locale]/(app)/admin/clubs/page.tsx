import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { ClubsScreen } from "@/components/admin/clubs-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("clubs"))("pageTitle") };
}

export default function ClubsPage() {
  return <ClubsScreen />;
}
