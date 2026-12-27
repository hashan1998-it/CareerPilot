"""Request checks for a localhost app that any website in the browser could try to reach."""

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from careerpilot.config import Config
from careerpilot.errors import error_response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
RESPONSE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class LocalOnlyMiddleware:
    """Blocks DNS rebinding (wrong Host) and cross-site writes (wrong Origin)."""

    def __init__(self, app: ASGIApp, config: Config) -> None:
        self.app = app
        self.config = config

    def _rejection(self, method: str, headers: Headers) -> str | None:
        if headers.get("host", "").lower() not in self.config.allowed_hosts:
            return "This address is not allowed."
        if method in SAFE_METHODS:
            return None
        origin = headers.get("origin")
        if origin is not None:
            allowed = origin in self.config.allowed_origins
        else:
            allowed = headers.get("sec-fetch-site", "none") in {"same-origin", "none"}
        return None if allowed else "Requests from other sites are not allowed."

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                for name, value in RESPONSE_HEADERS.items():
                    response_headers[name] = value
            await send(message)

        reason = self._rejection(scope["method"], Headers(scope=scope))
        if reason:
            await error_response(403, "forbidden", reason)(scope, receive, send_with_headers)
            return
        await self.app(scope, receive, send_with_headers)
