import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { NormEditorScreen } from "@/components/admin/catalog/norm-editor";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("catalogAdmin"))("normTitle") };
}

export default function Page() {
  return <NormEditorScreen />;
}
