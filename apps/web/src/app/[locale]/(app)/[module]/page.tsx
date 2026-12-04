import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { comingSoonModules } from "@/components/shell/nav";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, PageHeader } from "@/components/ui/misc";
import { Link } from "@/i18n/navigation";

type Props = { params: Promise<{ module: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { module } = await params;
  const item = comingSoonModules[module];
  return { title: item ? (await getTranslations("nav"))(item.key) : undefined };
}

export default async function ComingSoonPage({ params }: Props) {
  const { module } = await params;
  const item = comingSoonModules[module];
  if (!item?.phase) notFound();
  const t = await getTranslations();
  const Icon = item.icon;
  const name = t(`nav.${item.key}`);
  return (
    <>
      <PageHeader title={name} />
      <Card>
        <EmptyState
          icon={<Icon />}
          title={t("comingSoon.title")}
          description={t("comingSoon.body", { module: name, phase: t("common.phase", { number: item.phase }) })}
          action={
            <Button asChild variant="secondary" className="mt-2">
              <Link href="/">
                <ArrowLeft className="rtl:rotate-180" aria-hidden="true" />
                {t("comingSoon.back")}
              </Link>
            </Button>
          }
        />
      </Card>
    </>
  );
}
