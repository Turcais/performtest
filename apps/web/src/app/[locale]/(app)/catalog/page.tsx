import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { CatalogScreen } from "@/components/catalog/catalog-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("catalog"))("pageTitle") };
}

export default function CatalogPage() {
  return <CatalogScreen />;
}
