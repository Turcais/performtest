import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { TestEditorScreen } from "@/components/admin/catalog/test-editor";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("catalogAdmin"))("testTitle") };
}

export default function Page() {
  return <TestEditorScreen />;
}
