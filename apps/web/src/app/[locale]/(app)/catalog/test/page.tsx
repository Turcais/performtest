import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { TestDetailScreen } from "@/components/catalog/test-detail";
import { Skeleton } from "@/components/ui/misc";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("catalog"))("detailTitle") };
}

export default function CatalogTestPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96" />}>
      <TestDetailScreen />
    </Suspense>
  );
}
