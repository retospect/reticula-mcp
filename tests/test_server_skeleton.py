"""The real ASGI app, in-process, over real HTTP and MCP; frozen tool contract."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from reticula_mcp import accounts
from reticula_mcp.config import Settings
from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.db import connect
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.search import handlers as search_handlers
from reticula_mcp.server import INSTRUCTIONS, build_app
from tests.conftest import PASSWORD

CONTRACT = json.loads((Path(__file__).parent / "contract" / "tools.json").read_text())


class Live:
    def __init__(self, url: str, db_url: str) -> None:
        self.url = url
        self.db_url = db_url

    def make_token(
        self, email: str = "mcp@example.com", label: str = "test"
    ) -> tuple[Any, str]:
        with connect(self.db_url) as conn:
            account = accounts.create_account(conn, email, PASSWORD)
            token = accounts.mint_token(conn, account, label)
            conn.commit()
        return account, token


@pytest.fixture
def live(fresh_db_url: str) -> Iterator[Live]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    settings = Settings(database_url=fresh_db_url, host="127.0.0.1", port=port)
    server = uvicorn.Server(uvicorn.Config(build_app(settings), log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    assert server.started, "server did not start"
    yield Live(f"http://127.0.0.1:{port}", fresh_db_url)
    server.should_exit = True
    thread.join(timeout=15)


def run_mcp(live: Live, token: str, work):
    async def go():
        async with httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"}, timeout=30
        ) as client:
            async with streamable_http_client(
                f"{live.url}/mcp", http_client=client
            ) as (r, w, _):
                async with ClientSession(r, w) as session:
                    init = await session.initialize()
                    return await work(session, init)

    return asyncio.run(go())


def normalise(schema: dict[str, Any]) -> dict[str, Any]:
    """Names and types: what a client depends on (not prose)."""
    props = {
        name: {k: v for k, v in p.items() if k != "description"}
        for name, p in schema.get("properties", {}).items()
    }
    return {**schema, "properties": props}


def test_tool_contract_is_frozen(live):
    # The five tools, their schema without the prose, and their annotations.
    # The paths behind them are pinned in tests/contract/actions.json
    # (tests/test_dispatch_docs.py). A deliberate change:
    # uv run python scripts/gen_contract.py
    _, token = live.make_token()

    async def work(session, init):
        assert init.instructions and "reticula/start" in init.instructions
        assert init.serverInfo.name == "reticula"
        return (await session.list_tools()).tools

    tools = run_mcp(live, token, work)
    assert [t.name for t in tools] == list(CONTRACT)
    for t in tools:
        assert normalise(t.inputSchema) == CONTRACT[t.name]["schema"], t.name
        assert (
            t.annotations.model_dump(exclude_none=True)
            == (CONTRACT[t.name]["annotations"])
        ), t.name
        assert t.outputSchema is None, t.name
        assert t.description and len(t.description) > 40, t.name
        for pname, p in t.inputSchema.get("properties", {}).items():
            assert p.get("description"), f"{t.name}.{pname} needs a description"


def test_the_sentence_on_ids_is_the_last_of_the_instructions(live):
    # Where this sentence stands was measured (docs/trials.md, round ten).
    # Between the sentence on `ref` and "Errors look like" it cost `start` as
    # the first call on Haiku: 29 and 28 of 36 new conversations of scenario 3,
    # against 36 and 31 without it. As the last sentence it did not, and it kept
    # ids and addresses out of what the person is told. Do not move or shorten
    # it without running the scenarios again.
    _, token = live.make_token()

    async def work(session, init):
        return init.instructions

    instructions = run_mcp(live, token, work)
    assert instructions == INSTRUCTIONS
    assert instructions.endswith(
        " Ids and addresses are for your tool calls: when you talk to the person, name"
        " notes and hubs by their titles, and show an id only when the person asks or"
        " when two titles are the same."
    )
    assert instructions.count("Ids and addresses") == 1


def test_unauthenticated_and_bad_tokens_are_refused(live):
    account, token = live.make_token()
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    hdr = {"Accept": "application/json, text/event-stream"}
    with httpx.Client(base_url=live.url) as http:
        r = http.post("/mcp", json=body, headers=hdr)
        assert r.status_code == 401 and "www-authenticate" in r.headers
        r = http.post(
            "/mcp", json=body, headers={**hdr, "Authorization": "Bearer nope"}
        )
        assert r.status_code == 401
        assert http.get("/healthz").json()["status"] == "ok"
    # a revoked token stops working
    with connect(live.db_url) as conn:
        conn.execute("UPDATE oauth_token SET revoked_at = now()")
        conn.commit()
    with httpx.Client(base_url=live.url) as http:
        r = http.post(
            "/mcp", json=body, headers={**hdr, "Authorization": f"Bearer {token}"}
        )
        assert r.status_code == 401


def test_handler_sees_the_right_viewer_and_errors_render(live, monkeypatch):
    a, ta = live.make_token("a@example.com")
    b, tb = live.make_token("b@example.com")
    seen = []

    def start(conn, viewer):
        seen.append((viewer.handle, viewer.person_id))
        conn.execute(
            "UPDATE account SET handle = handle"
        )  # a write in the call's transaction
        return f"hello @{viewer.handle}"

    def search(conn, viewer, **kw):
        from reticula_mcp.errors import ReticulaError

        raise ReticulaError("NotFound", "nothing here", hint="try something else")

    def boom(conn, viewer, **kw):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(content_handlers, "start", start)
    monkeypatch.setattr(search_handlers, "search", search)
    monkeypatch.setattr(graph_handlers, "put", boom)

    async def work(session, init):
        return [
            (await session.call_tool(n, args)).content[0].text
            for n, args in (
                ("get", {"path": "reticula/start"}),
                ("search", {"q": "q"}),
                ("create", {"path": "reticula/put", "text": "t"}),
            )
        ]

    ok_a, err, internal = run_mcp(live, ta, work)
    ok_b, _, _ = run_mcp(live, tb, work)
    assert ok_a == f"hello @{a.handle}" and ok_b == f"hello @{b.handle}"
    assert seen == [(a.handle, a.person_id), (b.handle, b.person_id)]
    assert (
        err
        == '[error:NotFound] nothing here\nnext: try something else\n[1] refused error="NotFound" retry=fix'
    )
    assert internal.startswith("[error:Internal]") and "secret" not in internal
