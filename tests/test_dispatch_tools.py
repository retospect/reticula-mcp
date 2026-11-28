"""The path tools end to end: the shipped actions through the dispatcher on a
real database, and the four tools over real HTTP and MCP."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from reticula_mcp import accounts
from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.db import connect
from reticula_mcp.dispatch import Bound, Help, build_registry, mcp_tools
from reticula_mcp.dispatch.skills import example_calls
from reticula_mcp.errors import ReticulaError
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.search import handlers as search_handlers
from tests.auth_support import start_live
from tests.conftest import PASSWORD

REGISTRY = build_registry()
CONTRACT = Path(__file__).parent / "contract"
ID_RE = re.compile(r"\b[0-9a-f]{6,}\b")
CONFIRM_RE = re.compile(r'"ref": "([^"]+:yes-[^"]+)"')


def call(conn, viewer, tool: str, **arguments) -> str:
    found = REGISTRY.resolve(tool, arguments)
    assert isinstance(found, Bound)
    return found.run(conn, viewer)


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
    assert "Dog walking times" in call(conn, me, "get", path="search", q="dog walking")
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
    # no plugin ships a skill, so the one package that searches answers alone
    everything = call(conn, me, "get", path="search", q="share a hub")
    assert "Vet hub" in everything and "[reticula]" not in everything
    assert everything == search_handlers.search(conn, me, query="share a hub")
    only_hubs = call(conn, me, "get", path="search", t="hub", q="")
    assert "Dogs" in only_hubs and "Vet hub" not in only_hubs
    assert only_hubs == search_handlers.search(conn, me, query="", kind="hub")
    inside = call(conn, me, "get", path="search", q="", hub=hub)
    assert inside == search_handlers.search(conn, me, query="", hub=hub)
    assert call(conn, me, "get", path="skill/list") == "No skills are installed here."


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
    replies.append(call(conn, me, "get", path="search", q="walk"))
    replies.append(call(conn, me, "get", path="search", q="zzzz"))
    replies.append(call(conn, me, "get", path="search", q="", t="hub"))
    replies.append(call(conn, me, "get", path="search", q="", t="person"))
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
        ("get", {"path": "search", "q": ""}),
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


# --- the four tools over MCP --------------------------------------------------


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


def test_four_tools_are_listed_each_with_its_risk(fresh_db_url):
    with start_live(fresh_db_url) as live:
        _, token = make_token(fresh_db_url, "p@example.com")

        async def work(session, init):
            return init, (await session.list_tools()).tools

        init, tools = run_mcp(live.url, token, work)
    assert init.instructions == mcp_tools.INSTRUCTIONS
    assert init.instructions.endswith(
        " show an id only when the person asks or when two titles are the same."
    )
    by_name = {t.name: t for t in tools}
    assert list(by_name) == ["get", "create", "destroy", "share"]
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
        # `path` or `calls`: neither is required by the schema, and no
        # anyOf at the top, which some clients refuse
        assert set(tool.inputSchema) == {"type", "properties", "additionalProperties"}
        assert tool.inputSchema["additionalProperties"] is True
        assert list(tool.inputSchema["properties"]) == ["path", "calls"]
        for declared in tool.inputSchema["properties"].values():
            assert declared["description"]
        assert tool.outputSchema is None
        assert tool.description and '"path"' in tool.description
    assert by_name["get"].annotations.readOnlyHint is True
    assert by_name["create"].annotations.readOnlyHint is False
    assert by_name["create"].annotations.destructiveHint is False
    assert by_name["destroy"].annotations.destructiveHint is True
    assert by_name["share"].annotations.destructiveHint is True


def test_calls_help_and_refusals_over_mcp(fresh_db_url, monkeypatch):
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "q@example.com")
        records = count(fresh_db_url, "record")

        async def say(session, tool, arguments):
            result = await session.call_tool(tool, arguments)
            assert result.structuredContent is None
            return result.content[0].text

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
        assert "hint: reticula/put(text=" in out["bad"]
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


def test_several_calls_in_one_each_run_on_their_own(fresh_db_url):
    with start_live(fresh_db_url) as live:
        me, token = make_token(fresh_db_url, "s@example.com")

        async def say(session, tool, arguments):
            return (await session.call_tool(tool, arguments)).content[0].text

        async def work(session, init):
            written = await say(
                session,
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
                "get",
                {
                    "calls": [
                        {"path": "search", "t": "note", "q": "first of three"},
                        {"path": "search", "t": "note", "q": "last of three"},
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
    parts = written.split("\n\n[")
    assert parts[0] == (
        "6 calls, each on its own: 3 ok, 3 failed (2, 3, 5)."
        " A failed call did not stop or undo the others."
    )
    assert [p.split("]", 1)[0] for p in parts[1:]] == list("123456")
    assert parts[1].startswith("1] reticula/put\n") and "[error:" not in parts[1]
    assert parts[2].startswith(
        "2] reticula/put\n[error:BadInput] reticula/put: unknown argument `txt`"
    )
    assert parts[3].startswith(
        "3] reticula/delete\n[error:BadInput] reticula/delete goes through the"
        " `destroy` tool, not `create`"
    )
    assert parts[4].startswith("4] reticula/put?\nreticula/put (tool: create):")
    assert parts[5].startswith('5] (no path)\n[error:BadInput] a call needs a "path"')
    assert parts[6].startswith("6] reticula/put\n") and "[error:" not in parts[6]
    # the two good notes are there, and nothing else was written
    assert found.startswith("2 calls, each on its own: 2 ok.")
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


def test_json_sent_as_text_is_repaired_and_the_answer_says_so(fresh_db_url):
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
    assert both.startswith(
        'note: JSON sent as text was repaired: "calls" (unquoted key `path`, single'
        " quotes, unquoted key `text`, `=` for `:`, missing closing `}`, missing"
        " closing `]`). Check that the call below did what you meant.\n"
        "2 calls, each on its own: 2 ok."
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
