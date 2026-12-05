import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { AthleteDetailScreen } from "@/components/athletes/athlete-detail";

type Props = { params: Promise<{ id: string }> };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getTranslations("athletes"))("detailTitle") };
}

export default async function AthleteDetailPage({ params }: Props) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  return <AthleteDetailScreen id={id} />;
}
