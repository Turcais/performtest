import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { ImportWizardScreen } from "@/components/athletes/import-wizard";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("athleteImport"))("pageTitle") };
}

export default function AthleteImportPage() {
  return <ImportWizardScreen />;
}
