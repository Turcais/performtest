"""İstek kimliği, istemci IP'si ve güvenlik başlıkları."""
from __future__ import annotations

import ipaddress
import re
import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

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

        response = await call_next(request)

        h = response.headers
        h["X-Request-ID"] = request.state.request_id
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        if not request.url.path.startswith(("/api/docs", "/api/redoc")):
            h["Content-Security-Policy"] = _API_CSP
        if request.url.path.startswith("/api/"):
            # Kişisel veri içeren yanıtlar ara belleklerde kalmasın.
            h.setdefault("Cache-Control", "no-store")
        if get_settings().is_production:
            h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response
