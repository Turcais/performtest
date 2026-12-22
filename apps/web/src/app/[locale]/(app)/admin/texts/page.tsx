import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { TextsScreen } from "@/components/admin/texts/texts-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("textsAdmin"))("pageTitle") };
}

export default function Page() {
  return <TextsScreen />;
}
