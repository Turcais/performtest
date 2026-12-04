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
  try {
    return await (await serverApi()).auth.me();
  } catch (e) {
    if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null;
    throw e;
  }
});
