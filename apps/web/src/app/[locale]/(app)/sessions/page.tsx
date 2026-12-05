import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { SessionsScreen } from "@/components/sessions/sessions-screen";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("sessions"))("pageTitle") };
}

export default function SessionsPage() {
  return <SessionsScreen />;
}
