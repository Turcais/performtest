import { useTranslations } from "next-intl";
import { cn } from "@/lib/cn";

/** Geliştirici imzası; alt bilgilerde kullanılır (raporlara girmez). Metin rengi yerleştiği alt bilgiden gelir. */
export function MadeBy({ className }: { className?: string }) {
  const t = useTranslations("common");
  return (
    <a href="https://web.2187labs.com" target="_blank" rel="noopener" className={cn("underline decoration-current/40 underline-offset-4 hover:decoration-current", className)}>
      {t("madeBy")}
    </a>
  );
}
