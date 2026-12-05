import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { CorrectionsScreen } from "@/components/corrections/corrections-screen";
import { Skeleton } from "@/components/ui/misc";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("corrections"))("pageTitle") };
}

export default function CorrectionsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-64" />}>
      <CorrectionsScreen />
    </Suspense>
  );
}
