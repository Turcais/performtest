import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { ReportsScreen } from "@/components/reports/reports-screen";
import { Skeleton } from "@/components/ui/misc";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("reports"))("title") };
}

export default function ReportsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-64" />}>
      <ReportsScreen />
    </Suspense>
  );
}
