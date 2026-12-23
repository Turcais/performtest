import "server-only";

import { ApiError, createApiClient, type Me } from "@performetre/api-client";
import { cookies } from "next/headers";
import { cache } from "react";

const API_INTERNAL_URL = process.env.PERFORMETRE_API_INTERNAL_URL ?? "http://127.0.0.1:8000";

/** Sunucu bileşenleri için istemci: kullanıcının çerezini API'ye iletir. */
export async function serverApi() {
  const jar = await cookies();
  const cookieHeader = jar
    .getAll()
    .filter((c) => c.name.includes("pf_"))
    .map((c) => `${c.name}=${encodeURIComponent(c.value)}`)
    .join("; ");
  return createApiClient({
    baseUrl: API_INTERNAL_URL,
    auth: { kind: "cookie", getCsrfToken: () => null },
    headers: (): Record<string, string> => (cookieHeader ? { Cookie: cookieHeader } : {}),
  });
}

/** İstek başına bir kez: oturumdaki kullanıcı ya da null. */
export const getCurrentUser = cache(async (): Promise<Me | null> => {
  const api = await serverApi();
  try {
    // Kimliğe bürünme yeni bittiyse ilk istek 409 verir ve oturum yöneticiye döner: bir kez daha sorulur.
    return await api.auth.me().catch((e) => {
      if (e instanceof ApiError && e.code === "auth.impersonation_ended") return api.auth.me();
      throw e;
    });
  } catch (e) {
    if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null;
    throw e;
  }
});

/** Oturum + API'ye ulaşılabiliyor mu. API kapalıyken sayfa 500 yerine açıklama gösterir. */
export async function getSession(): Promise<{ user: Me | null; down: boolean }> {
  try {
    return { user: await getCurrentUser(), down: false };
  } catch (e) {
    if (e instanceof ApiError && (e.status === 0 || e.status >= 500)) return { user: null, down: true };
    throw e;
  }
}
