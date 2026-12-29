/**
 * Performetre API istemcisi.
 *
 * Aynı istemci üç yerde çalışır:
 *  - Tarayıcı (web): oturum HttpOnly çerezde; durum değiştiren isteklerde CSRF başlığı.
 *  - Next.js sunucusu: gelen isteğin çerezini iletir (`headers`).
 *  - React Native: `Authorization: Bearer` (token güvenli depoda).
 *
 * Tipler `schema.d.ts` içinden gelir; o dosya `pnpm --filter @performetre/api-client generate`
 * ile API'nin OpenAPI şemasından üretilir — elle düzenlenmez.
 */
import type { components } from "./schema";

type S = components["schemas"];
export type Me = S["MeOut"];
export type Brand = S["BrandOut"];
export type SystemHealth = S["SystemHealthOut"];
export type Smtp = S["SmtpOut"];
export type SmtpInput = S["SmtpIn"];
export type Features = S["FeaturesOut"];
export type Backups = S["BackupsOut"];
export type BackupRun = S["BackupRunOut"];
export type LoginResult = S["LoginOut"];
export type Membership = S["MembershipOut"];
export type SessionInfo = S["SessionOut"];
export type MfaSetup = S["MfaSetupOut"];
export type RecoveryCodes = S["RecoveryCodesOut"];
export type TeamMember = S["TeamMemberOut"];
export type LinkedAthlete = S["LinkedAthleteOut"];
export type Invitation = S["InvitationOut"];
export type InvitationInput = S["InvitationCreateIn"];
export type InvitationCreated = S["InvitationCreatedOut"];
export type InvitationPreview = S["InvitationPreviewOut"];
export type AthleteImpact = S["AthleteImpactOut"];
export type MergePreview = S["MergePreviewOut"];
export type Retention = S["RetentionOut"];
export type AdminUser = S["AdminUserOut"];
export type UserList = S["UserListOut"];
export type UserCreateInput = S["UserCreateIn"];
export type UserCreated = S["UserCreatedOut"];
export type UserUpdateInput = S["UserUpdateIn"];
export type MembershipInput = S["MembershipIn"];
export type Club = S["ClubOut"];
export type ClubCreateInput = S["ClubCreateIn"];
export type ClubUpdateInput = S["ClubUpdateIn"];
export type AuditEvent = S["AuditEventOut"];
export type AuditPage = S["AuditPageOut"];
export type Overview = S["OverviewOut"];
export type Dashboard = S["DashboardOut"];
export type ClubRole = Membership["role"];

// Faz 1–2: sporcu, katalog, saha modu oturumu, kayıt düzelt
export type Athlete = S["AthleteOut"];
export type AthleteList = S["AthleteListOut"];
export type AthleteInput = S["AthleteIn"];
export type AthleteCheck = S["AthleteCheckOut"];
export type AthleteOptions = S["AthleteOptionsOut"];
export type FieldProblem = S["FieldProblemOut"];
export type AthleteResult = S["ResultOut"];
export type EvaluateInput = S["EvaluateIn"];
export type Evaluation = S["EvaluateOut"];
export type PlausibilityWarning = S["PlausibilityWarningOut"];
export type ImportTable = S["ImportTableOut"];
export type ImportRowsInput = S["ImportRowsIn"];
export type ImportField = ImportRowsInput["mapping"] extends Record<infer K, unknown> ? K : string;
export type ImportPreview = S["ImportPreviewOut"];
export type ImportRow = S["ImportRowOut"];
export type ImportCommit = S["ImportCommitOut"];
export type CatalogTest = S["CatalogTestOut"];
export type CatalogDetail = S["CatalogDetailOut"];
export type AdminCatalogDraft = S["CatalogDraftOut"];
export type AdminCatalogChange = S["CatalogChangeOut"];
export type AdminCatalogProblem = S["CatalogProblemOut"];
export type AdminCatalogTestRow = S["AdminTestRowOut"];
export type AdminCatalogTest = S["AdminTestOut"];
export type AdminCatalogTestInput = S["AdminTestIn"];
export type AdminCatalogTestCreateInput = S["AdminTestCreateIn"];
export type AdminNormRow = S["AdminNormRowOut"];
export type AdminNorm = S["AdminNormOut"];
export type AdminNormInput = S["AdminNormIn"];
export type NormBandRow = S["NormBandRow"];
export type TextOverview = S["TextOverviewOut"];
export type TextItem = S["TextItemOut"];
export type TextEntry = S["TextEntryOut"];
export type TextProblem = S["TextProblemOut"];
export type TextImport = S["TextImportOut"];
export type TextRef = { area: TextItem["area"]; key: string; locale: TextOverview["locales"][number]["locale"] };
export type TextQuery = Omit<TextRef, "key"> & { section?: string; status?: string; q?: string; limit?: number; offset?: number };
export type CatalogRelease = S["CatalogReleaseOut"];
export type CatalogCategory = S["CatalogCategoryOut"];
export type CatalogCard = S["CatalogCardOut"];
export type CatalogVisual = S["CatalogVisualOut"];
export type OrderWarning = S["OrderWarningOut"];
export type DraftPayload = S["DraftPayload"];
export type Draft = S["DraftOut"];
export type DraftSummary = S["DraftSummaryOut"];
export type DraftCheck = S["DraftCheckOut"];
export type DraftProblem = S["DraftProblemOut"];
export type DraftSubmitResult = S["DraftSubmitOut"];
export type NoteTag = NonNullable<S["DraftNote"]["tags"]>[number];
export type SessionWarning = S["SessionWarningOut"];
export type Study = S["StudyOut"];
export type StudyInput = S["StudyDesignIn"];
export type StudyUpdate = S["StudyUpdateIn"];
export type InterestDefinition = S["InterestDefinitionOut"];
export type InterestSurvey = S["InterestSurveyOut"];
export type InterestSurveyInput = S["InterestSurveyIn"];
export type SessionSummary = S["SessionSummaryOut"];
export type SessionDetail = S["SessionDetailOut"];
export type CorrectionResult = S["CorrectionResultOut"];
export type CorrectionPreview = S["CorrectionPreviewOut"];
export type CorrectionDone = S["CorrectionDoneOut"];
export type ChangeLogEntry = S["ChangeLogOut"];
export type CatalogCardCode = NonNullable<CatalogTest["card"]>;
export type ResultsOverview = S["ResultsOverviewOut"];
export type ResultPair = S["ResultPairOut"];
export type Peers = S["PeersOut"];
export type Curve = S["CurveOut"];
export type CurvePoint = S["CurvePointOut"];
export type Strength = S["StrengthOut"];
export type Branch = S["BranchOut"];
export type NormRow = S["NormRowOut"];
export type QualityCode = Strength["quality"];
export type SportGroupCode = S["GroupDistanceOut"]["group"];
export type PositionCode = NonNullable<Peers["position"]>;
export type Locale = Me["preferred_locale"];

// Faz 3: karşılaştırma
export type CompareTest = S["CompareTestOut"];
export type CompareVariable = S["CompareVariableOut"];
export type CompareAthletesSelection = S["CompareAthletesSelectionIn"];
export type CompareAthletesInput = S["CompareAthletesIn"];
export type CompareAthletesOptions = S["CompareAthletesOptionsOut"];
export type CompareAthletes = S["CompareAthletesOut"];
export type CompareAthleteRow = S["CompareAthleteRowOut"];
export type GroupSummary = S["GroupSummaryOut"];
export type CompareSessionsSelection = S["CompareSessionsSelectionIn"];
export type CompareSessionsInput = S["CompareSessionsIn"];
export type CompareSessionsOptions = S["CompareSessionsOptionsOut"];
export type CompareSessions = S["CompareSessionsOut"];
export type CompareSessionRow = S["CompareSessionRowOut"];
export type Wilcoxon = S["WilcoxonOut"];
export type CompareClubsInput = S["CompareClubsIn"];
export type CompareClubsOptions = S["CompareClubsOptionsOut"];
export type CompareClubs = S["CompareClubsOut"];
export type CompareClubRow = S["CompareClubRowOut"];
export type ClubLabel = S["ClubLabelOut"];
export type ExportFormat = "xlsx" | "csv";
export type DownloadedFile = { blob: Blob; filename: string };

export type FieldError = { field: string; type: string };

/** API hatası: `code` kullanıcıya gösterilecek metnin çeviri anahtarıdır. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly requestId: string;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}, requestId = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }

  get fieldErrors(): FieldError[] {
    const f = this.details["fields"];
    return Array.isArray(f) ? (f as FieldError[]) : [];
  }
}

export type AuthStrategy =
  | { kind: "cookie"; getCsrfToken: () => string | null | undefined }
  | { kind: "bearer"; getToken: () => string | null | undefined };

export type ClientOptions = {
  baseUrl: string;
  auth: AuthStrategy;
  /** Ek başlıklar (ör. Next.js sunucusunda gelen çerez, Accept-Language). */
  headers?: () => Record<string, string> | Promise<Record<string, string>>;
  fetch?: typeof fetch;
  /** 401 alındığında (oturum düştü) çağrılır. */
  onUnauthorized?: () => void;
  /** Kimliğe bürünme sona erdi (süre ya da hesap durumu): ekran artık yanlış kişinindir, yeniden yüklenmeli. */
  onImpersonationEnded?: () => void;
};

type Query = Record<string, string | number | boolean | null | undefined>;

const SAFE = new Set(["GET", "HEAD"]);

export function createApiClient(opts: ClientOptions) {
  const doFetch = opts.fetch ?? globalThis.fetch.bind(globalThis);
  const base = opts.baseUrl.replace(/\/$/, "");

  async function send(method: string, path: string, init: { body?: unknown; query?: Query }, accept: string): Promise<Response> {
    let url = `${base}${path}`;
    if (init.query) {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(init.query)) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      const s = qs.toString();
      if (s) url += `?${s}`;
    }
    const headers: Record<string, string> = { Accept: accept, ...(await opts.headers?.()) };
    if (init.body !== undefined) headers["Content-Type"] = "application/json";
    if (opts.auth.kind === "bearer") {
      const token = opts.auth.getToken();
      if (token) headers["Authorization"] = `Bearer ${token}`;
    } else if (!SAFE.has(method)) {
      const csrf = opts.auth.getCsrfToken();
      if (csrf) headers["X-CSRF-Token"] = csrf;
    }

    try {
      return await doFetch(url, {
        method,
        headers,
        body: init.body === undefined ? undefined : JSON.stringify(init.body),
        credentials: opts.auth.kind === "cookie" ? "include" : "omit",
        cache: "no-store",
      });
    } catch (e) {
      throw new ApiError(0, "common.network", e instanceof Error ? e.message : "Network error");
    }
  }

  async function fail(res: Response, text: string): Promise<never> {
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    const err = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown>; request_id?: string } } | null)?.error;
    // Hatalı e-posta/parola da 401'dir ama oturum düşmesi değildir: onu çağırana bırak.
    if (res.status === 401 && err?.code !== "auth.invalid_credentials") opts.onUnauthorized?.();
    if (err?.code === "auth.impersonation_ended") opts.onImpersonationEnded?.();
    throw new ApiError(res.status, err?.code ?? "common.http_error", err?.message ?? res.statusText, err?.details ?? {}, err?.request_id ?? "");
  }

  async function request<T>(method: string, path: string, init: { body?: unknown; query?: Query } = {}): Promise<T> {
    const res = await send(method, path, init, "application/json");
    if (res.status === 204) return undefined as T;
    const text = await res.text();
    let data: unknown = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = null;
      }
    }
    if (!res.ok) return fail(res, text);
    return data as T;
  }

  /** Dosya yanıtı (Excel, CSV, PDF): içerik + sunucunun verdiği dosya adı. */
  async function download(method: string, path: string, init: { body?: unknown; query?: Query } = {}): Promise<DownloadedFile> {
    const res = await send(method, path, init, "*/*");
    if (!res.ok) return fail(res, await res.text());
    const cd = res.headers.get("Content-Disposition") ?? "";
    const filename = /filename="([^"]+)"/.exec(cd)?.[1] ?? "download";
    return { blob: await res.blob(), filename };
  }

  /** Metin yanıtı (rapor HTML'i): kendi başına bir belge, iframe'de yalıtılmış gösterilir. */
  async function text(method: string, path: string, init: { body?: unknown; query?: Query } = {}): Promise<string> {
    const res = await send(method, path, init, "text/html");
    const body = await res.text();
    if (!res.ok) return fail(res, body);
    return body;
  }

  const enc = encodeURIComponent;

  return {
    request,
    download,
    text,
    auth: {
      login: (email: string, password: string, client: "web" | "mobile" = "web", mfa_code?: string) =>
        request<LoginResult>("POST", "/api/v1/auth/login", { body: { email, password, client, ...(mfa_code ? { mfa_code } : {}) } }),
      mfaSetup: (password: string) => request<MfaSetup>("POST", "/api/v1/auth/mfa/setup", { body: { password } }),
      mfaConfirm: (code: string) => request<RecoveryCodes>("POST", "/api/v1/auth/mfa/confirm", { body: { code } }),
      mfaRecoveryCodes: (password: string, code: string) =>
        request<RecoveryCodes>("POST", "/api/v1/auth/mfa/recovery-codes", { body: { password, code } }),
      mfaDisable: (password: string, code: string) =>
        request<void>("POST", "/api/v1/auth/mfa/disable", { body: { password, code } }),
      logout: () => request<void>("POST", "/api/v1/auth/logout"),
      me: () => request<Me>("GET", "/api/v1/auth/me"),
      updateMe: (body: S["MeUpdateIn"]) => request<Me>("PATCH", "/api/v1/auth/me", { body }),
      changePassword: (current_password: string, new_password: string) =>
        request<void>("POST", "/api/v1/auth/password", { body: { current_password, new_password } }),
      stopImpersonation: () => request<void>("POST", "/api/v1/auth/impersonation/stop"),
      sessions: () => request<SessionInfo[]>("GET", "/api/v1/auth/sessions"),
      revokeSession: (id: string) => request<void>("DELETE", `/api/v1/auth/sessions/${enc(id)}`),
    },
    /** Kurum adı, vurgu rengi ve logo: girişsiz okunur (giriş sayfası). */
    brand: () => request<Brand>("GET", "/api/v1/brand"),
    dashboard: () => request<Dashboard>("GET", "/api/v1/dashboard"),
    admin: {
      overview: () => request<Overview>("GET", "/api/v1/admin/overview"),
      users: (query: { q?: string; status?: "all" | "active" | "inactive"; limit?: number; offset?: number } = {}) =>
        request<UserList>("GET", "/api/v1/admin/users", { query }),
      createUser: (body: UserCreateInput) => request<UserCreated>("POST", "/api/v1/admin/users", { body }),
      updateUser: (id: string, body: UserUpdateInput) => request<AdminUser>("PATCH", `/api/v1/admin/users/${enc(id)}`, { body }),
      setMemberships: (id: string, memberships: MembershipInput[]) =>
        request<AdminUser>("PUT", `/api/v1/admin/users/${enc(id)}/memberships`, { body: { memberships } }),
      revokeSessions: (id: string) => request<void>("POST", `/api/v1/admin/users/${enc(id)}/revoke-sessions`),
      resetPassword: (id: string) =>
        request<S["TemporaryPasswordOut"]>("POST", `/api/v1/admin/users/${enc(id)}/reset-password`),
      resetMfa: (id: string) => request<void>("POST", `/api/v1/admin/users/${enc(id)}/reset-mfa`),
      impersonate: (id: string, reason: string) =>
        request<S["ImpersonationOut"]>("POST", `/api/v1/admin/users/${enc(id)}/impersonate`, { body: { reason } }),
      clubs: (include_archived = false) => request<Club[]>("GET", "/api/v1/admin/clubs", { query: { include_archived } }),
      createClub: (body: ClubCreateInput) => request<Club>("POST", "/api/v1/admin/clubs", { body }),
      updateClub: (id: string, body: ClubUpdateInput) => request<Club>("PATCH", `/api/v1/admin/clubs/${enc(id)}`, { body }),
      anonymizeUser: (id: string, confirm: string) => request<AdminUser>("POST", `/api/v1/admin/users/${enc(id)}/anonymize`, { body: { confirm } }),
      audit: (query: { action?: string; outcome?: string; actor?: string; date_from?: string; date_to?: string; before_id?: number; limit?: number } = {}) =>
        request<AuditPage>("GET", "/api/v1/admin/audit", { query }),
      auditExport: (query: { action?: string; outcome?: string; actor?: string; date_from?: string; date_to?: string } = {}) =>
        download("GET", "/api/v1/admin/audit/export", { query }),
    },
    /** Sistem (yalnız sistem yöneticisi): sağlık, yedek, e-posta, marka, özellikler. */
    system: {
      health: () => request<SystemHealth>("GET", "/api/v1/admin/system/health"),
      saveBrand: (body: S["BrandIn"]) => request<Brand>("PUT", "/api/v1/admin/system/brand", { body }),
      saveLogo: (content_base64: string) => request<Brand>("PUT", "/api/v1/admin/system/brand/logo", { body: { content_base64 } }),
      deleteLogo: () => request<Brand>("DELETE", "/api/v1/admin/system/brand/logo"),
      smtp: () => request<Smtp>("GET", "/api/v1/admin/system/smtp"),
      saveSmtp: (body: S["SmtpIn"]) => request<Smtp>("PUT", "/api/v1/admin/system/smtp", { body }),
      testSmtp: () => request<Smtp>("POST", "/api/v1/admin/system/smtp/test"),
      features: () => request<Features>("GET", "/api/v1/admin/system/features"),
      saveFeatures: (body: Features) => request<Features>("PUT", "/api/v1/admin/system/features", { body }),
      backups: () => request<Backups>("GET", "/api/v1/admin/system/backups"),
      saveBackupConfig: (body: S["BackupConfig"]) => request<S["BackupConfig"]>("PUT", "/api/v1/admin/system/backups/config", { body }),
      requestBackup: () => request<BackupRun>("POST", "/api/v1/admin/system/backups"),
      downloadBackup: (id: string, body: S["ReauthIn"]) =>
        download("POST", `/api/v1/admin/system/backups/${enc(id)}/download`, { body }),
    },
    /** Katalog ve norm editörü: her değişiklik taslağa; `version` taslağın sürümü (eskiyse 409). */
    catalogAdmin: {
      draft: () => request<AdminCatalogDraft>("GET", "/api/v1/admin/catalog/draft"),
      discard: (version: number) => request<AdminCatalogDraft>("POST", "/api/v1/admin/catalog/discard", { body: { version } }),
      tests: () => request<S["AdminTestListOut"]>("GET", "/api/v1/admin/catalog/tests"),
      test: (name: string) => request<AdminCatalogTest>("GET", "/api/v1/admin/catalog/test", { query: { name } }),
      createTest: (body: AdminCatalogTestCreateInput) => request<AdminCatalogTest>("POST", "/api/v1/admin/catalog/test", { body }),
      saveTest: (body: AdminCatalogTestInput) => request<AdminCatalogTest>("PUT", "/api/v1/admin/catalog/test", { body }),
      revertTest: (version: number, name: string) =>
        request<AdminCatalogDraft>("POST", "/api/v1/admin/catalog/test/revert", { body: { version, name } }),
      norms: () => request<S["AdminNormListOut"]>("GET", "/api/v1/admin/catalog/norms"),
      norm: (test: string, variable: string) => request<AdminNorm>("GET", "/api/v1/admin/catalog/norm", { query: { test, variable } }),
      normTable: (test: string, variable: string) => download("GET", "/api/v1/admin/catalog/norm/table", { query: { test, variable } }),
      parseNorm: (filename: string, content_base64: string) =>
        request<S["NormParseOut"]>("POST", "/api/v1/admin/catalog/norm/parse", { body: { filename, content_base64 } }),
      saveNorm: (body: AdminNormInput) => request<AdminNorm>("PUT", "/api/v1/admin/catalog/norm", { body }),
      revertNorm: (version: number, test: string, variable: string) =>
        request<AdminCatalogDraft>("POST", "/api/v1/admin/catalog/norm/revert", { body: { version, test, variable } }),
      publish: (version: number, note: string) => request<CatalogRelease>("POST", "/api/v1/admin/catalog/publish", { body: { version, note } }),
      releases: () => request<CatalogRelease[]>("GET", "/api/v1/admin/catalog/releases"),
      restore: (id: number, version: number) =>
        request<S["CatalogRestoreOut"]>("POST", `/api/v1/admin/catalog/releases/${id}/restore`, { body: { version } }),
    },
    /** Arayüz ve rapor metinleri: kayıt hemen yayında; `fingerprint` ekranda görülen kaynak + çeviri (eskiyse 409). */
    texts: {
      public: (locale: S["TextOverviewRow"]["locale"]) => request<S["PublicTextsOut"]>("GET", `/api/v1/texts/${enc(locale)}`),
      overview: () => request<TextOverview>("GET", "/api/v1/admin/texts/overview"),
      list: (query: TextQuery) => request<S["TextListOut"]>("GET", "/api/v1/admin/texts", { query }),
      entry: (query: TextRef) => request<TextEntry>("GET", "/api/v1/admin/texts/entry", { query }),
      save: (body: S["TextSaveIn"]) => request<TextEntry>("PUT", "/api/v1/admin/texts/entry", { body }),
      review: (body: S["TextReviewIn"]) => request<S["TextReviewOut"]>("POST", "/api/v1/admin/texts/review", { body }),
      export: (query: { locale: string; format: "xliff" | "json"; only_open?: boolean }) =>
        download("GET", "/api/v1/admin/texts/export", { query }),
      import: (body: S["TextImportIn"]) => request<TextImport>("POST", "/api/v1/admin/texts/import", { body }),
    },
    privacy: {
      impact: (athleteId: string) => request<AthleteImpact>("GET", `/api/v1/athletes/${enc(athleteId)}/impact`),
      personalData: (athleteId: string) => download("GET", `/api/v1/athletes/${enc(athleteId)}/personal-data`),
      anonymize: (athleteId: string, confirm: string) =>
        request<S["AnonymizeOut"]>("POST", `/api/v1/athletes/${enc(athleteId)}/anonymize`, { body: { confirm } }),
      mergePreview: (athleteId: string, source_id: string) =>
        request<MergePreview>("POST", `/api/v1/athletes/${enc(athleteId)}/merge/preview`, { body: { source_id } }),
      merge: (athleteId: string, source_id: string, confirm_birth_date: boolean) =>
        request<MergePreview>("POST", `/api/v1/athletes/${enc(athleteId)}/merge`, { body: { source_id, confirm_birth_date } }),
      transfer: (athleteId: string, club_id: string) =>
        request<S["TransferOut"]>("POST", `/api/v1/athletes/${enc(athleteId)}/transfer`, { body: { club_id } }),
      retention: (clubId: string) => request<Retention>("GET", `/api/v1/clubs/${enc(clubId)}/retention`),
      setRetention: (clubId: string, retention_years: number | null) =>
        request<Retention>("PUT", `/api/v1/clubs/${enc(clubId)}/retention`, { body: { retention_years } }),
    },
    team: {
      members: (clubId: string) => request<TeamMember[]>("GET", `/api/v1/clubs/${enc(clubId)}/members`),
      updateMember: (clubId: string, userId: string, body: S["TeamMemberUpdateIn"]) =>
        request<TeamMember>("PATCH", `/api/v1/clubs/${enc(clubId)}/members/${enc(userId)}`, { body }),
      removeMember: (clubId: string, userId: string) =>
        request<void>("DELETE", `/api/v1/clubs/${enc(clubId)}/members/${enc(userId)}`),
      invitations: (clubId: string) => request<Invitation[]>("GET", `/api/v1/clubs/${enc(clubId)}/invitations`),
      invite: (clubId: string, body: InvitationInput) =>
        request<InvitationCreated>("POST", `/api/v1/clubs/${enc(clubId)}/invitations`, { body }),
      renewInvitation: (clubId: string, id: string) =>
        request<InvitationCreated>("POST", `/api/v1/clubs/${enc(clubId)}/invitations/${enc(id)}/renew`),
      revokeInvitation: (clubId: string, id: string) =>
        request<void>("DELETE", `/api/v1/clubs/${enc(clubId)}/invitations/${enc(id)}`),
    },
    /** Davet bağlantısını açan kişi (oturumsuz olabilir). */
    invitations: {
      preview: (token: string) => request<InvitationPreview>("POST", "/api/v1/invitations/preview", { body: { token } }),
      register: (body: S["InvitationRegisterIn"]) => request<LoginResult>("POST", "/api/v1/invitations/register", { body }),
      accept: (token: string) => request<Me>("POST", "/api/v1/invitations/accept", { body: { token } }),
    },
    athletes: {
      list: (clubId: string, query: { q?: string; include_archived?: boolean; limit?: number; offset?: number } = {}) =>
        request<AthleteList>("GET", `/api/v1/clubs/${enc(clubId)}/athletes`, { query }),
      get: (id: string) => request<Athlete>("GET", `/api/v1/athletes/${enc(id)}`),
      options: () => request<AthleteOptions>("GET", "/api/v1/athlete-options"),
      check: (clubId: string, body: AthleteInput, athleteId?: string) =>
        request<AthleteCheck>("POST", `/api/v1/clubs/${enc(clubId)}/athletes/check`, { body, query: { athlete_id: athleteId } }),
      create: (clubId: string, body: AthleteInput) => request<Athlete>("POST", `/api/v1/clubs/${enc(clubId)}/athletes`, { body }),
      update: (id: string, body: AthleteInput) => request<Athlete>("PUT", `/api/v1/athletes/${enc(id)}`, { body }),
      archive: (id: string) => request<Athlete>("POST", `/api/v1/athletes/${enc(id)}/archive`),
      unarchive: (id: string) => request<Athlete>("POST", `/api/v1/athletes/${enc(id)}/unarchive`),
      results: (id: string, test_name?: string) =>
        request<AthleteResult[]>("GET", `/api/v1/athletes/${enc(id)}/results`, { query: { test_name } }),
      evaluate: (id: string, body: EvaluateInput) => request<Evaluation>("POST", `/api/v1/athletes/${enc(id)}/evaluate`, { body }),
      resultsOverview: (id: string, session_id?: string) =>
        request<ResultsOverview>("GET", `/api/v1/athletes/${enc(id)}/results-overview`, { query: { session_id } }),
      importParse: (clubId: string, filename: string, content_base64: string) =>
        request<ImportTable>("POST", `/api/v1/clubs/${enc(clubId)}/athletes/import/parse`, { body: { filename, content_base64 } }),
      importPreview: (clubId: string, body: ImportRowsInput) =>
        request<ImportPreview>("POST", `/api/v1/clubs/${enc(clubId)}/athletes/import/preview`, { body }),
      importCommit: (clubId: string, body: ImportRowsInput) =>
        request<ImportCommit>("POST", `/api/v1/clubs/${enc(clubId)}/athletes/import/commit`, { body }),
    },
    catalog: {
      tests: (query: { q?: string; card?: CatalogCardCode; category?: string; limit?: number; include_closed?: boolean; lang?: Locale } = {}) =>
        request<CatalogTest[]>("GET", "/api/v1/catalog/tests", { query }),
      categories: () => request<CatalogCategory[]>("GET", "/api/v1/catalog/categories"),
      cards: () => request<CatalogCard[]>("GET", "/api/v1/catalog/cards"),
      /** Test, raf ve değişken adları Türkçe kimliktir; ekranda bu sözlükle çevrilir. */
      labels: (lang: Locale) => request<S["CatalogLabelsOut"]>("GET", "/api/v1/catalog/labels", { query: { lang } }),
      test: (name: string, lang: Locale) => request<CatalogDetail>("GET", "/api/v1/catalog/test", { query: { name, lang } }),
      visual: (name: string, lang: Locale) => request<CatalogVisual>("GET", "/api/v1/catalog/visual", { query: { name, lang } }),
      orderWarnings: (tests: string[]) => request<OrderWarning[]>("POST", "/api/v1/catalog/order-warnings", { body: { tests } }),
    },
    sessions: {
      drafts: (clubId: string) => request<DraftSummary[]>("GET", `/api/v1/clubs/${enc(clubId)}/session-drafts`),
      createDraft: (clubId: string, payload: DraftPayload, client_id?: string) =>
        request<Draft>("POST", `/api/v1/clubs/${enc(clubId)}/session-drafts`, { body: { payload, client_id } }),
      draft: (id: string) => request<Draft>("GET", `/api/v1/session-drafts/${enc(id)}`),
      saveDraft: (id: string, version: number, payload: DraftPayload) =>
        request<Draft>("PUT", `/api/v1/session-drafts/${enc(id)}`, { body: { version, payload } }),
      deleteDraft: (id: string) => request<void>("DELETE", `/api/v1/session-drafts/${enc(id)}`),
      check: (id: string) => request<DraftCheck>("POST", `/api/v1/session-drafts/${enc(id)}/check`),
      submit: (id: string, version: number, confirm_warnings: boolean) =>
        request<DraftSubmitResult>("POST", `/api/v1/session-drafts/${enc(id)}/submit`, { body: { version, confirm_warnings } }),
      list: (clubId: string) => request<SessionSummary[]>("GET", `/api/v1/clubs/${enc(clubId)}/sessions`),
      get: (id: string) => request<SessionDetail>("GET", `/api/v1/sessions/${enc(id)}`),
    },
    studies: {
      list: (clubId: string) => request<Study[]>("GET", `/api/v1/clubs/${enc(clubId)}/studies`),
      get: (id: string) => request<Study>("GET", `/api/v1/studies/${enc(id)}`),
      create: (clubId: string, body: StudyInput) => request<Study>("POST", `/api/v1/clubs/${enc(clubId)}/studies`, { body }),
      update: (id: string, body: StudyUpdate) => request<Study>("PUT", `/api/v1/studies/${enc(id)}`, { body }),
      remove: (id: string) => request<void>("DELETE", `/api/v1/studies/${enc(id)}`),
    },
    interest: {
      definition: () => request<InterestDefinition>("GET", "/api/v1/interest-survey/definition"),
      list: (athleteId: string) => request<InterestSurvey[]>("GET", `/api/v1/athletes/${enc(athleteId)}/interest-surveys`),
      create: (athleteId: string, body: InterestSurveyInput) =>
        request<InterestSurvey>("POST", `/api/v1/athletes/${enc(athleteId)}/interest-surveys`, { body }),
      remove: (id: string) => request<void>("DELETE", `/api/v1/interest-surveys/${enc(id)}`),
    },
    corrections: {
      results: (clubId: string, query: { session_id?: string; no_session?: boolean; athlete_id?: string; deleted?: boolean } = {}) =>
        request<CorrectionResult[]>("GET", `/api/v1/clubs/${enc(clubId)}/results`, { query }),
      correctPreview: (resultId: string, variable: string, value: string) =>
        request<CorrectionPreview>("POST", `/api/v1/results/${enc(resultId)}/correct/preview`, { body: { variable, value } }),
      correct: (resultId: string, body: S["CorrectIn"]) =>
        request<CorrectionDone>("POST", `/api/v1/results/${enc(resultId)}/correct`, { body }),
      movePreview: (result_ids: string[], target_athlete_id: string) =>
        request<CorrectionPreview[]>("POST", "/api/v1/results/move/preview", { body: { result_ids, target_athlete_id } }),
      move: (body: S["MoveIn"]) => request<CorrectionDone>("POST", "/api/v1/results/move", { body }),
      remove: (body: S["DeleteIn"]) => request<CorrectionDone>("POST", "/api/v1/results/delete", { body }),
      restore: (result_ids: string[], note = "") =>
        request<CorrectionDone>("POST", "/api/v1/results/restore", { body: { result_ids, note } }),
      changeLog: (clubId: string, query: { result_id?: string; before_id?: number; limit?: number } = {}) =>
        request<ChangeLogEntry[]>("GET", `/api/v1/clubs/${enc(clubId)}/change-log`, { query }),
    },
    reports: {
      /** Üç rapor da 7 dilde. */
      parent: (athleteId: string, lang?: Locale) =>
        text("GET", `/api/v1/athletes/${enc(athleteId)}/reports/parent`, { query: { lang } }),
      parentPdf: (athleteId: string, lang?: Locale) =>
        download("GET", `/api/v1/athletes/${enc(athleteId)}/reports/parent`, { query: { lang, format: "pdf" } }),
      coach: (athleteId: string, lang?: Locale) =>
        text("GET", `/api/v1/athletes/${enc(athleteId)}/reports/coach`, { query: { lang } }),
      coachPdf: (athleteId: string, lang?: Locale) =>
        download("GET", `/api/v1/athletes/${enc(athleteId)}/reports/coach`, { query: { lang, format: "pdf" } }),
      club: (clubId: string, roster = false, lang?: Locale) =>
        text("GET", `/api/v1/clubs/${enc(clubId)}/reports/club`, { query: { roster, lang } }),
      clubPdf: (clubId: string, roster = false, lang?: Locale) =>
        download("GET", `/api/v1/clubs/${enc(clubId)}/reports/club`, { query: { roster, lang, format: "pdf" } }),
    },
    comparison: {
      athletesOptions: (clubId: string, body: CompareAthletesSelection) =>
        request<CompareAthletesOptions>("POST", `/api/v1/clubs/${enc(clubId)}/comparison/athletes/options`, { body }),
      athletes: (clubId: string, body: CompareAthletesInput) =>
        request<CompareAthletes>("POST", `/api/v1/clubs/${enc(clubId)}/comparison/athletes`, { body }),
      athletesExport: (clubId: string, body: CompareAthletesInput, format: ExportFormat, lang?: Locale) =>
        download("POST", `/api/v1/clubs/${enc(clubId)}/comparison/athletes/export`, { body, query: { format, lang } }),
      sessionsOptions: (clubId: string, body: CompareSessionsSelection) =>
        request<CompareSessionsOptions>("POST", `/api/v1/clubs/${enc(clubId)}/comparison/sessions/options`, { body }),
      sessions: (clubId: string, body: CompareSessionsInput) =>
        request<CompareSessions>("POST", `/api/v1/clubs/${enc(clubId)}/comparison/sessions`, { body }),
      sessionsExport: (clubId: string, body: CompareSessionsInput, format: ExportFormat, lang?: Locale) =>
        download("POST", `/api/v1/clubs/${enc(clubId)}/comparison/sessions/export`, { body, query: { format, lang } }),
      clubsOptions: (clubId: string) =>
        request<CompareClubsOptions>("GET", `/api/v1/clubs/${enc(clubId)}/comparison/clubs/options`),
      clubs: (clubId: string, body: CompareClubsInput) =>
        request<CompareClubs>("POST", `/api/v1/clubs/${enc(clubId)}/comparison/clubs`, { body }),
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
