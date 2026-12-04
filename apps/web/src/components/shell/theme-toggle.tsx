"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dropdown,
  DropdownContent,
  DropdownLabel,
  DropdownRadioGroup,
  DropdownRadioItem,
  DropdownTrigger,
} from "@/components/ui/dropdown";

export type Theme = "light" | "dark" | "system";

export function ThemeToggle({ initial }: { initial: Theme }) {
  const t = useTranslations("common");
  const [theme, setTheme] = useState<Theme>(initial);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.cookie = `pf_theme=${theme}; path=/; max-age=31536000; samesite=lax`;
  }, [theme]);

  const Icon = theme === "dark" ? Moon : theme === "system" ? Monitor : Sun;
  return (
    <Dropdown>
      <DropdownTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={t("theme")}>
          <Icon aria-hidden="true" />
        </Button>
      </DropdownTrigger>
      <DropdownContent align="end" className="min-w-44">
        <DropdownLabel>{t("theme")}</DropdownLabel>
        <DropdownRadioGroup value={theme} onValueChange={(v) => setTheme(v as Theme)}>
          <DropdownRadioItem value="light"><Sun aria-hidden="true" />{t("themeLight")}</DropdownRadioItem>
          <DropdownRadioItem value="dark"><Moon aria-hidden="true" />{t("themeDark")}</DropdownRadioItem>
          <DropdownRadioItem value="system"><Monitor aria-hidden="true" />{t("themeSystem")}</DropdownRadioItem>
        </DropdownRadioGroup>
      </DropdownContent>
    </Dropdown>
  );
}
