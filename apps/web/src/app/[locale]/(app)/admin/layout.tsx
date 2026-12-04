import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { getCurrentUser } from "@/lib/api-server";

// Yönetim alanı yalnız sistem yöneticisine; başkasına varlığı bile gösterilmez (API de ayrıca reddeder).
export default async function AdminLayout({ children }: { children: ReactNode }) {
  const user = await getCurrentUser();
  if (!user?.is_superadmin) notFound();
  return children;
}
