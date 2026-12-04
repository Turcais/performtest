import { ApiError } from "@performetre/api-client";

/**
 * API hata kodunu `errors.*` çeviri anahtarına çevirir.
 * Bilinmeyen kodlar genel hata metnine düşer (ham İngilizce mesaj gösterilmez).
 */
const KNOWN = new Set([
  "auth.invalid_credentials",
  "auth.locked",
  "auth.required",
  "auth.forbidden",
  "auth.csrf_failed",
  "auth.origin_rejected",
  "auth.password_change_required",
  "auth.current_password_wrong",
  "admin.email_taken",
  "admin.cannot_demote_self",
  "admin.last_superadmin",
  "admin.club_code_taken",
  "admin.club_not_found",
  "admin.duplicate_membership",
  "admin.user_not_found",
  "common.validation",
  "common.network",
  "common.not_found",
  "common.internal",
]);

export function errorKey(e: unknown): string {
  if (e instanceof ApiError && KNOWN.has(e.code)) return e.code.replace(".", "_");
  if (e instanceof ApiError && e.status === 0) return "common_network";
  return "common_generic";
}
