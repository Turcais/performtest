/**
 * İstemcinin güvenlikle ilgili sözleşmesi: CSRF başlığı, Bearer, çerez kipi, hata zarfı, 401 davranışı.
 * Gerçek ağ yok; fetch yerine kaydedici bir sahte verilir.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, createApiClient, type ClientOptions } from "./index.ts";

type Call = { url: string; init: RequestInit };

function fakeFetch(status: number, body: unknown, calls: Call[]): typeof fetch {
  return (async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), init: init ?? {} });
    const text = body === undefined ? "" : JSON.stringify(body);
    return new Response(status === 204 ? null : text, { status, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
}

function client(status: number, body: unknown, auth: ClientOptions["auth"], extra: Partial<ClientOptions> = {}) {
  const calls: Call[] = [];
  const api = createApiClient({ baseUrl: "https://app.example/", auth, fetch: fakeFetch(status, body, calls), ...extra });
  return { api, calls };
}

const headersOf = (c: Call) => c.init.headers as Record<string, string>;
const cookieAuth = { kind: "cookie", getCsrfToken: () => "csrf-123" } as const;

test("çerez kipi: durum değiştiren istekte CSRF başlığı var, GET'te yok; çerez gönderilir", async () => {
  const { api, calls } = client(200, {}, cookieAuth);
  await api.auth.me();
  await api.admin.createClub({ name: "Kulüp" } as never);
  assert.equal(headersOf(calls[0]!)["X-CSRF-Token"], undefined);
  assert.equal(headersOf(calls[1]!)["X-CSRF-Token"], "csrf-123");
  assert.equal(calls[1]!.init.credentials, "include");
  assert.equal(calls[1]!.init.cache, "no-store");
  assert.equal(calls[0]!.url, "https://app.example/api/v1/auth/me");
});

test("bearer kipi: Authorization başlığı, çerez gönderilmez, CSRF yok", async () => {
  const { api, calls } = client(200, {}, { kind: "bearer", getToken: () => "tok" });
  await api.auth.logout();
  assert.equal(headersOf(calls[0]!)["Authorization"], "Bearer tok");
  assert.equal(headersOf(calls[0]!)["X-CSRF-Token"], undefined);
  assert.equal(calls[0]!.init.credentials, "omit");
});

test("yol parçaları kodlanır, boş sorgu parametreleri atlanır", async () => {
  const { api, calls } = client(200, {}, cookieAuth);
  await api.admin.updateUser("../admin?x=1", {} as never);
  await api.admin.audit({ action: "", outcome: "denied", limit: 50 });
  assert.equal(calls[0]!.url, "https://app.example/api/v1/admin/users/..%2Fadmin%3Fx%3D1");
  assert.equal(calls[1]!.url, "https://app.example/api/v1/admin/audit?outcome=denied&limit=50");
});

test("hata zarfı ApiError'a çevrilir (kod, ayrıntı, istek kimliği, alan hataları)", async () => {
  const body = { error: { code: "common.validation", message: "Invalid", details: { fields: [{ field: "email", type: "value_error" }] }, request_id: "r1" } };
  const { api } = client(422, body, cookieAuth);
  await assert.rejects(api.auth.me(), (e: unknown) => {
    assert.ok(e instanceof ApiError);
    assert.equal(e.status, 422);
    assert.equal(e.code, "common.validation");
    assert.equal(e.requestId, "r1");
    assert.deepEqual(e.fieldErrors, [{ field: "email", type: "value_error" }]);
    return true;
  });
});

test("401: oturum düşünce onUnauthorized çağrılır; hatalı parolada çağrılmaz", async () => {
  let fired = 0;
  const onUnauthorized = () => void fired++;
  const expired = client(401, { error: { code: "auth.required", message: "", details: {}, request_id: "" } }, cookieAuth, { onUnauthorized });
  await assert.rejects(expired.api.auth.me());
  assert.equal(fired, 1);
  const wrong = client(401, { error: { code: "auth.invalid_credentials", message: "", details: {}, request_id: "" } }, cookieAuth, { onUnauthorized });
  await assert.rejects(wrong.api.auth.login("a@b.c", "x"), (e: unknown) => e instanceof ApiError && e.code === "auth.invalid_credentials");
  assert.equal(fired, 1);
});

test("ağ hatası ve JSON olmayan yanıt anlamlı koda dönüşür; 204 gövdesiz döner", async () => {
  const offline = createApiClient({ baseUrl: "https://app.example", auth: cookieAuth, fetch: (async () => { throw new TypeError("fetch failed"); }) as typeof fetch });
  await assert.rejects(offline.auth.me(), (e: unknown) => e instanceof ApiError && e.code === "common.network" && e.status === 0);
  const html = createApiClient({ baseUrl: "https://app.example", auth: cookieAuth, fetch: (async () => new Response("<html>502</html>", { status: 502, statusText: "Bad Gateway" })) as typeof fetch });
  await assert.rejects(html.auth.me(), (e: unknown) => e instanceof ApiError && e.code === "common.http_error" && e.status === 502);
  const { api } = client(204, undefined, cookieAuth);
  assert.equal(await api.auth.logout(), undefined);
});
