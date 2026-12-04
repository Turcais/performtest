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
export type LoginResult = S["LoginOut"];
export type Membership = S["MembershipOut"];
export type SessionInfo = S["SessionOut"];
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
export type Locale = Me["preferred_locale"];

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
};

type Query = Record<string, string | number | boolean | null | undefined>;

const SAFE = new Set(["GET", "HEAD"]);

export function createApiClient(opts: ClientOptions) {
  const doFetch = opts.fetch ?? globalThis.fetch.bind(globalThis);
  const base = opts.baseUrl.replace(/\/$/, "");

  async function request<T>(method: string, path: string, init: { body?: unknown; query?: Query } = {}): Promise<T> {
    let url = `${base}${path}`;
    if (init.query) {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(init.query)) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      const s = qs.toString();
      if (s) url += `?${s}`;
    }
    const headers: Record<string, string> = { Accept: "application/json", ...(await opts.headers?.()) };
    if (init.body !== undefined) headers["Content-Type"] = "application/json";
    if (opts.auth.kind === "bearer") {
      const token = opts.auth.getToken();
      if (token) headers["Authorization"] = `Bearer ${token}`;
    } else if (!SAFE.has(method)) {
      const csrf = opts.auth.getCsrfToken();
      if (csrf) headers["X-CSRF-Token"] = csrf;
    }

    let res: Response;
    try {
      res = await doFetch(url, {
        method,
        headers,
        body: init.body === undefined ? undefined : JSON.stringify(init.body),
        credentials: opts.auth.kind === "cookie" ? "include" : "omit",
        cache: "no-store",
      });
    } catch (e) {
      throw new ApiError(0, "common.network", e instanceof Error ? e.message : "Network error");
    }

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
    if (!res.ok) {
      const err = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown>; request_id?: string } } | null)?.error;
      // Hatalı e-posta/parola da 401'dir ama oturum düşmesi değildir: onu çağırana bırak.
      if (res.status === 401 && err?.code !== "auth.invalid_credentials") opts.onUnauthorized?.();
      throw new ApiError(res.status, err?.code ?? "common.http_error", err?.message ?? res.statusText, err?.details ?? {}, err?.request_id ?? "");
    }
    return data as T;
  }

  const enc = encodeURIComponent;

  return {
    request,
    auth: {
      login: (email: string, password: string, client: "web" | "mobile" = "web") =>
        request<LoginResult>("POST", "/api/v1/auth/login", { body: { email, password, client } }),
      logout: () => request<void>("POST", "/api/v1/auth/logout"),
      me: () => request<Me>("GET", "/api/v1/auth/me"),
      updateMe: (body: S["MeUpdateIn"]) => request<Me>("PATCH", "/api/v1/auth/me", { body }),
      changePassword: (current_password: string, new_password: string) =>
        request<void>("POST", "/api/v1/auth/password", { body: { current_password, new_password } }),
      sessions: () => request<SessionInfo[]>("GET", "/api/v1/auth/sessions"),
      revokeSession: (id: string) => request<void>("DELETE", `/api/v1/auth/sessions/${enc(id)}`),
    },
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
      clubs: (include_archived = false) => request<Club[]>("GET", "/api/v1/admin/clubs", { query: { include_archived } }),
      createClub: (body: ClubCreateInput) => request<Club>("POST", "/api/v1/admin/clubs", { body }),
      updateClub: (id: string, body: ClubUpdateInput) => request<Club>("PATCH", `/api/v1/admin/clubs/${enc(id)}`, { body }),
      audit: (query: { action?: string; outcome?: string; actor?: string; before_id?: number; limit?: number } = {}) =>
        request<AuditPage>("GET", "/api/v1/admin/audit", { query }),
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
