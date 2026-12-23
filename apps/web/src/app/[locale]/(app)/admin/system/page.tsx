import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { SystemScreen } from "@/components/admin/system/system-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("nav"))("system") };
}

export default function Page() {
  return <SystemScreen />;
}
