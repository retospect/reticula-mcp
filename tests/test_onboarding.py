"""Onboarding once per connection: the first ``start`` of a connection points
to the how-to guide on using Reticula as the person's memory; later ones do
not. A connection is a connector sign-in (its grant) or a minted token. The
guide is a skill of the shipped plugin (up to 0.5.0 it was an instruction
note, and the pointer named its id)."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest
from mcp_dispatch import Bound

from reticula_mcp import accounts, connection, host
from reticula_mcp.accounts import Account
from reticula_mcp.content import hooks as content_hooks
from reticula_mcp.content.handlers import ONBOARDING_GUIDE, start
from reticula_mcp.db import connect
from reticula_mcp.db.pool import Conn
from tests.auth_support import Assistant, run_mcp, start_live
from tests.helpers import as_call

POINTER = re.compile(
    r"^First time on this connection: read the instruction"
    r' (get \{"path": "skill/get", "name": "([a-z-]+)"\})'
    r" and follow it once\.$",
    re.M,
)
LINE = (
    "First time on this connection: read the instruction"
    ' get {"path": "skill/get", "name": "use-reticula-as-memory"}'
    " and follow it once."
)
TITLE = "How to make Reticula the person's memory in every conversation"


@pytest.fixture
def shipped(conn: Conn) -> None:
    accounts.ensure_system_account(conn)
    content_hooks.on_migrated(conn)


def test_no_connection_no_line_and_nothing_written(
    conn: Conn, make_account: Callable[..., Account], shipped: None
) -> None:
    ana = make_account(handle="ana")
    assert not POINTER.search(start(conn, ana))
    assert (
        conn.execute("SELECT count(*) AS n FROM onboarding_shown").fetchone()["n"] == 0
    )


def test_the_first_start_of_a_connection_points_to_the_guide(
    conn: Conn, make_account: Callable[..., Account], shipped: None
) -> None:
    ana = make_account(handle="ana")
    with connection.during({"connection": "grant:abc"}):
        first = start(conn, ana)
        again = start(conn, ana)
    found = POINTER.search(first)
    assert found, first
    assert found.group(0) == LINE and found.group(2) == ONBOARDING_GUIDE
    assert not POINTER.search(again)
    lines = first.splitlines()
    assert lines[lines.index(LINE) + 1].startswith("next: ")
    # the line names a call that is accepted as it stands and that answers
    # with the guide, which is also found by the search for skills
    registry = host.build_registry()
    ((tool, arguments),) = registry.example_calls(LINE)
    bound = registry.resolve(tool, arguments)
    assert isinstance(bound, Bound) and bound.action.path == "skill/get"
    guide = bound.run(host.Call(conn, ana))
    assert guide.splitlines()[0] == f"# {TITLE}"
    # it is pointed to and not listed among the guides, in the first start
    # and in every later one
    assert not any(ln.startswith(f"- {ONBOARDING_GUIDE}: ") for ln in lines)
    assert f"- {ONBOARDING_GUIDE}: " not in again
    asked = registry.resolve("search", {"q": "memory", "t": "skill"})
    assert isinstance(asked, Bound)
    assert asked.run(host.Call(conn, ana)).startswith(f"- {ONBOARDING_GUIDE} (")
    # no instruction note stands behind it any more
    assert (
        conn.execute(
            "SELECT count(*) AS n FROM node WHERE kind = 'instruction' AND title = %s",
            (TITLE,),
        ).fetchone()["n"]
        == 0
    )
    # every other line of start is what it is without the pointer
    assert [ln for ln in lines if ln != LINE] == again.splitlines()
    assert len(lines) <= 60


def test_each_connection_is_onboarded_once(
    conn: Conn, make_account: Callable[..., Account], shipped: None
) -> None:
    ana = make_account(handle="ana")
    for key in ("grant:abc", "token:7"):
        with connection.during({"connection": key}):
            assert POINTER.search(start(conn, ana)), key
            assert not POINTER.search(start(conn, ana)), key
    rows = conn.execute(
        "SELECT connection, account_id FROM onboarding_shown ORDER BY connection"
    ).fetchall()
    assert [(r["connection"], r["account_id"]) for r in rows] == [
        ("grant:abc", ana.id),
        ("token:7", ana.id),
    ]


def test_the_pointer_needs_no_shipped_note(
    conn: Conn, make_account: Callable[..., Account]
) -> None:
    """The guide comes with the plugin: on a database that the content hook
    has not seeded the first ``start`` of a connection points to it all the
    same."""
    ana = make_account(handle="ana")
    with connection.during({"connection": "grant:abc"}):
        assert LINE in start(conn, ana).splitlines()
        assert not POINTER.search(start(conn, ana))


def test_without_the_guide_nothing_is_shown_or_written(
    conn: Conn,
    make_account: Callable[..., Account],
    shipped: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An installation whose plugins do not ship the guide: no pointer to a
    guide that cannot be read, and the connection is not marked as onboarded."""
    others = [pair for pair in host.guides() if pair[0] != ONBOARDING_GUIDE]
    assert len(others) == len(host.guides()) - 1
    ana = make_account(handle="ana")
    with monkeypatch.context() as patched:
        patched.setattr(host, "guides", lambda: others)
        with connection.during({"connection": "grant:abc"}):
            assert not POINTER.search(start(conn, ana))
    assert (
        conn.execute("SELECT count(*) AS n FROM onboarding_shown").fetchone()["n"] == 0
    )
    # with the guide back, the same connection is onboarded
    with connection.during({"connection": "grant:abc"}):
        assert POINTER.search(start(conn, ana))


def test_the_key_of_a_connection() -> None:
    assert connection.key(grant_id="g1", token_id=5) == "grant:g1"
    assert connection.key(grant_id=None, token_id=5) == "token:5"
    assert connection.key(grant_id="", token_id=None) is None
    assert connection.current() is None
    with connection.during({"connection": 3}):  # not a string: no connection
        assert connection.current() is None


def test_through_the_server_a_sign_in_and_a_minted_token(fresh_db_url: str) -> None:
    """A connector sign-in sees the pointer once, also after its tokens are
    refreshed (same grant); a minted token of the same account is another
    connection and sees it once too."""
    with connect(fresh_db_url) as conn:
        accounts.ensure_system_account(conn)
        content_hooks.on_migrated(conn)
        ana = accounts.create_account(
            conn, "ana@example.com", "correct horse battery staple", "ana"
        )
        minted = accounts.mint_token(conn, ana, "laptop")
        conn.commit()

    async def call_start(session, init):
        result = await session.call_tool(*as_call("start", {}))
        return result.content[0].text

    with start_live(fresh_db_url) as live:
        a = Assistant(live)
        tokens = a.connect("signin", "ana@example.com")
        assert POINTER.search(run_mcp(live, tokens["access_token"], call_start))
        assert not POINTER.search(run_mcp(live, tokens["access_token"], call_start))
        assert a.refresh().status_code == 200
        assert not POINTER.search(run_mcp(live, a.tokens["access_token"], call_start))
        assert POINTER.search(run_mcp(live, minted, call_start))
        assert not POINTER.search(run_mcp(live, minted, call_start))
        rows = live.sql("SELECT connection FROM onboarding_shown ORDER BY connection")
        kinds = sorted(r["connection"].split(":")[0] for r in rows)
        assert kinds == ["grant", "token"]
        a.close()
