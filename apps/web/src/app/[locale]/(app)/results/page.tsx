import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { ResultsScreen } from "@/components/results/results-screen";
import { Skeleton } from "@/components/ui/misc";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("results"))("title") };
}

export default function ResultsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-64" />}>
      <ResultsScreen />
    </Suspense>
  );
}
