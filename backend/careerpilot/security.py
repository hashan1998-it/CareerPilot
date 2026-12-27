"""Request checks for a localhost app that any website in the browser could try to reach."""

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from careerpilot.config import Config
from careerpilot.errors import error_response

MAX_BODY_BYTES = 11 * 1024 * 1024  # A little above the largest upload, a 10 MB CV.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# The sonner toast library adds this fixed stylesheet itself and cannot use a nonce.
# Upgrading sonner changes the hash; the browser tests then fail and print the new one.
# The second hash is empty text: sonner inserts its style tag before filling it.
SONNER_STYLES = (
    "'sha256-StEaX+se6YS7pqjzrzMIA0KaX9zF/8zAhvQXZAe5epY=' "
    "'sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU='"
)


def content_security_policy(nonce: str | None = None) -> str:
    """Scripts must be our own files. Inline styles need the page's nonce or a known hash."""
    styles = f"'self' {SONNER_STYLES}" + (f" 'nonce-{nonce}'" if nonce else "")
    return (
        f"default-src 'self'; style-src {styles}; img-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )


RESPONSE_HEADERS = {
    "Content-Security-Policy": content_security_policy(),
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
                    response_headers.setdefault(name, value)
            await send(message)

        reason = self._rejection(scope["method"], Headers(scope=scope))
        if reason:
            await error_response(403, "forbidden", reason)(scope, receive, send_with_headers)
            return
        # Check the size before anything is written to a temporary file.
        headers = Headers(scope=scope)
        length = headers.get("content-length", "0")
        if "transfer-encoding" in headers or not length.isdigit():
            error = error_response(411, "length_required", "The size of the request is missing.")
            await error(scope, receive, send_with_headers)
            return
        if int(length) > MAX_BODY_BYTES:
            error = error_response(413, "too_large", "Choose a file smaller than 10 MB.")
            await error(scope, receive, send_with_headers)
            return
        await self.app(scope, receive, send_with_headers)
