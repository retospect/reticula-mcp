"""The path tools end to end: the shipped actions through the dispatcher on a
real database, and the five tools over real HTTP and MCP."""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from mcp import ClientSession
from mcp import types as mcp_types
from mcp.client.streamable_http import streamable_http_client
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.fastmcp import FastMCP
from mcp_dispatch import Bound, DispatchError, Help
from mcp_dispatch.skills import example_calls

from reticula_mcp import accounts, host
from reticula_mcp.config import Settings
from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.db import connect
from reticula_mcp.db.pool import Database
from reticula_mcp.errors import ReticulaError
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.search import handlers as search_handlers
from reticula_mcp.search import hooks as search_hooks
from reticula_mcp.server import create_mcp
from tests.auth_support import start_live
from tests.conftest import PASSWORD

REGISTRY = host.build_registry()
CONTRACT = Path(__file__).parent / "contract"
ID_RE = re.compile(r"\b[0-9a-f]{6,}\b")
CONFIRM_RE = re.compile(r'"ref": "([^"]+:yes-[^"]+)"')


def call(conn, viewer, tool: str, **arguments) -> str:
    found = REGISTRY.resolve(tool, arguments)
    assert isinstance(found, Bound)
    return found.run(host.Call(conn, viewer))


def short_id(reply: str) -> str:
    found = ID_RE.search(reply)
    assert found, reply
    return found.group(0)


# --- the shipped actions, through the dispatcher ----------------------------


def test_a_note_is_written_found_read_and_corrected(conn, make_account):
    me = make_account()
    reply = call(
        conn, me, "create", path="reticula/put",
        text="Mira walks the dog at seven", title="Dog walking times",
    )  # fmt: skip
    ref = short_id(reply)
    assert "Dog walking times" in call(conn, me, "search", q="dog walking")
    assert "Mira walks the dog at seven" in call(
        conn, me, "get", path="reticula/get", ref=ref
    )
    call(conn, me, "create", path="reticula/edit", ref=ref, text="Now at eight")
    assert "Now at eight" in call(conn, me, "get", path="reticula/get", ref=ref)


def test_a_reply_is_the_one_the_handler_of_that_name_gives(conn, make_account):
    me = make_account()
    assert call(conn, me, "get", path="reticula/start") == content_handlers.start(
        conn, me
    )
    profile = call(conn, me, "get", path="reticula/profile")
    assert f"@{me.handle}" in profile


def test_rename_goes_through_create(conn, make_account):
    me = make_account()
    reply = call(conn, me, "create", path="reticula/rename", handle="new-name-77")
    assert "@new-name-77" in reply
    row = conn.execute("SELECT handle FROM account WHERE id = %s", (me.id,)).fetchone()
    assert row["handle"] == "new-name-77"


def test_a_hub_is_shared_and_access_is_listed_without_a_change(conn, make_account):
    me, other = make_account(), make_account()
    hub = short_id(
        call(conn, me, "create", path="reticula/put", t="hub", title="Dog care")
    )
    before = conn.execute("SELECT count(*) AS n FROM record").fetchone()["n"]
    listed = call(conn, me, "get", path="reticula/access", hub=hub)
    assert conn.execute("SELECT count(*) AS n FROM record").fetchone()["n"] == before
    assert listed == graph_handlers.share(conn, me, hub=hub, person=None)
    reply = call(
        conn, me, "share", path="reticula/share", hub=hub, person=f"@{other.handle}"
    )
    assert f"@{other.handle}" in reply
    assert conn.execute("SELECT count(*) AS n FROM record").fetchone()["n"] > before


def test_a_delete_takes_two_calls_through_destroy(conn, make_account):
    me = make_account()
    ref = short_id(call(conn, me, "create", path="reticula/put", text="to go"))
    first = call(conn, me, "destroy", path="reticula/delete", ref=ref)
    assert first.startswith("nothing deleted yet")
    assert "to go" in call(conn, me, "get", path="reticula/get", ref=ref)
    confirm = CONFIRM_RE.search(first)
    assert confirm, first
    call(conn, me, "destroy", path="reticula/delete", ref=confirm.group(1))
    assert "to go" not in call(conn, me, "get", path="reticula/get", ref=ref)


def test_the_search_is_the_handlers_search_with_short_names(conn, make_account):
    me = make_account()
    call(
        conn, me, "create", path="reticula/put",
        text="How we share a hub with the vet", title="Vet hub",
    )  # fmt: skip
    hub = short_id(call(conn, me, "create", path="reticula/put", t="hub", title="Dogs"))
    # where no how-to guide fits the words, the one package that searches
    # notes answers alone, as before the plugin shipped skills
    everything = call(conn, me, "search", q="the vet")
    assert "Vet hub" in everything and "[reticula]" not in everything
    assert everything == search_handlers.search(conn, me, query="the vet")
    # where one fits (two words of it), it is named after the notes
    both = call(conn, me, "search", q="share a hub")
    assert both == (
        "[reticula]\n"
        + search_handlers.search(conn, me, query="share a hub")
        + "\n\n[skill]\n"
        "How-to guides that fit what you asked for (read one with"
        ' get {"path": "skill/get", "name": "<name>"}):\n'
        "- share-a-hub (reticula): Share a hub: give another person access to a"
        " group of notes, change it or take it away"
    )
    assert "Vet hub" in both
    only_hubs = call(conn, me, "search", t="hub", q="")
    assert "Dogs" in only_hubs and "Vet hub" not in only_hubs
    assert only_hubs == search_handlers.search(conn, me, query="", kind="hub")
    inside = call(conn, me, "search", q="", hub=hub)
    assert inside == search_handlers.search(conn, me, query="", hub=hub)
    listed = call(conn, me, "get", path="skill/list").splitlines()
    assert [line.split(" ")[1] for line in listed[:-1]] == list(REGISTRY.skills)
    assert len(listed) == 7
    assert listed[-1] == 'next: get {"path": "skill/get", "name": "<name>"} reads one'


def test_every_call_a_reply_names_is_a_call_the_dispatcher_accepts(conn, make_account):
    # the replies of a conversation: start, a hub, notes, a search, reads, a
    # share, a delete. Each names follow-up calls; each of those must resolve.
    me, other = make_account(), make_account()
    replies = [call(conn, me, "get", path="reticula/start")]
    replies.append(call(conn, me, "get", path="reticula/profile"))
    hub_reply = call(conn, me, "create", path="reticula/put", t="hub", title="Dogs")
    hub = short_id(hub_reply)
    note_reply = call(conn, me, "create", path="reticula/put", text="walk at 7")
    note = short_id(note_reply)
    replies += [hub_reply, note_reply]
    replies.append(call(conn, me, "create", path="reticula/link", ref=note, to=hub))
    replies.append(call(conn, me, "search", q="walk"))
    replies.append(call(conn, me, "search", q="zzzz"))
    replies.append(call(conn, me, "search", q="", t="hub"))
    replies.append(call(conn, me, "search", q="", t="person"))
    replies.append(call(conn, me, "get", path="reticula/get", ref=note))
    replies.append(call(conn, me, "get", path="reticula/get", ref=hub, hops=9))
    replies.append(call(conn, me, "get", path="reticula/access", hub=hub))
    replies.append(
        call(
            conn, me, "share", path="reticula/share", hub=hub, person=f"@{other.handle}"
        )
    )
    replies.append(call(conn, other, "get", path="reticula/start"))
    replies.append(call(conn, me, "destroy", path="reticula/delete", ref=note))
    named = [found for reply in replies for found in example_calls(reply)]
    assert len(named) >= 12, replies
    for tool, arguments in named:
        assert isinstance(REGISTRY.resolve(tool, arguments), Bound), arguments
    # and the errors: a hint that names a call names one that resolves
    for tool, arguments in (
        ("search", {"q": ""}),
        ("get", {"path": "reticula/get", "ref": f"{note}+x"}),
        ("create", {"path": "reticula/edit", "ref": "settings", "text": "nonsense"}),
        ("destroy", {"path": "reticula/delete", "ref": f"{note}:yes-0000"}),
    ):
        with pytest.raises(ReticulaError) as caught:
            call(conn, me, tool, **arguments)
        hinted = list(example_calls(caught.value.hint or ""))
        assert hinted, caught.value.render()
        for hint_tool, hint_arguments in hinted:
            assert isinstance(REGISTRY.resolve(hint_tool, hint_arguments), Bound)
    # and the dispatcher's own: the search sent as a path is refused with the
    # search to send
    with pytest.raises(DispatchError) as refused:
        REGISTRY.resolve("get", {"path": "search", "q": "walk", "t": "note"})
    hinted = list(example_calls(refused.value.hint or ""))
    assert hinted == [("search", {"q": "walk", "t": "note"})]
    assert "walk at 7" in call(conn, me, "search", **hinted[0][1])


# --- the five tools over MCP --------------------------------------------------


def make_token(db_url: str, email: str) -> tuple[accounts.Account, str]:
    with connect(db_url) as conn:
        account = accounts.create_account(conn, email, PASSWORD)
        token = accounts.mint_token(conn, account, "test")
        conn.commit()
    return account, token


def run_mcp(url: str, token: str, work):
    async def go():
        async with httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"}, timeout=30
        ) as client:
            async with streamable_http_client(f"{url}/mcp", http_client=client) as (
                r,
                w,
                _,
            ):
                async with ClientSession(r, w) as session:
                    init = await session.initialize()
                    return await work(session, init)

    return asyncio.run(go())


def count(db_url: str, table: str) -> int:
    with connect(db_url) as conn:
        return conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]


def test_five_tools_are_listed_in_order_each_with_its_risk(fresh_db_url):
    with start_live(fresh_db_url) as live:
        _, token = make_token(fresh_db_url, "p@example.com")

        async def work(session, init):
            return init, (await session.list_tools()).tools

        init, tools = run_mcp(live.url, token, work)
    assert init.instructions == host.INSTRUCTIONS
    assert init.instructions.endswith(
        " show an id only when the person asks or when two titles are the same."
    )
    by_name = {t.name: t for t in tools}
    assert list(by_name) == ["get", "search", "create", "destroy", "share"]
    pinned = json.loads((CONTRACT / "tools.json").read_text())
    assert list(pinned) == list(by_name)
    for tool in tools:
        properties = {
            name: {k: v for k, v in declared.items() if k != "description"}
            for name, declared in tool.inputSchema["properties"].items()
        }
        assert {**tool.inputSchema, "properties": properties} == (
            pinned[tool.name]["schema"]
        )
        assert (
            tool.annotations.model_dump(exclude_none=True)
            == (pinned[tool.name]["annotations"])
        )
    for tool in tools:
        # `path` or `calls` (the search: `q`, `t` or `calls`): neither is
        # required by the schema, and no anyOf at the top, which some clients
        # refuse
        assert set(tool.inputSchema) == {"type", "properties", "additionalProperties"}
        assert tool.inputSchema["additionalProperties"] is True
        for declared in tool.inputSchema["properties"].values():
            assert declared["description"]
        assert tool.outputSchema is None
        if tool.name == "search":
            assert list(tool.inputSchema["properties"]) == ["q", "t", "calls"]
            # it takes no path and says so; the one path it names is its help
            assert tool.description == host.SEARCH_DESCRIPTION
            assert "takes no path" in tool.description
            assert '{"path": "search?"} shows every argument' in tool.description
        else:
            assert list(tool.inputSchema["properties"]) == ["path", "calls"]
            assert tool.description == host.DESCRIPTIONS[tool.name]
            assert tool.description and '"path"' in tool.description
    assert by_name["get"].annotations.readOnlyHint is True
    assert by_name["search"].annotations.readOnlyHint is True
    assert by_name["create"].annotations.readOnlyHint is False
    assert by_name["create"].annotations.destructiveHint is False
    assert by_name["destroy"].annotations.destructiveHint is True
    assert by_name["share"].annotations.destructiveHint is True


def test_calls_help_and_refusals_over_mcp(fresh_db_url, monkeypatch):
    """Single calls keep their text and carry typed results over HTTP."""
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "q@example.com")
        records = count(fresh_db_url, "record")

        async def say(session, tool, arguments):
            result = await session.call_tool(tool, arguments)
            (item,) = result.structuredContent["items"]
            text = result.content[0].text
            if item["receipt"] is None and item["retry"] == "none":
                assert item["payload"] == text
            else:
                assert text.startswith(item["payload"])
            assert result.isError == (item["status"] in {"refused", "failed"})
            assert bool(item["receipt"]) == (item["status"] == "committed")
            return item["payload"]

        async def work(session, init):
            out = {}
            # help on a writing tool runs nothing
            out["help"] = await say(session, "create", {"path": "reticula/put?"})
            out["root"] = await say(session, "destroy", {"path": "?"})
            # the wrong tool, and a call that does not fit the signature
            out["wrong"] = await say(
                session, "get", {"path": "reticula/put", "text": "never written"}
            )
            out["bad"] = await say(
                session, "create", {"path": "reticula/put", "txt": "never written"}
            )
            out["none"] = await say(session, "get", {"path": "pcb/route"})
            return out

        out = run_mcp(live.url, token, work)
        assert out["help"].startswith("reticula/put (tool: create):")
        assert out["root"].startswith("Packages installed here:")
        assert out["wrong"].startswith(
            "[error:BadInput] reticula/put goes through the `create` tool, not `get`"
        )
        assert out["bad"].startswith(
            "[error:BadInput] reticula/put: unknown argument `txt`"
        )
        assert "next: reticula/put(text=" in out["bad"]
        assert out["none"].startswith("[error:NotFound] no package 'pcb'")
        assert count(fresh_db_url, "record") == records

        async def write_and_read(session, init):
            written = await say(
                session,
                "create",
                {"path": "reticula/put", "text": "over the wire", "title": "Wire"},
            )
            read = await say(
                session, "get", {"path": "reticula/get", "ref": short_id(written)}
            )
            who = await say(session, "get", {"path": "reticula/start"})
            return written, read, who

        written, read, who = run_mcp(live.url, token, write_and_read)
        assert "over the wire" in read and f"@{me.handle}" in who
        assert count(fresh_db_url, "record") > records

        # a crash inside an action is logged; the caller gets a short error
        def boom(conn, viewer, **kw):
            raise RuntimeError("secret internals")

        monkeypatch.setattr(graph_handlers, "put", boom)

        async def crash(session, init):
            return await say(session, "create", {"path": "reticula/put", "text": "x"})

        crashed = run_mcp(live.url, token, crash)
        assert crashed.startswith("[error:Internal]") and "secret" not in crashed


def test_unrecognized_server_failure_is_redacted_and_conflicts_require_a_reread():
    """Only trusted, well-formed server errors can reach the caller."""
    failed = host._result("private server detail", write=True, returned=False)
    assert failed.status == "failed" and failed.error == "Internal"
    assert "private" not in str(failed.payload) and failed.receipt is None
    conflict = host._result(
        ReticulaError("Conflict", "version changed").render(),
        write=True,
        returned=False,
    )
    assert conflict.status == "refused" and conflict.retry == "reread"
    assert conflict.error == "Conflict" and conflict.receipt is None


def test_adapter_leaves_unrelated_fastmcp_tools_alone():
    """A native tool keeps its own structured result and direct interface."""
    mcp = FastMCP("example")

    @mcp.tool()
    def native() -> dict[str, int]:
        return {"count": 3}

    async def never(*args, **kwargs):
        raise AssertionError("an unrelated tool reached the transaction adapter")

    async def exercise():
        original = await mcp.call_tool("native", {})
        host.register(mcp, never)
        assert await mcp.call_tool("native", {}) == original
        params = mcp_types.CallToolRequestParams(name="native", arguments={})
        request = mcp_types.CallToolRequest(params=params)
        result = await mcp._mcp_server.request_handlers[type(request)](request)
        assert result.root.structuredContent == {"count": 3}

    asyncio.run(exercise())


@pytest.mark.contract
def test_concurrent_calls_keep_their_own_account_and_can_finish(fresh_db_url):
    """Reserve workers for transactions even under simultaneous dispatch."""
    people = [make_token(fresh_db_url, f"user{n}@example.com") for n in range(2)]
    db = Database(fresh_db_url)
    db.open()
    try:
        mcp, wiring = create_mcp(Settings(database_url=fresh_db_url), db)

        async def profile(person, raw):
            token = await wiring.provider.load_access_token(raw)
            assert token is not None
            reset = auth_context_var.set(AuthenticatedUser(token))
            try:
                blocks = await mcp.call_tool("get", {"path": "reticula/profile"})
                assert blocks[0].text.splitlines()[0] == f"@{person.handle}"
            finally:
                auth_context_var.reset(reset)

        async def exercise():
            workers = anyio.to_thread.current_default_thread_limiter()
            workers.total_tokens = 4
            async with asyncio.timeout(15):
                await asyncio.gather(*(profile(*p) for p in people * 6))
            # Native async Host avoids nested worker threads: even a single worker finishes.
            workers.total_tokens = 1
            async with asyncio.timeout(15):
                await profile(*people[0])

        asyncio.run(exercise())
    finally:
        db.close()


@pytest.mark.contract
def test_error_like_note_text_cannot_change_a_receipt(fresh_db_url, monkeypatch):
    """The transaction decides success even when a payload resembles an error."""
    original = graph_handlers.put
    text = "[error:Internal] an example from the notebook"

    def save(conn, viewer, **kwargs):
        original(conn, viewer, **kwargs)
        return text

    async def write(session, init):
        return await session.call_tool(
            "create", {"calls": [{"path": "reticula/put", "text": text}] * 2}
        )

    monkeypatch.setattr(graph_handlers, "put", save)
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "receipt@example.com")
        result = run_mcp(live.url, token, write)
    assert not result.isError
    first, second = result.structuredContent["items"]
    assert first["receipt"] != second["receipt"]
    for item in (first, second):
        assert item["status"] == "committed" and item["error"] is None
        assert item["payload"] == text and item["retry"] == "none"
        assert item["receipt"] and item["receipt"] in result.content[0].text
    assert (
        len(
            live.sql(
                "SELECT id FROM node WHERE author_account_id = %s AND text = %s",
                (me.id, text),
            )
        )
        == 2
    )


@pytest.mark.contract
def test_commit_confirmation_lost(fresh_db_url, monkeypatch):
    """A lost acknowledgement never recommends replaying a durable write."""
    after_commit = search_hooks.after_commit

    @contextmanager
    def interrupted(db, *, enabled=True):
        with after_commit(db, enabled=enabled):
            yield
        if enabled:
            raise RuntimeError("private diagnostic after database commit")

    async def write(session, init):
        return await session.call_tool(
            "create", {"path": "reticula/put", "text": "written once"}
        )

    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "uncertain@example.com")
        monkeypatch.setattr(search_hooks, "after_commit", interrupted)
        result = run_mcp(live.url, token, write)
    assert result.isError
    (item,) = result.structuredContent["items"]
    assert item["status"] == "unknown" and item["receipt"] is None
    assert item["retry"] == "reconcile" and "retry=reconcile" in result.content[0].text
    assert "private diagnostic" not in result.model_dump_json()
    assert live.sql(
        "SELECT text FROM node WHERE kind = 'note' AND author_account_id = %s",
        (me.id,),
    ) == [{"text": "written once"}]


@pytest.mark.contract
def test_batch_with_refused_edit_and_nested_calls(fresh_db_url):
    """Independent writes retain receipts and nested lists cannot expand."""

    async def write(session, init):
        return await session.call_tool(
            "create",
            {
                "calls": [
                    {"path": "reticula/put", "text": "first"},
                    {"path": "reticula/edit", "ref": "0123456789ab", "text": "no"},
                    {"calls": [{"path": "reticula/put", "text": "nested"}]},
                    {"path": "reticula/put", "text": "last"},
                ]
            },
        )

    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "batch@example.com")
        result = run_mcp(live.url, token, write)
    assert result.isError
    first, edit, nested, last = result.structuredContent["items"]
    assert first["status"] == last["status"] == "committed"
    assert first["receipt"] and last["receipt"] and first["receipt"] != last["receipt"]
    assert edit["status"] == nested["status"] == "refused"
    assert edit["error"] == "NotFound" and nested["error"] == "BadInput"
    assert edit["receipt"] is nested["receipt"] is None
    assert live.sql(
        "SELECT text FROM node WHERE kind = 'note' AND author_account_id = %s ORDER BY id",
        (me.id,),
    ) == [{"text": "first"}, {"text": "last"}]


@pytest.mark.contract
def test_several_calls_in_one_each_run_on_their_own(fresh_db_url):
    """Valid MCP writes stand on both sides of malformed calls and help."""
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "s@example.com")

        async def say(session, tool, arguments):
            return (await session.call_tool(tool, arguments)).content[0].text

        async def work(session, init):
            written = await session.call_tool(
                "create",
                {
                    "calls": [
                        {"path": "reticula/put", "text": "first of three"},
                        {"path": "reticula/put", "txt": "never written"},
                        {"path": "reticula/delete", "ref": "abcdef"},
                        {"path": "reticula/put?"},
                        {"text": "no path"},
                        {"path": "reticula/put", "text": "last of three"},
                    ]
                },
            )
            found = await say(
                session,
                "search",
                {
                    "calls": [
                        {"t": "note", "q": "first of three"},
                        {"t": "note", "q": "last of three"},
                    ]
                },
            )
            wrong: tuple[dict[str, Any], ...] = (
                {"calls": []},
                {"calls": [{"path": "reticula/put", "text": "x"}], "text": "y"},
                {"calls": [{"path": "reticula/put", "text": "x"}] * 21},
                {},
            )
            refused = [await say(session, "create", arguments) for arguments in wrong]
            return written, found, refused

        written, found, refused = run_mcp(live.url, token, work)
    assert written.isError
    items = written.structuredContent["items"]
    assert [r["status"] for r in items] == [
        "committed",
        "refused",
        "refused",
        "read",
        "refused",
        "committed",
    ]
    assert [i for i, r in enumerate(items) if r["receipt"]] == [0, 5]
    assert "unknown argument `txt`" in items[1]["payload"]
    assert "goes through the `destroy` tool" in items[2]["payload"]
    assert items[3]["payload"].startswith("reticula/put (tool: create):")
    assert 'needs a "path"' in items[4]["payload"]
    assert found.count("read retry=none") == 2
    assert "first of three" in found and "last of three" in found
    notes = live.sql(
        "SELECT text FROM node WHERE kind = 'note' AND author_account_id = %s"
        " ORDER BY id",
        (me.id,),
    )
    assert [n["text"] for n in notes] == ["first of three", "last of three"]
    assert all(r.startswith("[error:BadInput]") for r in refused), refused
    assert "the limit is 20" in refused[2]
    # each call that ran has its own line in the log, in the order sent
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s ORDER BY at",
        (me.id,),
    )
    assert [(r["tool"], r["outcome"]) for r in rows] == [
        ("reticula/put", "ok"),
        ("reticula/put", "ok"),
        ("search", "ok"),
        ("search", "ok"),
    ]


def test_a_search_goes_through_the_search_tool_and_takes_no_path(fresh_db_url):
    """Search accepts short names and reports calls under its own name."""
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "u@example.com")

        async def say(session, tool, arguments):
            result = await session.call_tool(tool, arguments)
            (item,) = result.structuredContent["items"]
            text = result.content[0].text
            if item["receipt"] is None and item["retry"] == "none":
                assert item["payload"] == text
            else:
                assert text.startswith(item["payload"])
            assert result.isError == (item["status"] in {"refused", "failed"})
            assert bool(item["receipt"]) == (item["status"] == "committed")
            return item["payload"]

        async def work(session, init):
            out = {}
            await say(
                session,
                "create",
                {
                    "path": "reticula/put",
                    "text": "Mira walks the dog at seven",
                    "title": "Dog walking times",
                },
            )
            await say(
                session, "create", {"path": "reticula/put", "t": "hub", "title": "Dogs"}
            )
            out["words"] = await say(session, "search", {"q": "dog walking"})
            out["hubs"] = await say(session, "search", {"q": "", "t": "hub"})
            # help on the search tool runs nothing
            out["help"] = await say(session, "search", {"path": "search?"})
            out["root"] = await say(session, "search", {"path": "?"})
            # a call that does not fit, and a path that is another tool's
            out["bad"] = await say(session, "search", {"query": "dog walking"})
            out["wrong"] = await say(
                session, "search", {"path": "reticula/get", "ref": "abcdef"}
            )
            return out

        out = run_mcp(live.url, token, work)
    assert "Dog walking times" in out["words"] and "[error:" not in out["words"]
    assert "Dogs" in out["hubs"] and "Dog walking times" not in out["hubs"]
    assert out["help"].startswith(
        "search (a tool of its own, it takes no path): one search over everything"
        " installed."
    )
    assert out["root"].startswith("Packages installed here:")
    assert "`search` takes no path." in out["root"]
    assert out["bad"].startswith("[error:BadInput] search: unknown argument `query`")
    assert out["wrong"].startswith(
        "[error:BadInput] reticula/get goes through the `get` tool, not `search`"
    )
    # the two searches that ran are in the log, under the name of the search
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s ORDER BY at",
        (me.id,),
    )
    assert [(r["tool"], r["outcome"]) for r in rows] == [
        ("reticula/put", "ok"),
        ("reticula/put", "ok"),
        ("search", "ok"),
        ("search", "ok"),
    ]


def test_the_search_as_a_path_is_refused_and_the_hint_names_the_call(fresh_db_url):
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "v@example.com")

        async def say(session, tool, arguments):
            return (await session.call_tool(tool, arguments)).content[0].text

        async def work(session, init):
            await say(
                session, "create", {"path": "reticula/put", "t": "hub", "title": "Dogs"}
            )
            refused = {
                tool: await say(session, tool, {"path": "search", "q": "", "t": "hub"})
                for tool in ("get", "create", "destroy", "share")
            }
            # the call the hint names, sent as it is written
            ((tool, arguments),) = example_calls(refused["get"])
            found = await say(session, tool, arguments)
            # the search tool itself takes no path either, and a list of
            # searches that is not one is told in the form of a search
            on_search = [
                await say(session, "search", {"path": "search", "q": "", "t": "hub"}),
                await say(session, "search", {"path": "", "q": "", "t": "hub"}),
                await say(session, "search", {"calls": []}),
                await say(session, "search", {"calls": [{"q": "dogs"}], "t": "hub"}),
            ]
            return refused, tool, found, on_search

        refused, tool, found, on_search = run_mcp(live.url, token, work)
    for name, text in refused.items():
        assert text == (
            "[error:BadInput] the search is a tool of its own, `search`, not a path"
            f" of `{name}`\n"
            'next: nothing was done; send search {"q": "", "t": "hub"}\n'
            '[1] refused error="BadInput" retry=fix'
        )
    assert tool == "search" and "Dogs" in found and "[error:" not in found
    assert (
        on_search[0]
        == on_search[1]
        == (
            "[error:BadInput] the `search` tool takes no path\n"
            'next: nothing was done; send search {"q": "", "t": "hub"}\n'
            '[1] refused error="BadInput" retry=fix'
        )
    )
    form = 'next: {"calls": [{"q": "<words>", ...}, ...]}\n[1] refused error="BadInput" retry=fix'
    assert on_search[2] == (
        f'[error:BadInput] "calls" is a list of one or more calls\n{form}'
    )
    assert on_search[3] == (
        '[error:BadInput] "calls" stands alone: each call inside it has its own "q"'
        f" and arguments\n{form}"
    )
    # a refused call ran nothing: only the hub and the search are in the log
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s ORDER BY at",
        (me.id,),
    )
    assert [(r["tool"], r["outcome"]) for r in rows] == [
        ("reticula/put", "ok"),
        ("search", "ok"),
    ]


def test_several_searches_in_one_each_run_on_their_own(fresh_db_url):
    """One invalid query does not prevent independent searches."""
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "w@example.com")

        async def say(session, tool, arguments):
            return (await session.call_tool(tool, arguments)).content[0].text

        async def work(session, init):
            await say(
                session,
                "create",
                {
                    "calls": [
                        {"path": "reticula/put", "text": "walk at seven"},
                        {"path": "reticula/put", "t": "hub", "title": "Dogs"},
                    ]
                },
            )
            found = await session.call_tool(
                "search",
                {
                    "calls": [
                        {"q": "walk at seven"},
                        {"q": "", "t": "hub"},
                        {"query": "walk at seven"},
                        {"path": "search?"},
                        {"path": "reticula/get", "ref": "abcdef"},
                    ]
                },
            )
            wrong: tuple[dict[str, Any], ...] = (
                {"calls": []},
                {"calls": [{"q": "walk"}], "q": "walk"},
                {"calls": [{"q": "walk"}] * 21},
            )
            refused = [await say(session, "search", arguments) for arguments in wrong]
            return found, refused

        found, refused = run_mcp(live.url, token, work)
    assert found.isError
    items = found.structuredContent["items"]
    assert [item["status"] for item in items] == [
        "read",
        "read",
        "refused",
        "read",
        "refused",
    ]
    assert "walk at seven" in items[0]["payload"]
    assert "Dogs" in items[1]["payload"]
    assert "search: unknown argument `query`" in items[2]["payload"]
    assert items[3]["payload"].startswith("search (a tool of its own,")
    assert "reticula/get goes through the `get` tool" in items[4]["payload"]
    assert all(r.startswith("[error:BadInput]") for r in refused), refused
    assert "the limit is 20" in refused[2]
    # each search that ran has its own line in the log
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s ORDER BY at",
        (me.id,),
    )
    assert [(r["tool"], r["outcome"]) for r in rows] == [
        ("reticula/put", "ok"),
        ("reticula/put", "ok"),
        ("search", "ok"),
        ("search", "ok"),
    ]


def test_an_unknown_skill_is_not_found_not_an_internal_error(fresh_db_url):
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "x@example.com")

        async def work(session, init):
            asked = await session.call_tool(
                "get", {"path": "skill/get", "name": "nope"}
            )
            listed = await session.call_tool("get", {"path": "skill/list"})
            return asked.content[0].text, listed.content[0].text

        asked, listed = run_mcp(live.url, token, work)
    # the dispatcher's own refusal, raised inside the call, reads as any other
    assert asked == (
        "[error:NotFound] no skill is called 'nope'\n"
        'next: get {"path": "skill/list"} lists them\n'
        '[1] refused error="NotFound" retry=fix'
    )
    # the six how-to guides of the shipped plugin, then the call that reads one
    lines = listed.splitlines()
    assert [line.split(" ")[1] for line in lines[:-1]] == list(REGISTRY.skills)
    assert all(line.startswith("- ") and " (reticula): " in line for line in lines[:-1])
    assert lines[-1] == 'next: get {"path": "skill/get", "name": "<name>"} reads one'
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s ORDER BY at",
        (me.id,),
    )
    assert [(r["tool"], r["outcome"]) for r in rows] == [
        ("skill/get", "NotFound"),
        ("skill/list", "ok"),
    ]


def test_json_sent_as_text_is_repaired_and_the_answer_says_so(fresh_db_url):
    """A repaired request keeps the explanation alongside its outcome."""
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "t@example.com")

        async def say(session, tool, arguments):
            return (await session.call_tool(tool, arguments)).content[0].text

        async def work(session, init):
            tagged = await say(
                session,
                "create",
                {"path": "reticula/put", "text": "tagged", "tags": "['dog', walk,]"},
            )
            both = await say(
                session,
                "create",
                {
                    "calls": "[{path: 'reticula/put', text: 'one'},"
                    ' {"path"="reticula/put", "text"="two"'
                },
            )
            plain = await say(
                session,
                "create",
                {"path": "reticula/put", "text": "plain", "tags": '["a", "b"]'},
            )
            broken = await say(
                session, "create", {"calls": '[{"path": "reticula/put" "text": "no"}]'}
            )
            return tagged, both, plain, broken

        tagged, both, plain, broken = run_mcp(live.url, token, work)
    assert tagged.startswith(
        "note: JSON sent as text was repaired: `tags` (single quotes, unquoted text"
        " `walk`, a trailing comma). Check that the call below did what you meant.\n"
    )
    assert both.count("committed receipt=") == 2
    assert (
        'note: JSON sent as text was repaired: "calls" (unquoted key `path`, single'
        " quotes, unquoted key `text`, `=` for `:`, missing closing `}`, missing"
        " closing `]`). Check that the call below did what you meant.\n" in both
    )
    # JSON that needed no repair is not remarked on
    assert not plain.startswith("note:")
    # what cannot be repaired without guessing is refused, and nothing is done
    assert broken.startswith('[error:BadInput] "calls" is not JSON: `,` or `}`')
    notes = live.sql(
        "SELECT text, tags FROM node WHERE kind = 'note' AND author_account_id = %s"
        " ORDER BY id",
        (me.id,),
    )
    assert [n["text"] for n in notes] == ["tagged", "one", "two", "plain"]
    assert list(notes[0]["tags"]) == ["dog", "walk"]


def test_a_call_is_logged_under_its_path(fresh_db_url):
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "r@example.com")

        async def work(session, init):
            await session.call_tool("get", {"path": "reticula/profile"})
            await session.call_tool("get", {"path": "reticula/profile?"})

        run_mcp(live.url, token, work)
    # the log is written when the server stops; help is not a call
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s", (me.id,)
    )
    assert [(r["tool"], r["outcome"]) for r in rows] == [("reticula/profile", "ok")]


def test_help_is_text_not_a_call():
    found = REGISTRY.resolve("share", {"path": "reticula/share?"})
    assert isinstance(found, Help)
    assert found.text.startswith("reticula/share (tool: share):")
    assert "Works on: hub" in found.text
