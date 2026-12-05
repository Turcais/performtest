import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { AthletesScreen } from "@/components/athletes/athletes-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("athletes"))("pageTitle") };
}

export default function AthletesPage() {
  return <AthletesScreen />;
}
