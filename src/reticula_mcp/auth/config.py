"""Tunables of the authorization server (constants, plus one optional env var)."""

from __future__ import annotations

import re
from datetime import timedelta
from urllib.parse import urlsplit

from reticula_mcp import accounts
from reticula_mcp.config import Settings, parse_rate

#: The one scope. Access is all-or-nothing per connected assistant.
SCOPE = "mcp"

ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=30)  # slides: every rotation issues a fresh window
CODE_TTL = timedelta(minutes=2)
PENDING_TTL = timedelta(minutes=15)  # how long the sign-in page stays valid

MAX_REGISTER_BODY = 16 * 1024
MAX_FORM_BODY = 8 * 1024
MAX_REDIRECT_URIS = 10
MAX_URI_LENGTH = 2048
MAX_STATE_LENGTH = 2048
MAX_PENDING_PER_CLIENT = 500
#: Parked requests of one client whose sign-in page was never opened.
MAX_UNOPENED_PER_CLIENT = 5_000
MAX_PENDING_PER_ADDRESS = 100
CLIENT_NAME_LENGTH = 100

MIN_PASSWORD_LENGTH = accounts.MIN_PASSWORD_LENGTH
MAX_PASSWORD_LENGTH = accounts.MAX_PASSWORD_LENGTH
MAX_HANDLE_LENGTH = 32
MAX_EMAIL_LENGTH = 254

#: Failed sign-ins inside FAILURE_WINDOW that lock sign-in for the key.
FAILURES_PER_EMAIL = 6
FAILURES_PER_IP = 30
FAILURE_WINDOW = timedelta(minutes=15)
#: Failed sign-ins for one e-mail address, from all addresses together, in
#: EMAIL_CEILING_WINDOW, above which each further attempt is answered late:
#: 2 ** (failures over the ceiling) seconds, at most EMAIL_DELAY_MAX. Never a
#: lockout: the right password still signs in after the wait.
EMAIL_CEILING = 20
EMAIL_CEILING_WINDOW = timedelta(hours=1)
EMAIL_DELAY_MAX = 30


def register_rate(settings: Settings) -> tuple[int, int]:
    """Client registrations allowed per address and window (count, seconds)."""
    return parse_rate(settings.register_rate)


DEFAULT_KNOWN_CLIENTS = ("claude.ai", "claude.com")


def host_allowed(settings: Settings, host: str) -> bool:
    """May a connector whose redirect URI is on ``host`` (https) register and
    sign in? With RETICULA_REGISTRATION=known (the default) only a known
    client's host or a host below it; with open, any."""
    if getattr(settings, "registration", "known") == "open":
        return True
    host = host.lower().rstrip(".")
    return any(host == k or host.endswith("." + k) for k in known_clients(settings))


def known_clients(settings: Settings) -> tuple[str, ...]:
    """Hosts the sign-in page treats as familiar assistant front ends.

    ``Settings.known_clients`` (``RETICULA_KNOWN_CLIENTS``) when the field
    exists, else the built-in default.
    """
    found = getattr(settings, "known_clients", DEFAULT_KNOWN_CLIENTS)
    return tuple(h.lower() for h in found)


# Like Precis, offer an explicit public ID for clients with a manual setup
# dialog. Only the listed HTTPS destinations may receive codes for these IDs.
PUBLIC_CLIENTS = {
    "reticule-claude": ("Claude", ("https://claude.ai/api/mcp/auth_callback",)),
    "reticule-perplexity": (
        "Perplexity",
        (
            "https://www.perplexity.ai/rest/connections/oauth_callback",
            "https://enterprise.perplexity.ai/rest/connections/oauth_callback",
        ),
    ),
}


# Fixed browser returns used by local Antigravity and VS Code with dynamic
# registration. Opting into these hosts does not include other paths or subdomains.
EDITOR_CALLBACKS = {
    "antigravity.google": "https://antigravity.google/oauth-callback",
    "vscode.dev": "https://vscode.dev/redirect",
}


def callback_allowed(settings: Settings, uri: str) -> bool:
    """Restrict the additional hosted connectors to their callback routes."""
    host = (urlsplit(uri).hostname or "").lower().rstrip(".")
    if not host_allowed(settings, host):
        return False
    if settings.registration == "open":
        return True
    for domain, callback in EDITOR_CALLBACKS.items():
        if host == domain or host.endswith("." + domain):
            return uri == callback
    if host == "perplexity.ai" or host.endswith(".perplexity.ai"):
        return uri in PUBLIC_CLIENTS["reticule-perplexity"][1]
    if host == "chatgpt.com" or host.endswith(".chatgpt.com"):
        return uri == "https://chatgpt.com/connector_platform_oauth_redirect" or bool(
            re.fullmatch(r"https://chatgpt[.]com/connector/oauth/[A-Za-z0-9_-]+", uri)
        )
    return True
