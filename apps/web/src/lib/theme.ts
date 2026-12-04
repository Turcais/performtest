import "server-only";

import { cookies } from "next/headers";
import type { Theme } from "@/components/shell/theme-toggle";

export async function readTheme(): Promise<Theme> {
  const v = (await cookies()).get("pf_theme")?.value;
  return v === "dark" || v === "system" ? v : "light"; // varsayılan açık tema
}
