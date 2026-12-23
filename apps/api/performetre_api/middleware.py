"""İstek kimliği, istemci IP'si ve güvenlik başlıkları."""
from __future__ import annotations

import ipaddress
import re
import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .config import get_settings

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

# API yalnız JSON döndürür; tarayıcıda hiçbir şey çalıştırılmamalı.
_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def _valid_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request: Request) -> str | None:
    settings = get_settings()
    if settings.trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for", "")
        # En sağdaki giriş, güvenilir vekilin gördüğü istemcidir.
        if fwd:
            ip = _valid_ip(fwd.split(",")[-1])
            if ip:
                return ip
    return _valid_ip(request.client.host) if request.client else None


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request.state.request_id = incoming if _REQUEST_ID_RE.match(incoming) else secrets.token_hex(12)
        request.state.client_ip = client_ip(request)
        request.state.user_agent = request.headers.get("user-agent", "")[:400]

        if b"%00" in request.scope.get("query_string", b"") or "\x00" in request.url.path or "%00" in request.url.path:
            # NUL hiçbir geçerli istekte olmaz; akışla yanıt veren uçlar dahil hepsi için burada reddedilir.
            response: Response = JSONResponse({"error": {
                "code": "common.validation", "message": "Validation failed", "details": {"fields": []},
                "request_id": request.state.request_id}}, status_code=422)
        else:
            response = await call_next(request)

        h = response.headers
        h["X-Request-ID"] = request.state.request_id
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        if not request.url.path.startswith(("/api/docs", "/api/redoc")) and "Content-Security-Policy" not in h:
            # Uç kendi (yine default-src 'none' tabanlı) politikasını verdiyse o kalır: ör. raporun satır içi stili.
            h["Content-Security-Policy"] = _API_CSP
        if request.url.path.startswith("/api/"):
            # Kişisel veri içeren yanıtlar ara belleklerde kalmasın.
            h.setdefault("Cache-Control", "no-store")
        if get_settings().is_production:
            h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response


MAX_BODY_BYTES = 4 * 1024 * 1024  # en büyük istek: toplu içe aktarma (≤ 2 MB dosya, base64)


class BodySizeLimitMiddleware:
    """
    İstek gövdesi sınırı (Caddy'nin 25 MB sınırının altında, API'ye özgü). Content-Length büyükse hemen 413;
    başlık yoksa ya da yanlışsa gövde okunurken sayılır ve sınır aşılınca 413 döner.
    """

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        length = dict(scope.get("headers") or []).get(b"content-length")
        if length is not None:
            try:
                too_big = int(length) > self.max_bytes
            except ValueError:
                too_big = True
            if too_big:
                await self._reject(send)
                return
        chunks, total, more = [], 0, True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                break
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                await self._reject(send)
                return
            chunks.append(body)
            more = message.get("more_body", False)
        buffered = {"type": "http.request", "body": b"".join(chunks), "more_body": False}
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return buffered
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(send) -> None:
        import json

        body = json.dumps({"error": {"code": "common.payload_too_large", "message": "Payload too large",
                                     "details": {}, "request_id": ""}}).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                                (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": body})
