import "server-only";

import { createApiClient, type Brand } from "@performetre/api-client";
import { cache } from "react";

const api = createApiClient({
  baseUrl: process.env.PERFORMETRE_API_INTERNAL_URL ?? "http://127.0.0.1:8000",
  auth: { kind: "cookie", getCsrfToken: () => null },
});
const TIMEOUT_MS = 1_500;
let lastKnown: Brand = { org_name: "", accent: "petrol", logo_version: null };

/** Sistem → Marka. API yanıt vermezse son bilinen, o da yoksa Performetre markası: sayfa bu yüzden açılmaz olmaz. */
export const getBrand = cache(async (): Promise<Brand> => {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    const late = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error("timeout")), TIMEOUT_MS);
    });
    lastKnown = await Promise.race([api.brand(), late]);
  } catch {
    // son bilinen kalır
  } finally {
    clearTimeout(timer);
  }
  return lastKnown;
});
