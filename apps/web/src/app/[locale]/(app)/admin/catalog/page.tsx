import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { CatalogAdminScreen } from "@/components/admin/catalog/catalog-admin-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("catalogAdmin"))("pageTitle") };
}

export default function Page() {
  return <CatalogAdminScreen />;
}
