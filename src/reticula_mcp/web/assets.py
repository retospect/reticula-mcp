"""Public, fixed assets. Request paths never select a package file."""

from __future__ import annotations

import hashlib
from importlib import resources

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

_WEB = resources.files("reticula_mcp.web")
_CSS = (_WEB / "site.css").read_bytes()
STYLE_URL = f"/static/site.css?v={hashlib.sha256(_CSS).hexdigest()[:12]}"


def routes(headers: dict[str, str]) -> list[Route]:
    cached = {**headers, "Cache-Control": "public, max-age=3600"}

    def fixed(path: str, data: bytes, media_type: str) -> Route:
        async def endpoint(request: Request) -> Response:
            return Response(data, media_type=media_type, headers=cached)

        return Route(path, endpoint=endpoint, methods=["GET", "HEAD"])

    def icon(size: int, path: str | None = None) -> Route:
        name = f"reticule-{size}.png"
        return fixed(path or f"/static/{name}", (_WEB / name).read_bytes(), "image/png")

    return [
        fixed("/static/site.css", _CSS, "text/css"),
        fixed("/favicon.ico", (_WEB / "favicon.ico").read_bytes(), "image/x-icon"),
        fixed(
            "/site.webmanifest",
            (_WEB / "site.webmanifest").read_bytes(),
            "application/manifest+json",
        ),
        icon(32),
        icon(180, "/apple-touch-icon.png"),
        icon(192),
        icon(512),
    ]
