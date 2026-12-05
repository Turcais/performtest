import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { CatalogScreen } from "@/components/catalog/catalog-screen";
import { Skeleton } from "@/components/ui/misc";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("catalog"))("pageTitle") };
}

export default function CatalogPage() {
  return (
    <Suspense fallback={<Skeleton className="h-64" />}>
      <CatalogScreen />
    </Suspense>
  );
}
