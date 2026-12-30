"""A call made from a shell: ``uv run mcp-dispatch call ...`` hands every
action what ``host.shell()`` yields (``[tool.mcp-dispatch] call`` in
``pyproject.toml``). The account is the one ``RETICULA_AS`` names, the
database the one of ``RETICULA_DATABASE_URL``; one call is one transaction,
committed when the action answers and rolled back when it refuses.

Also here: the ``Dispatch`` of the process, which is built once.

The private keys of the suite are encrypted (conftest.py), and the process is
set up for that before any test runs, so ``RETICULA_KEY_FILE`` stays as it is.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp_dispatch import Bound, Dispatch, DispatchError
from mcp_dispatch import cli as dispatch_cli

from reticula_mcp import accounts, host, keystore
from reticula_mcp.accounts import Account
from reticula_mcp.db import connect
from reticula_mcp.errors import ReticulaError
from reticula_mcp.search import handlers as search_handlers
from tests.conftest import PASSWORD, TEST_KEY_FILE

ROOT = Path(__file__).parent.parent
REGISTRY = host.build_registry()
ADDRESS = re.compile(r"ret:p[a-z2-7]{26}/[0-9a-f-]{36}")


@pytest.fixture
def db(fresh_db_url: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """A database with the accounts of Ada and Ben, named to a shell by its
    environment; nobody is named as the caller yet."""
    with connect(fresh_db_url) as conn:
        accounts.create_account(conn, "ada@example.com", PASSWORD, "ada")
        accounts.create_account(conn, "ben@example.com", PASSWORD, "ben")
    monkeypatch.setenv("RETICULA_DATABASE_URL", fresh_db_url)
    monkeypatch.delenv(host.AS, raising=False)
    return fresh_db_url


def run(call: host.Call, tool: str, **arguments: Any) -> str:
    found = REGISTRY.resolve(tool, arguments)
    assert isinstance(found, Bound)
    return found.run(call)


def account(db: str, handle: str) -> Account:
    with connect(db) as conn:
        found = accounts.get_account_by_handle(conn, handle)
    assert found is not None
    return found


def notes(db: str) -> list[dict[str, Any]]:
    """Every note there is, as another connection sees it: what is committed."""
    with connect(db) as conn:
        return conn.execute(
            "SELECT n.address, n.title, n.text, a.handle FROM node n"
            " JOIN account a ON a.person_id = n.author"
            " WHERE n.kind = 'note' ORDER BY n.id"
        ).fetchall()


# -------------------------------------------------------------- host.shell()


@pytest.mark.parametrize(
    ("named", "handle"),
    [("ada@example.com", "ada"), ("@ben", "ben"), ("  ada@example.com ", "ada")],
    ids=["by e-mail", "by handle", "with spaces around"],
)
def test_a_call_is_made_as_the_account_named_and_is_committed(
    db: str, monkeypatch: pytest.MonkeyPatch, named: str, handle: str
) -> None:
    monkeypatch.setenv(host.AS, named)
    with host.shell() as call:
        assert isinstance(call, host.Call)
        assert call.viewer.handle == handle
        reply = run(
            call, "create", path="reticula/put",
            text="Mira walks the dog at seven", title="Dog walking times",
        )  # fmt: skip
        found = ADDRESS.search(reply)
        assert found, reply
        # nobody else sees it before the call has answered
        assert notes(db) == []
    address = found.group(0)
    assert notes(db) == [
        {
            "address": address,
            "title": "Dog walking times",
            "text": "Mira walks the dog at seven",
            "handle": handle,
        }
    ]
    # a second connection reads it as the same account, and no other does
    with connect(db) as conn:
        me = account(db, handle)
        other = account(db, "ben" if handle == "ada" else "ada")
        assert "Mira walks the dog at seven" in search_handlers.get(
            conn, me, ref=address
        )
        with pytest.raises(ReticulaError) as hidden:
            search_handlers.get(conn, other, ref=address)
        assert hidden.value.code == "NotFound"
    # and so does the next call from the shell
    with host.shell() as call:
        assert "Dog walking times" in run(call, "search", q="dog walking")
        assert "Mira walks the dog at seven" in run(
            call, "get", path="reticula/get", ref=address[-8:]
        )


def test_each_call_has_a_connection_and_a_transaction_of_its_own(
    db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(host.AS, "ada@example.com")
    with host.shell() as first:
        run(first, "create", path="reticula/put", text="one")
        with host.shell() as second:
            assert second.conn is not first.conn
            # the first has not answered yet: the second does not see its note
            assert "one" not in run(second, "search", q="", t="note")
            run(second, "create", path="reticula/put", text="two")
        assert [n["text"] for n in notes(db)] == ["two"]
        assert second.conn.closed and not first.conn.closed
    assert sorted(n["text"] for n in notes(db)) == ["one", "two"]
    assert first.conn.closed


def test_a_refused_call_raises_the_refusal_and_leaves_nothing_behind(
    db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(host.AS, "ada@example.com")
    with connect(db) as conn:
        records_before = conn.execute("SELECT count(*) AS n FROM record").fetchone()
    with pytest.raises(DispatchError) as refused:
        with host.shell() as call:
            # written in the same transaction as what is refused after it
            reply = run(call, "create", path="reticula/put", text="not to stay")
            assert "not to stay" in run(call, "search", q="", t="note")
            run(
                call, "create", path="reticula/edit", ref="0123456789ab", text="x"
            )  # no such note
        pytest.fail("the block went on after the refusal")
    # the code, the message and the hint of the ReticulaError the action raised
    assert refused.value.code == "NotFound"
    cause = refused.value.__cause__
    assert isinstance(cause, ReticulaError)
    assert (refused.value.message, refused.value.hint) == (cause.message, cause.hint)
    assert refused.value.render().startswith("[error:NotFound] ")
    assert call.conn.closed
    # rolled back: the write before the refusal is gone
    assert notes(db) == []
    with connect(db) as conn:
        assert conn.execute("SELECT count(*) AS n FROM record").fetchone() == (
            records_before
        )
    # the next call starts clean
    with host.shell() as call:
        assert "not to stay" not in run(call, "search", q="", t="note")


def test_a_refusal_of_the_dispatcher_rolls_back_as_well(
    db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(host.AS, "@ada")
    with pytest.raises(DispatchError) as refused:
        with host.shell() as call:
            run(call, "create", path="reticula/put", text="not to stay")
            run(call, "get", path="skill/get", name="nope")
    assert refused.value.code == "NotFound"
    assert refused.value.message == "no skill is called 'nope'"
    assert notes(db) == []


def test_any_other_error_rolls_back_and_is_not_dressed_up(
    db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(host.AS, "@ada")
    with pytest.raises(ZeroDivisionError):
        with host.shell() as call:
            run(call, "create", path="reticula/put", text="not to stay")
            1 / 0  # noqa: B018
    assert call.conn.closed and notes(db) == []


@pytest.mark.parametrize("named", [None, "", "   "], ids=["unset", "empty", "blank"])
def test_without_an_account_named_no_call_is_made(
    db: str, monkeypatch: pytest.MonkeyPatch, named: str | None
) -> None:
    if named is not None:
        monkeypatch.setenv(host.AS, named)
    with pytest.raises(DispatchError) as refused:
        with host.shell():
            pytest.fail("a call was made as nobody")
    assert refused.value.render() == (
        "[error:BadInput] RETICULA_AS is not set: a call is made as an account\n"
        "next: RETICULA_AS=me@example.com uv run mcp-dispatch call get reticula/start"
    )
    assert host.AS == "RETICULA_AS"


@pytest.mark.parametrize(
    ("named", "code", "message"),
    [
        (
            "nobody@example.com",
            "NotFound",
            "no account is known as 'nobody@example.com'",
        ),
        ("@nobody", "NotFound", "no such person '@nobody'"),
        # an e-mail address is asked for as it is written: no handle without @
        ("ada", "NotFound", "no account is known as 'ada'"),
        # the instance's own account makes no calls
        ("@reticula", "Forbidden", "account is not available"),
    ],
    ids=["an unknown e-mail", "an unknown handle", "a bare handle", "the system"],
)
def test_a_name_that_is_nobodys_is_refused(
    db: str, monkeypatch: pytest.MonkeyPatch, named: str, code: str, message: str
) -> None:
    with connect(db) as conn:
        accounts.ensure_system_account(conn)
    monkeypatch.setenv(host.AS, named)
    with pytest.raises(DispatchError) as refused:
        with host.shell():
            pytest.fail(f"a call was made as {named}")
    assert (refused.value.code, refused.value.message) == (code, message)


@pytest.mark.parametrize(
    ("named", "code"),
    [("ada@example.com", "Forbidden"), ("@ada", "NotFound")],
    ids=["by e-mail", "by handle"],
)
def test_a_disabled_account_is_refused(
    db: str, monkeypatch: pytest.MonkeyPatch, named: str, code: str
) -> None:
    with connect(db) as conn:
        accounts.set_status(conn, account(db, "ada"), "disabled")
    monkeypatch.setenv(host.AS, named)
    with pytest.raises(DispatchError) as refused:
        with host.shell():
            pytest.fail("a call was made as a disabled account")
    assert refused.value.code == code
    # the other account is not touched by it
    monkeypatch.setenv(host.AS, "@ben")
    with host.shell() as call:
        assert call.viewer.handle == "ben"


def test_a_missing_setting_is_refused_with_its_hint(
    db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(host.AS, "ada@example.com")
    monkeypatch.delenv("RETICULA_DATABASE_URL")
    with pytest.raises(DispatchError) as refused:
        with host.shell():
            pytest.fail("a call was made without a database")
    assert refused.value.render() == (
        "[error:BadInput] RETICULA_DATABASE_URL is not set.\n"
        "next: e.g. postgresql://user:pass@localhost:5432/reticula"
    )


def test_a_shell_sets_the_keys_up_from_the_key_file(
    db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A process that has not read the key file yet reads the one that
    ``RETICULA_KEY_FILE`` names; without one no call is made."""
    monkeypatch.setenv(host.AS, "ada@example.com")
    monkeypatch.setattr(keystore, "_state", None)
    assert not keystore.is_configured()
    monkeypatch.delenv("RETICULA_KEY_FILE")
    with pytest.raises(DispatchError) as refused:
        with host.shell():
            pytest.fail("a call was made without the key file")
    assert refused.value.code == "BadInput"
    assert refused.value.message.startswith("RETICULA_KEY_FILE is not set")
    assert "reticula-mcp key init" in (refused.value.hint or "")
    monkeypatch.setenv("RETICULA_KEY_FILE", TEST_KEY_FILE)
    with host.shell() as call:
        # signed with the account's key, which the key file decrypts
        assert ADDRESS.search(run(call, "create", path="reticula/put", text="signed"))
    assert keystore.is_configured()
    assert [n["text"] for n in notes(db)] == ["signed"]


# ------------------------------------------------- the command line itself


@pytest.fixture
def shell(db: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """The repository root as the working directory, where ``pyproject.toml``
    names the host and what a call gets, and Ada as the caller."""
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv(host.AS, "ada@example.com")
    settings = dispatch_cli.settings()
    assert settings["host"] == "reticula_mcp.host:installed"
    assert settings["group"] == host.GROUP
    assert settings["call"] == "reticula_mcp.host:shell"
    assert dispatch_cli.gone(settings) == []
    return db


def test_the_command_line_writes_a_note_and_prints_its_id(
    shell: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = dispatch_cli.main(
        [
            "call",
            "create",
            "reticula/put",
            "text=Mira walks the dog at seven",
            "title=Dog walking times",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    (note,) = notes(shell)
    assert (note["title"], note["handle"]) == ("Dog walking times", "ada")
    assert note["address"] in out and f"{note['address'][-8:]} " in out
    assert not out.startswith("[error:")

    # read back by the id it printed, and found by the search, each in a
    # call of its own
    assert (
        dispatch_cli.main(
            ["call", "get", "reticula/get", f"ref={note['address'][-8:]}"]
        )
        == 0
    )
    assert "Mira walks the dog at seven" in capsys.readouterr().out
    assert dispatch_cli.main(["call", "search", "q=dog walking"]) == 0
    assert "Dog walking times" in capsys.readouterr().out
    # the call as an example writes it, its JSON
    assert (
        dispatch_cli.main(
            ["call", "get", '{"path": "skill/get", "name": "share-a-hub"}']
        )
        == 0
    )
    assert capsys.readouterr().out.startswith("# How to share a hub")


def test_the_command_line_prints_a_refusal_and_returns_1(
    shell: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A refused shell call includes the reason, retry advice and failure code."""
    # an id of the right form that is nobody's
    assert dispatch_cli.main(["call", "get", "reticula/get", "ref=0123456789ab"]) == 1
    said = capsys.readouterr()
    assert said.out.startswith("[error:NotFound] "), said
    assert "Traceback" not in said.out + said.err
    # and a word that is no id at all
    assert dispatch_cli.main(["call", "get", "reticula/get", "ref=nosuchid"]) == 1
    said = capsys.readouterr()
    assert said.out == (
        "[error:BadInput] cannot read 'nosuchid' as a reference\n"
        "next: use a full address (ret:...) or the last 6+ hex characters of its id\n"
        '[1] refused error="BadInput" retry=fix\n'
    )
    assert said.err == ""
    # a refused write leaves nothing behind
    assert (
        dispatch_cli.main(
            ["call", "create", "reticula/edit", "ref=0123456789ab", "text=x"]
        )
        == 1
    )
    assert capsys.readouterr().out.startswith("[error:NotFound] ")
    assert notes(shell) == []


def test_the_command_line_says_who_is_missing(
    shell: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing or unknown caller is refused before a note can be read."""
    monkeypatch.delenv(host.AS)
    assert dispatch_cli.main(["call", "get", "reticula/start"]) == 1
    assert capsys.readouterr().out.startswith(
        "[error:BadInput] RETICULA_AS is not set: a call is made as an account\n"
    )
    monkeypatch.setenv(host.AS, "@nobody")
    assert dispatch_cli.main(["call", "get", "reticula/start"]) == 1
    assert capsys.readouterr().out == (
        "[error:NotFound] no such person '@nobody'\n"
        '[1] refused error="NotFound" retry=fix\n'
    )
    monkeypatch.setenv(host.AS, "@ada")
    assert dispatch_cli.main(["call", "get", "reticula/start"]) == 0
    assert capsys.readouterr().out.startswith("Account: @ada (person p")


def test_native_dispatch_cli_stops_writes_after_a_refusal(
    shell: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The upstream CLI reports which writes ran and which never started."""
    code = dispatch_cli.main(
        [
            "call",
            "create",
            '{"calls": [{"path": "reticula/put", "text": "one"},'
            ' {"path": "reticula/edit", "ref": "0123456789ab", "text": "x"},'
            ' {"path": "reticula/put", "text": "three"}]}',
        ]
    )
    out = capsys.readouterr().out
    assert code == 1, out
    assert out.startswith('[1] committed receipt="local-')
    assert '[2] refused error="NotFound" retry=fix' in out
    assert "[error:NotFound] " in out
    assert "[3] unstarted retry=none" in out
    assert [n["text"] for n in notes(shell)] == ["one"]


# ------------------------------------------------- the Dispatch of the process


def test_the_dispatch_of_the_process_is_built_once_and_is_what_is_mounted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[Dispatch] = []
    build = host.dispatch

    def counted() -> Dispatch:
        built.append(build())
        return built[-1]

    monkeypatch.setattr(host, "dispatch", counted)
    host.installed.cache_clear()
    try:
        first = host.installed()
        assert host.installed() is first and built == [first]
        assert isinstance(first, Dispatch)
        assert first.initial_message == host.INSTRUCTIONS

        async def never(ctx: Any, handler: Any, *, write: bool, **params: Any) -> str:
            raise AssertionError("no call is made here")

        mounted: list[tuple[Dispatch, FastMCP]] = []
        mount = Dispatch.mount_with

        def seen(self: Dispatch, mcp: FastMCP, *args: Any, **kwargs: Any) -> Any:
            mounted.append((self, mcp))
            return mount(self, mcp, *args, **kwargs)

        monkeypatch.setattr(Dispatch, "mount_with", seen)
        one, two = FastMCP("one"), FastMCP("two")
        assert host.register(one, never) is first.registry
        assert host.register(two, never) is first.registry
        # two servers of one process (as in this suite) mount the same one
        assert mounted == [(first, one), (first, two)] and built == [first]
        # the guides `start` names are read from it
        assert host.guides() == [
            (name, skill.summary)
            for name, skill in sorted(first.registry.skills.items())
        ]
        assert len(host.guides()) == 6 and built == [first]
        # build_registry and dispatch still build anew: a test or a check
        # may change what it gets
        assert host.build_registry() is not first.registry and len(built) == 2
    finally:
        host.installed.cache_clear()


def test_the_tools_of_a_mounted_server_are_the_five() -> None:
    async def never(ctx: Any, handler: Any, *, write: bool, **params: Any) -> str:
        raise AssertionError("no call is made here")

    mcp = FastMCP("reticula")
    registry = host.register(mcp, never)
    assert registry is host.installed().registry
    tools = asyncio.run(mcp.list_tools())
    assert [t.name for t in tools] == ["get", "search", "create", "destroy", "share"]
    assert sorted(registry.skills) == [name for name, _ in host.guides()]


def test_errors_use_unified_next_label_and_external_task_cancel_propagates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ReticulaError matches mcp-dispatch's `next:` label and external Task.cancel propagates."""
    err = ReticulaError("NotFound", "missing", hint="try list")
    assert err.render() == "[error:NotFound] missing\nnext: try list"
    assert "`next:`" in host.INSTRUCTIONS and "`hint:`" not in host.INSTRUCTIONS

    started: list[str] = []
    entered = asyncio.Event()

    async def authed(_ctx: Any) -> bool:
        return True

    async def slow_run(ctx: Any, handler: Any, *, write: bool, **params: Any) -> str:
        started.append(str(params.get("text")))
        entered.set()
        await asyncio.sleep(10)
        return "done"

    monkeypatch.setattr(host, "_authenticated", authed)
    mcp = FastMCP("reticula-cancel")
    host.register(mcp, slow_run)

    async def scenario() -> None:
        task = asyncio.create_task(
            mcp.call_tool(
                "create",
                {
                    "calls": [
                        {"path": "reticula/put", "text": "one"},
                        {"path": "reticula/put", "text": "two"},
                    ]
                },
            )
        )
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert started == ["one"]

    asyncio.run(scenario())
