"""The frame of every public page, and the headers it is sent with."""

from __future__ import annotations

from html import escape

from starlette.responses import HTMLResponse, Response

from reticula_mcp.web.assets import STYLE_URL

#: No frames, forms or third-party resources. Only the Connect page adds
#: a script-src, limited to a hash of the clipboard helper.
CSP = (
    "default-src 'none'; style-src 'self'; img-src 'self'; manifest-src 'self';"
    " base-uri 'none';"
    " form-action 'none'; frame-ancestors 'none'"
)
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
REPO = "https://github.com/retospect/reticula-mcp"
HOME = "https://reticule.tech"

NAV = (
    ("/", "Reticule"),
    ("/connect", "Connect"),
    ("/hubs", "Public hubs"),
    ("/tools", "Skills & tools"),
    ("/results", "How well it works"),
    ("/account", "Account"),
)


def e(text: object) -> str:
    """Escaped for text and for attribute values in double quotes."""
    return escape(str(text), quote=True)


def page(title: str, body: str, *, path: str) -> str:
    """A whole page. ``body`` is HTML this package wrote; anything from the
    database in it was escaped with :func:`e` where it was put in."""
    links = " ".join(
        f'<a href="{e(href)}"{' aria-current="page"' if href == path else ""}>'
        f"{e(label)}</a>"
        for href, label in NAV
    )
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{e(title)}</title>\n"
        '<link rel="icon" href="/static/reticule-32.png" sizes="32x32" type="image/png">\n'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png" sizes="180x180">\n'
        '<link rel="manifest" href="/site.webmanifest">\n'
        f'<link rel="stylesheet" href="{STYLE_URL}">\n</head>\n<body>\n'
        f"<nav>{links}</nav>\n<main>\n{body}\n</main>\n"
        f'<footer><a href="{HOME}">reticule.tech</a>'
        '<a href="/slides">Slides</a><a href="/vision">Future features</a>'
        '<a href="/privacy">Privacy</a>'
        f'<a href="{REPO}">Reticule on GitHub</a>'
        f'<a href="{HOME}/reticule-source.tar.gz">Source for this build</a>'
        "AGPL-3.0-or-later</footer>\n"
        "</body>\n</html>\n"
    )


def respond(
    text: str, *, cache_seconds: int = 300, status: int = 200, no_cache: bool = False
) -> Response:
    headers = dict(HEADERS)
    headers["Cache-Control"] = (
        "no-cache" if no_cache else f"public, max-age={cache_seconds}"
    )
    return HTMLResponse(text, status_code=status, headers=headers)
