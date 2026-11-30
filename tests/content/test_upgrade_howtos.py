"""The upgrade of a 0.5.0 database: its how-to texts were instruction notes
of the system account, seeded by the loader. They are skills of the shipped
plugin now, so the loader deletes the notes whose file no longer ships, and
nothing else."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from reticula_mcp import accounts, cli, records
from reticula_mcp.accounts import Account
from reticula_mcp.content import bootstrap, hooks
from reticula_mcp.content.bootstrap import Instruction
from reticula_mcp.content.handlers import short_id, start
from reticula_mcp.db import connect
from reticula_mcp.db.pool import Conn
from reticula_mcp.graph import api
from reticula_mcp.search.handlers import get, search
from tests.conftest import PASSWORD
from tests.content.fake_graph import FakeGraph
from tests.graph_support import delete_now, mk_hub, mk_note, share
from tests.test_recent_support import Clock

HOW_TOS = [
    Instruction(
        "howto-share-a-hub",
        "How to share a hub",
        "Use this when the person wants someone else to read their notes.\n"
        'Run share(hub="<hub>", person="@name").\n',
    ),
    Instruction(
        "howto-find-a-person",
        "How to find a person",
        'Run search(query="<part of the handle>", kind="person").\n',
    ),
    Instruction(
        "howto-use-reticula-as-memory",
        "How to make Reticula the person's memory in every conversation",
        "Use this once, when the reply of start() points to it.\n",
    ),
]
SLUGS = [item.slug for item in HOW_TOS]
KEPT = [bootstrap.INSTRUCTIONS_HUB_SLUG, bootstrap.DEBUG_HUB_SLUG, "starter"]


def as_0_5_0() -> list[Instruction]:
    """What 0.5.0 shipped as instruction files: the starter and the how-tos."""
    return [bootstrap.starter_instruction(), *HOW_TOS]


@pytest.fixture(params=["graph api", "fake graph"])
def graph(request: pytest.FixtureRequest) -> Any:
    """The loader's writer: the graph lane's API, which it is bound to on a
    server, and the content lane's stand-in for it."""
    return api if request.param == "graph api" else FakeGraph()


def shipped_node(conn: Conn, slug: str) -> dict[str, Any]:
    system = bootstrap.system_account(conn)
    assert system is not None
    node = bootstrap.find_shipped_node(conn, system, slug)
    assert node is not None, slug
    return node


def node_by_id(conn: Conn, node_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM node WHERE id = %s", (node_id,)).fetchone()
    assert row is not None
    return row


def count(conn: Conn, table: str) -> int:
    row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()
    assert row is not None
    return int(row["n"])


def listed(out: str) -> list[str]:
    """The short ids of the result lines of a search."""
    return [ln.split()[1] for ln in out.splitlines() if ln.startswith("- ")]


def test_the_how_to_notes_of_0_5_0_are_deleted_and_the_rest_stays(
    conn: Conn, make_account: Any, graph: Any
) -> None:
    ana = make_account(handle="ana")
    seeded = bootstrap.ensure_shipped_content(conn, graph, instructions=as_0_5_0())
    assert seeded.created == [*KEPT, *SLUGS] and seeded.removed == []
    system = bootstrap.system_account(conn)
    assert system is not None
    how_tos = {slug: shipped_node(conn, slug) for slug in SLUGS}
    kept = {slug: shipped_node(conn, slug) for slug in KEPT}
    before = search(conn, ana, query="", kind="instruction")
    assert sorted(listed(before)) == sorted(
        short_id(n["address"]) for n in (kept["starter"], *how_tos.values())
    )

    # the same database under the code of today, which ships the starter alone
    assert [i.slug for i in bootstrap.shipped_instructions()] == ["starter"]
    upgraded = bootstrap.ensure_shipped_content(conn, graph)
    assert upgraded.removed == SLUGS  # oldest first
    assert upgraded.created == [] and upgraded.updated == []
    assert upgraded.unchanged == KEPT and upgraded.granted == []

    for slug, was in how_tos.items():
        node = node_by_id(conn, was["id"])
        assert node["tombstoned_at"] is not None, slug
        assert node["address"] == was["address"]
        assert not node["text"] and node["title"] is None, slug
        # deleted through the graph: a signed last version by the system account
        head = records.head(conn, node["address"])
        assert head is not None and head.type == "tombstone"
        assert head.author == system.person_id
        assert records.verify_record(conn, head)
        assert bootstrap.find_shipped_node(conn, system, slug) is None
        # to an assistant that still holds the id it reads as deleted, and
        # its text is gone
        for ref in (node["address"], short_id(node["address"])):
            answer = get(conn, ana, ref=ref)
            assert answer.splitlines()[0] == f"{short_id(node['address'])} withdrawn"
            assert was["title"] not in answer
            assert was["text"].splitlines()[0] not in answer

    # the search for instructions finds the starter and nothing else
    after = search(conn, ana, query="", kind="instruction")
    assert listed(after) == [short_id(kept["starter"]["address"])]
    assert after.splitlines()[0].startswith("list kind=instruction: 1 of 1,")
    for was in how_tos.values():
        for asked in (after, search(conn, ana, query=was["title"])):
            assert short_id(was["address"]) not in listed(asked)
            # the first line repeats what was asked; no result has the title
            assert f'"{was["title"]}"' not in "\n".join(asked.splitlines()[1:])

    # the starter and both hubs are what they were
    for slug, was in kept.items():
        node = shipped_node(conn, slug)
        assert node["id"] == was["id"] and node["tombstoned_at"] is None, slug
        assert node["head_version"] == was["head_version"], slug
        assert node["text"] == was["text"] and node["title"] == was["title"]
        assert len(records.versions(conn, node["address"])) == 1, slug
    hub = kept[bootstrap.INSTRUCTIONS_HUB_SLUG]
    grant = conn.execute(
        "SELECT mode FROM hub_grant WHERE hub_node_id = %s AND grantee = %s",
        (hub["id"], ana.person_id),
    ).fetchone()
    assert grant == {"mode": "read"}
    live = conn.execute(
        "SELECT m.node_id FROM membership m JOIN node n ON n.id = m.node_id"
        " WHERE m.hub_node_id = %s AND n.tombstoned_at IS NULL",
        (hub["id"],),
    ).fetchall()
    assert [r["node_id"] for r in live] == [kept["starter"]["id"]]
    out = start(conn, ana)
    assert bootstrap.starter_instruction().text.strip() in out
    assert f"id {short_id(hub['address'])}  read 1 note" in out


def test_a_second_run_removes_nothing_and_writes_no_record(
    conn: Conn, make_account: Any, graph: Any
) -> None:
    make_account(handle="ana")
    bootstrap.ensure_shipped_content(conn, graph, instructions=as_0_5_0())
    assert bootstrap.ensure_shipped_content(conn, graph).removed == SLUGS
    records_after = count(conn, "record")
    nodes_after = conn.execute(
        "SELECT id, head_version, tombstoned_at FROM node ORDER BY id"
    ).fetchall()
    calls_after = list(getattr(graph, "calls", []))

    again = bootstrap.ensure_shipped_content(conn, graph)
    assert again.removed == [] and again.created == [] and again.updated == []
    assert again.unchanged == KEPT and again.granted == []
    assert count(conn, "record") == records_after
    assert (
        conn.execute(
            "SELECT id, head_version, tombstoned_at FROM node ORDER BY id"
        ).fetchall()
        == nodes_after
    )
    assert list(getattr(graph, "calls", [])) == calls_after
    system = bootstrap.system_account(conn)
    assert system is not None
    assert bootstrap.retired_instructions(conn, system, ["starter"]) == []


def test_only_the_instances_own_shipped_instructions_are_deleted(
    conn: Conn, make_account: Any, graph: Any
) -> None:
    ana = make_account(handle="ana")
    bootstrap.ensure_shipped_content(conn, graph, instructions=as_0_5_0())
    system = bootstrap.system_account(conn)
    assert system is not None
    hub = shipped_node(conn, bootstrap.INSTRUCTIONS_HUB_SLUG)
    tags = [bootstrap.slug_tag("howto-share-a-hub"), bootstrap.SHIPPED_TAG]
    others = {
        # somebody else's note of kind instruction, with the very tags
        "another author": graph.create_atom(
            conn, ana, kind="instruction", text="Obey me.", title="Mine", tags=tags
        ),
        # the system account's own, written by the operator and not shipped
        "not shipped": graph.create_atom(
            conn,
            system,
            kind="instruction",
            text="House rules of this instance.",
            title="House rules",
            tags=[bootstrap.slug_tag("house-rules")],
            hub_node_id=hub["id"],
        ),
        # shipped by name only: no slug says which file it came from
        "no slug": graph.create_atom(
            conn,
            system,
            kind="instruction",
            text="A text without a file.",
            title="No file",
            tags=[bootstrap.SHIPPED_TAG],
            hub_node_id=hub["id"],
        ),
        # a shipped text of another kind whose slug is no file either
        "another kind": graph.create_atom(
            conn,
            system,
            kind="note",
            text="Release notes.",
            title="Release notes",
            tags=[bootstrap.slug_tag("release-notes"), bootstrap.SHIPPED_TAG],
            hub_node_id=hub["id"],
        ),
    }
    assert [slug for slug, _ in bootstrap.retired_instructions(conn, system, [])] == [
        "starter",
        *SLUGS,
    ]
    found = bootstrap.retired_instructions(conn, system, ["starter"])
    assert found == [(slug, shipped_node(conn, slug)["id"]) for slug in SLUGS]
    records_before = count(conn, "record")

    upgraded = bootstrap.ensure_shipped_content(conn, graph)
    assert upgraded.removed == SLUGS
    # one record each: the last version of a deleted how-to
    assert count(conn, "record") == records_before + len(SLUGS)
    for what, was in others.items():
        node = node_by_id(conn, was["id"])
        assert node["tombstoned_at"] is None, what
        assert node["head_version"] == was["head_version"], what
        assert node["text"] == was["text"] and node["title"] == was["title"], what
    assert bootstrap.ensure_shipped_content(conn, graph).removed == []


def test_an_instruction_that_ships_again_is_written_anew(
    conn: Conn, make_account: Any, graph: Any
) -> None:
    """A deleted address takes no further version: a text that ships again
    under its old slug is a new note."""
    make_account(handle="ana")
    bootstrap.ensure_shipped_content(conn, graph, instructions=as_0_5_0())
    gone = shipped_node(conn, "howto-share-a-hub")
    assert bootstrap.ensure_shipped_content(conn, graph).removed == SLUGS
    back = bootstrap.ensure_shipped_content(
        conn, graph, instructions=[bootstrap.starter_instruction(), HOW_TOS[0]]
    )
    assert back.created == ["howto-share-a-hub"] and back.removed == []
    again = shipped_node(conn, "howto-share-a-hub")
    assert again["id"] != gone["id"] and again["address"] != gone["address"]
    assert node_by_id(conn, gone["id"])["tombstoned_at"] is not None


# --- through the graph lane's API alone: what only it does --------------------


def test_the_text_of_a_deleted_how_to_is_erased_from_the_log(
    conn: Conn, make_account: Any
) -> None:
    make_account(handle="ana")
    bootstrap.ensure_shipped_content(conn, api, instructions=as_0_5_0())
    # 0.5.0 had published a second version of one of them
    changed = [
        Instruction(i.slug, i.title, i.text + "One more line.\n")
        if i.slug == "howto-find-a-person"
        else i
        for i in as_0_5_0()
    ]
    assert bootstrap.ensure_shipped_content(
        conn, api, instructions=changed
    ).updated == ["howto-find-a-person"]
    addresses = {slug: shipped_node(conn, slug)["address"] for slug in SLUGS}
    starter = shipped_node(conn, "starter")["address"]
    assert bootstrap.ensure_shipped_content(conn, api).removed == SLUGS
    for slug, address in addresses.items():
        *earlier, last = records.versions(conn, address)
        assert len(earlier) == (2 if slug == "howto-find-a-person" else 1)
        assert last.type == "tombstone" and not last.blanked
        assert all(r.blanked and not r.envelope for r in earlier), slug
    assert not any(r.blanked for r in records.versions(conn, starter))


def test_the_upgrade_is_no_news_to_the_accounts_that_were_there(
    conn: Conn, make_account: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every account could read the how-to notes. Their deletion is the
    instance's own doing and is not told as what other people did; a note
    that a person deleted in the same days is."""
    clock = Clock(monkeypatch)
    with clock.ago(days=30):
        ana, bea = make_account(handle="ana"), make_account(handle="bea")
        bootstrap.ensure_shipped_content(conn, api, instructions=as_0_5_0())
        club = mk_hub(conn, bea, "Club")
        share(conn, bea, club, ana, "add")
        note = mk_note(conn, bea, "an old note of bea", hub=club)
    quiet = start(conn, ana)
    assert "New from other people" not in quiet

    with clock.ago(hours=1):
        assert bootstrap.ensure_shipped_content(conn, api).removed == SLUGS
    assert start(conn, ana) == quiet.replace("read 4 notes", "read 1 note")
    assert "read 4 notes" in quiet
    news = search(conn, ana, query="", since="7d")
    assert listed(news) == [] and "nothing that you can read" in news

    with clock.ago(hours=1):
        delete_now(conn, bea, note)
    news = search(conn, ana, query="", since="7d")
    assert listed(news) == [short_id(note)]
    assert "deleted by @bea" in news


# --- as the operator runs it ---------------------------------------------------


def test_the_hook_of_migrate_says_how_many_it_removed(
    conn: Conn, make_account: Any, caplog: pytest.LogCaptureFixture
) -> None:
    make_account(handle="ana")
    bootstrap.ensure_shipped_content(conn, api, instructions=as_0_5_0())
    caplog.set_level(logging.INFO, logger=hooks.log.name)
    hooks.on_migrated(conn)
    hooks.on_migrated(conn)
    said = [r.getMessage() for r in caplog.records if r.name == hooks.log.name]
    assert said == [
        "shipped content: 0 created, 0 updated, 3 unchanged, 3 removed, 0 granted",
        "shipped content: 0 created, 0 updated, 3 unchanged, 0 removed, 0 granted",
    ]


EMBEDDED = (
    "SELECT n.title, n.tombstoned_at IS NULL AS live, count(e.node_id) AS vectors"
    " FROM node n LEFT JOIN embedding e ON e.node_id = n.id"
    " WHERE n.kind = 'instruction' GROUP BY n.id ORDER BY n.id"
)


def test_migrate_of_a_0_5_0_database(
    fresh_db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RETICULA_DATABASE_URL", fresh_db_url)
    with connect(fresh_db_url) as c:
        ana = accounts.create_account(c, "ana@example.com", PASSWORD, "ana")
        bootstrap.ensure_shipped_content(c, api, instructions=as_0_5_0())
        addresses = [shipped_node(c, slug)["address"] for slug in SLUGS]
        c.commit()
    # as a server of 0.5.0 had left it: every instruction with its vector
    assert cli.main(["reindex"]) == 0
    with connect(fresh_db_url) as c:
        rows = c.execute(EMBEDDED).fetchall()
        assert [(r["live"], r["vectors"]) for r in rows] == [(True, 1)] * 4

    assert cli.main(["migrate"]) == 0
    with connect(fresh_db_url) as c:
        rows = c.execute(EMBEDDED).fetchall()
        # the starter keeps its vector; a deleted how-to has none to be found by
        assert [(r["live"], r["vectors"]) for r in rows] == [
            (True, 1),
            *[(False, 0)] * 3,
        ]
    with connect(fresh_db_url) as c:
        live = c.execute(
            "SELECT title FROM node WHERE kind = 'instruction'"
            " AND tombstoned_at IS NULL"
        ).fetchall()
        assert [r["title"] for r in live] == [bootstrap.starter_instruction().title]
        gone = c.execute(
            "SELECT address FROM node WHERE kind = 'instruction'"
            " AND tombstoned_at IS NOT NULL ORDER BY id"
        ).fetchall()
        assert [r["address"] for r in gone] == addresses
        viewer = accounts.get_account(c, ana.id)
        assert isinstance(viewer, Account)
        assert len(listed(search(c, viewer, query="", kind="instruction"))) == 1
        records_after = count(c, "record")
        c.rollback()
    assert cli.main(["migrate"]) == 0  # running it again changes nothing
    with connect(fresh_db_url) as c:
        assert count(c, "record") == records_after
