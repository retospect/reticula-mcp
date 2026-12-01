"""The MCP server: tool registration, auth wiring, error rendering.

The tools are five, ``get``, ``create``, ``destroy``, ``share`` and
``search``, over one dispatcher (``mcp-dispatch``, hosted through ``host.py``): a
call names a path, ``<package>/<action>``, and the action's arguments; a
search names none. The actions are published by plugins; the shipped
plugin (``plugins/reticula``) names the lane packages' plain sync handlers
``handler(conn, viewer, **params) -> str`` in ``graph.handlers``,
``search.handlers`` and ``content.handlers``, which are the actions
themselves and are looked up at call time. The tools, the paths and their
arguments are the public contract.

Per call: resolve the viewer from the bearer token, open ONE database
transaction, run the handler in a worker thread, commit on success, roll back
and render ``[error:<Code>] ...`` on :class:`ReticulaError`.
"""

from __future__ import annotations

import contextlib
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

import anyio.to_thread
import psycopg.errors
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from reticula_mcp import (
    __version__,
    accounts,
    activity,
    connection,
    host,
    keystore,
    permissions,
)
from reticula_mcp.auth import account_web, build_auth, throttle
from reticula_mcp.config import Settings, parse_rate
from reticula_mcp.context import access_token_from_context, viewer_for_token
from reticula_mcp.db.pool import Conn, Database
from reticula_mcp.errors import INTERNAL, RATE_LIMITED, UNAVAILABLE, ReticulaError
from reticula_mcp.format.text import refuse_unstorable
from reticula_mcp.readlimit import Deadline, ReadLimits, ReadRefused, deadline
from reticula_mcp.requestlog import RequestLog
from reticula_mcp.seams import AuthWiring
from reticula_mcp.search import handles
from reticula_mcp.search import hooks as search_hooks
from reticula_mcp.web import pages as web_pages

log = logging.getLogger("reticula_mcp")

MCP_PATH = "/mcp"

# /healthz answers from the last database ping for this long, good or bad, so
# repeated requests do not each take a connection.
HEALTH_CACHE_SECONDS = 2.0


def _now() -> float:
    return time.monotonic()


#: What a client is told when it connects (host.py).
INSTRUCTIONS = host.INSTRUCTIONS


def _transport_security(settings: Settings) -> TransportSecuritySettings:
    hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    origins = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
    if settings.public_url:
        parts = urlsplit(settings.public_url)
        hosts.append(parts.netloc)
        origins.append(f"{parts.scheme}://{parts.netloc}")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=origins,
    )


#: How long a read waits for a place among the reads of its account.
READ_WAIT_SECONDS = 10.0


def _wait_text(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    return f"{round(seconds / 3600)} h"


def _timeout_error(db: Database) -> ReticulaError:
    """What a statement cancelled by the server's time limit looks like to the caller."""
    limit = db.statement_timeout
    took = f"longer than {limit:g} s" if limit else "too long"
    return ReticulaError(UNAVAILABLE, f"the request took {took} and was stopped")


def create_mcp(settings: Settings, db: Database) -> tuple[FastMCP, AuthWiring]:
    """Build the FastMCP instance with every tool registered."""
    wiring = build_auth(settings, db)
    if not wiring.protects_mcp():
        raise RuntimeError("the auth seam returned no way to authenticate MCP calls")
    mcp = FastMCP(
        "reticula",
        instructions=INSTRUCTIONS,
        auth=wiring.settings,
        token_verifier=wiring.token_verifier,
        auth_server_provider=wiring.provider,
        host=settings.host,
        port=settings.port,
        streamable_http_path=MCP_PATH,
        stateless_http=settings.stateless_http,
        transport_security=_transport_security(settings),
    )

    # FastMCP has no version parameter; without this clients are told the SDK's.
    mcp._mcp_server.version = __version__

    # Every tool is registered with structured_output=False: the tools answer in
    # text. Otherwise FastMCP derives an output schema from `-> str` and clients
    # hand the model a JSON-escaped {"result": "..."} instead of the lines.
    write_limit, write_window = parse_rate(settings.write_rate)
    # the tools that only read, per account, in this process (readlimit.py)
    read_limits = ReadLimits(
        settings.read_rate, settings.read_concurrency, wait=READ_WAIT_SECONDS
    )

    # the person's own activity log (activity.py); None when switched off
    activity_log = activity.create(db, settings.activity_days)

    def read_refused(refused: ReadRefused) -> ReticulaError:
        """The same form as the write limit's line."""
        if refused.wait is None:
            return ReticulaError(
                RATE_LIMITED,
                f"read limit reached ({settings.read_concurrency} at once);"
                " try again in a moment",
            )
        return ReticulaError(
            RATE_LIMITED,
            f"read limit reached ({settings.read_rate});"
            f" try again in {_wait_text(refused.wait)}",
        )

    def limit_writes(conn: Conn, account_id: int) -> None:
        """Count one write for the account, or refuse with the time to wait.

        Runs in a transaction of its own: a write that fails counts too.
        """
        subject = str(account_id)
        kind = throttle.WRITE_ACCOUNT
        throttle.trim(conn, kind, subject, write_window)
        if throttle.acquire(conn, kind, subject, write_limit, write_window):
            return
        wait = throttle.seconds_until_free(
            conn, kind, subject, write_limit, write_window
        )
        again = (
            f"try again in {_wait_text(wait)}"
            if wait is not None
            else "writing is switched off on this instance"
        )
        raise ReticulaError(
            RATE_LIMITED, f"write limit reached ({settings.write_rate}); {again}"
        )

    async def run(
        ctx: Context, handler: Callable[..., str], *, write: bool = False, **params: Any
    ) -> str:
        token = access_token_from_context(ctx)

        def work() -> str:
            stopped: Deadline | None = None
            outcome = INTERNAL  # what a call that ends in any other way was
            try:
                # NUL and lone surrogates cannot be stored: refused here for
                # every call. The `q` of a search cleans them out itself.
                refuse_unstorable(
                    **{
                        k: v
                        for k, v in params.items()
                        if k != "q" and isinstance(v, (str, list))
                    }
                )
                if write:
                    # counted in its own transaction: a write that fails
                    # still counts
                    with db.connection() as tconn:
                        limit_writes(tconn, viewer_for_token(tconn, token).id)
                # A read waits for its place before it takes a connection
                # from the pool, and is bounded in time (readlimit.py).
                subject = token.subject if token is not None else None
                limited = (
                    read_limits.read(subject)
                    if not write and subject
                    else contextlib.nullcontext()
                )
                # which connection the call came through (connection.py);
                # what a write wrote is embedded after its commit (hooks.py)
                with (
                    limited,
                    search_hooks.after_commit(db, enabled=write),
                    connection.during(token.claims if token else None),
                    db.connection() as conn,
                ):
                    viewer = viewer_for_token(conn, token)
                    # words after ids, when this connection has them on
                    with handles.during(conn, viewer):
                        if write:
                            # under a share lock on the account row: a delete
                            # of the account waits for this write, or this
                            # write finds the account gone (accounts.py)
                            accounts.lock_for_write(conn, viewer)
                            answer = handler(conn, viewer, **params)
                        else:
                            # A tool that only reads asks once who reads which
                            # hubs. A tool that writes never does: see
                            # permissions.read_call.
                            with (
                                deadline(conn, settings.read_seconds) as stopped,
                                permissions.read_call(),
                            ):
                                answer = handler(conn, viewer, **params)
                    outcome = "ok"
                    return answer
            except ReadRefused as refused:
                outcome = RATE_LIMITED
                return read_refused(refused).render()
            except ReticulaError as exc:
                outcome = exc.code
                return exc.render()
            except psycopg.errors.QueryCanceled:
                outcome = UNAVAILABLE
                if stopped is not None and stopped.fired:
                    return ReticulaError(
                        UNAVAILABLE,
                        f"the request took longer than {stopped.seconds:g} s"
                        " and was stopped",
                    ).render()
                return _timeout_error(db).render()
            except Exception:
                outcome = INTERNAL  # also when the commit at the end failed
                log.exception("tool %s failed", getattr(handler, "__name__", "?"))
                return ReticulaError(
                    INTERNAL,
                    "something went wrong on the server",
                    hint="try again later",
                ).render()
            finally:
                if activity_log is not None and token is not None:
                    note_activity(token, handler, params, outcome)

        def note_activity(
            token: Any,
            handler: Callable[..., str],
            params: dict[str, Any],
            outcome: str,
        ) -> None:
            """One row for the person's activity log: a put on a queue, nothing
            else (activity.py). Never raises."""
            try:
                if not (token.subject or "").isdigit() or activity_log is None:
                    return  # nobody signed in: nothing to log
                activity_log.record(
                    int(token.subject),
                    (token.claims or {}).get(connection.CLAIM),
                    token.client_id,
                    getattr(handler, "__name__", "?"),
                    outcome,
                    tuple(
                        v[: activity.REF_MAX]
                        for v in (params.get(k) for k in activity.REF_PARAMS)
                        if isinstance(v, str) and v
                    ),
                )
            except Exception:
                pass

        return await anyio.to_thread.run_sync(work)

    health: dict[str, Any] = {"at": None, "ok": False}
    health_lock = anyio.Lock()

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request) -> Response:
        # One event loop runs this; the lock keeps requests that arrive during
        # a ping from each starting another.
        async with health_lock:
            if health["at"] is None or _now() - health["at"] >= HEALTH_CACHE_SECONDS:
                health["ok"] = await anyio.to_thread.run_sync(db.ping)
                health["at"] = _now()
            ok = health["ok"]
        return JSONResponse(
            {"status": "ok" if ok else "unavailable", "version": __version__},
            status_code=200 if ok else 503,
        )

    # The tools: get, create, destroy and share, one per risk level, and the
    # search, over one dispatcher (mcp-dispatch). What they can be asked is what
    # the installed plugins publish; the shipped one is plugins/reticula. A
    # plugin is loaded when it is first used (host.dispatch).
    host.register(mcp, run)
    return mcp, wiring


def build_app(settings: Settings, db: Database | None = None) -> Starlette:
    """The ASGI app: MCP at ``/mcp``, ``/healthz``, plus whatever the auth lane adds.

    Pass ``db`` to share a pool (tests); otherwise one is created from
    ``settings`` and closed when the app shuts down.
    """
    owned = db is None
    # private keys are encrypted with a secret held outside the database
    if settings.key_file is not None:
        keystore.configure(settings.key_file)
    if not keystore.is_configured():
        keystore.configure(None)  # refuses: no start without the secret
    database = db or Database(settings.require_database_url())
    mcp, wiring = create_mcp(settings, database)
    app = mcp.streamable_http_app()
    # a path is served as asked or not at all: no redirect to its other form
    app.router.redirect_slashes = False
    app.router.routes[0:0] = [
        *wiring.routes,
        *web_pages.routes(settings, database),
        *account_web.routes(settings, database),
    ]
    for mw in wiring.middleware:
        app.add_middleware(mw.cls, *mw.args, **mw.kwargs)
    # Added last, so outermost: it also sees what the sign-in layer refuses.
    app.add_middleware(RequestLog, settings=settings)

    inner = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: Starlette) -> AsyncIterator[Any]:
        database.open()
        search_hooks.on_server_start(settings, database)
        await anyio.to_thread.run_sync(activity.start, database)
        try:
            async with inner(a) as state:
                yield state
        finally:
            # before the pool closes: what is queued is written first
            await anyio.to_thread.run_sync(activity.stop, database)
            search_hooks.on_server_stop()
            if owned:
                database.close()

    app.router.lifespan_context = lifespan
    return app
