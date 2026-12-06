import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { ComparisonScreen } from "@/components/comparison/comparison-screen";
import { Skeleton } from "@/components/ui/misc";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("comparison"))("title") };
}

export default function ComparisonPage() {
  return (
    <Suspense fallback={<Skeleton className="h-64" />}>
      <ComparisonScreen />
    </Suspense>
  );
}
