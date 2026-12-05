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
  "athletes.invalid",
  "athletes.confirm_warnings",
  "athletes.not_found",
  "clubs.not_found",
  "import.too_large",
  "import.unsupported",
  "import.unreadable",
  "import.too_many_rows",
  "import.too_many_columns",
  "import.empty",
  "import.has_errors",
  "import.nothing_to_import",
  "import.confirm_warnings",
  "import.unknown_column",
  "import.name_not_mapped",
  "catalog.test_not_found",
  "catalog.visual_not_found",
  "sessions.draft_not_found",
  "sessions.draft_conflict",
  "sessions.draft_submitted",
  "sessions.invalid_draft",
  "sessions.invalid_values",
  "sessions.nothing_to_submit",
  "sessions.confirm_warnings",
  "sessions.retry",
  "sessions.not_found",
  "corrections.result_not_found",
  "corrections.stale",
  "corrections.not_entered_variable",
  "corrections.would_be_empty",
  "corrections.deleted",
  "corrections.same_athlete",
  "corrections.athlete_not_found",
  "corrections.mixed_clubs",
  "common.payload_too_large",
]);

export function errorKey(e: unknown): string {
  if (e instanceof ApiError && KNOWN.has(e.code)) return e.code.replace(".", "_");
  if (e instanceof ApiError && e.status === 0) return "common_network";
  return "common_generic";
}
