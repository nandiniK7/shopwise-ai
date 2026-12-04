"""HTTP hardening: request-body size limits and security response headers.

Both are *pure ASGI* middlewares (like ``RequestContextMiddleware``): responses
stream through untouched and nothing is buffered.

* :class:`BodySizeLimitMiddleware` rejects bodies above a limit with ``413``
  before the application parses them: a declared ``Content-Length`` is checked
  up front, and chunked or lying clients are cut off while streaming. Without
  it, a JSON endpoint would read a body of any size into memory before
  Pydantic's length limits ever run. The OCR upload route gets its own (larger)
  limit; ``app/ocr/upload.py`` still enforces the exact image limit.
* :class:`SecurityHeadersMiddleware` adds defensive headers to every API
  response (Security Review F-02): no MIME sniffing, no framing, no referrer,
  no caching of personal data, a deny-all CSP for JSON, and HSTS in production.
"""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import error_body

# Interactive API docs (Swagger UI) load scripts from a CDN, so they get no CSP here.
_DOCS_PATHS = ("/api/v1/docs",)
_HSTS = b"max-age=63072000; includeSubDomains"


class BodySizeLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_bytes: int,
        upload_paths: tuple[str, ...] = (),
        max_upload_bytes: int = 0,
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.upload_paths = upload_paths
        self.max_upload_bytes = max_upload_bytes

    def _limit_for(self, path: str) -> int:
        if any(path.startswith(prefix) for prefix in self.upload_paths):
            return self.max_upload_bytes
        return self.max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit_for(scope.get("path", ""))

        declared = None
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    await _send_error(send, 400, "invalid_request", "Invalid Content-Length.")
                    return
        if declared is not None and declared > limit:
            await _send_too_large(send, limit)
            return

        received = 0
        response_started = False
        rejected = False

        async def limited_receive() -> Message:
            nonlocal received, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # Answer 413 ourselves, then tell the app the client went away:
                    # it stops reading, and whatever it tries to send is dropped.
                    # (Raising here would be caught by the framework's body parser
                    # and turned into a generic 400.)
                    rejected = True
                    if not response_started:
                        await _send_too_large(send, limit)
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if rejected:
                return  # a 413 was already sent
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        await self.app(scope, limited_receive, guarded_send)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_docs = scope.get("path", "").startswith(_DOCS_PATHS)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}

                def add(name: bytes, value: bytes) -> None:
                    if name not in present:
                        headers.append((name, value))

                add(b"x-content-type-options", b"nosniff")
                add(b"x-frame-options", b"DENY")
                add(b"referrer-policy", b"no-referrer")
                # API responses carry personal data (lists, budgets): never cache them.
                add(b"cache-control", b"no-store")
                if not is_docs:
                    add(b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")
                if self.hsts:
                    add(b"strict-transport-security", _HSTS)
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


async def _send_too_large(send: Send, limit: int) -> None:
    await _send_error(
        send,
        413,
        "payload_too_large",
        f"The request body must be at most {max(1, limit // 1024)} KB.",
    )


async def _send_error(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps(error_body(code, message)).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
