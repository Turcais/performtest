import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { NewStudyScreen } from "@/components/studies/study-editor";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("studies"))("new") };
}

export default function Page() {
  return <NewStudyScreen />;
}
