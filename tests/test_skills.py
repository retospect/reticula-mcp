"""The how-to guides of the shipped plugin: skills, markdown files beside the
plugin's module (``plugins/reticula/skills``). Up to 0.5.0 they were
instruction notes; what was demanded of those files is demanded here.

An assistant finds a guide with the search for skills, reads it with
``skill/get``, and is told of one by a plain search only when the guide fits
what it searched for. ``start`` names them all. Everything here goes through
the real registry and, where a call is made, a real database."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from mcp_dispatch import Bound, DispatchError, Skill
from mcp_dispatch.skills import split

import reticula_mcp
from reticula_mcp import accounts, calls, host
from reticula_mcp.accounts import Account
from reticula_mcp.content import bootstrap
from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.db import connect
from reticula_mcp.db.pool import Conn
from reticula_mcp.graph import api
from reticula_mcp.search import handlers as search_handlers
from reticula_mcp.web.texts import STANDING_LINE
from tests.auth_support import run_mcp, start_live
from tests.conftest import PASSWORD
from tests.graph_support import mk_hub, mk_note
from tests.search_support import use_hash_embedder

REGISTRY = host.build_registry()
SKILLS_DIR = Path(reticula_mcp.__file__).parent / "plugins" / "reticula" / "skills"
FILES = sorted(SKILLS_DIR.glob("*.md"))
NAMES = [
    "find-a-person", "organise-notes", "report-a-problem", "share-a-hub",
    "tag-and-link-notes", "use-reticula-as-memory",
]  # fmt: skip
#: every (skill, question it says it answers)
ANSWERS = [(s.name, answer) for s in REGISTRY.skills.values() for answer in s.answers]
READ_ONE = 'next: get {"path": "skill/get", "name": "<name>"} reads one'
UNASKED = (
    "How-to guides that fit what you asked for (read one with"
    ' get {"path": "skill/get", "name": "<name>"}):'
)
#: a line of a list of guides: "- <name> (<package>): <title>: <summary>"
LINE = re.compile(r"^- ([a-z0-9-]+) \(reticula\): (.+)$")


@pytest.fixture(autouse=True)
def _hash_embedder(monkeypatch: pytest.MonkeyPatch) -> None:
    use_hash_embedder(monkeypatch)


@pytest.fixture
def me(make_account: Any) -> Account:
    return make_account(handle="ada")


def call(conn: Conn, viewer: Account, tool: str, **arguments: Any) -> str:
    found = REGISTRY.resolve(tool, arguments)
    assert isinstance(found, Bound)
    return found.run(host.Call(conn, viewer))


def named(reply: str) -> list[str]:
    """The names of the guides a reply lists, in the order printed."""
    return [m.group(1) for ln in reply.splitlines() if (m := LINE.match(ln))]


def line_of(skill: Skill) -> str:
    return f"- {skill.name} (reticula): {skill.title}: {skill.summary}"


# ------------------------------------------------------------------ the files


def test_the_shipped_plugin_ships_six_skills() -> None:
    assert [f.stem for f in FILES] == NAMES == list(REGISTRY.skills)
    # nothing is generated from the guides: the folder holds them and no more
    assert sorted(f.name for f in SKILLS_DIR.iterdir() if f.is_file()) == [
        f.name for f in FILES
    ]
    for skill in REGISTRY.skills.values():
        assert skill.package == "reticula" and skill.file in FILES
        # a summary is one line of every `start`, after the guide's name
        assert skill.summary and "\n" not in skill.summary, skill.name
        assert len(skill.summary) <= 120, skill.name
        assert len(skill.answers) >= 3, skill.name


def test_no_skill_file_is_80_lines_or_longer() -> None:
    assert len(FILES) == 6
    for path in FILES:
        lines = path.read_text(encoding="utf-8").splitlines()
        assert len(lines) < 80, path.name
        assert lines[0] == "---", f"{path.name} starts with its header"
        header, body = split(path.read_text(encoding="utf-8"))
        assert set(header) == {"title", "summary", "answers"}, path.name
        # the guide itself begins with its title, as the instruction file did
        assert body.splitlines()[0].startswith("# How to "), path.name


def test_skill_files_use_plain_punctuation() -> None:
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text and "\u2013" not in text, path.name
        assert all(ord(ch) < 0x2000 for ch in text), f"{path.name}: non-text symbol"


def test_the_standing_line_of_the_guide_is_the_one_of_the_connect_page() -> None:
    # the person pastes it from either place: it is one line, word for word
    text = REGISTRY.skills["use-reticula-as-memory"].text
    assert [ln.strip() for ln in text.splitlines()].count(STANDING_LINE) == 1
    assert STANDING_LINE.startswith("Use the Reticula connector as long-term memory:")
    # and it names the start call as a client of the five tools makes it
    assert "(the tool get with the path reticula/start)" in STANDING_LINE
    assert calls.call("start") == 'get {"path": "reticula/start"}'


# --------------------------------------------------- found, listed and read


@pytest.mark.parametrize(("name", "answer"), ANSWERS, ids=[a for _, a in ANSWERS])
def test_a_skill_is_found_by_each_question_it_answers(
    conn: Conn, me: Account, name: str, answer: str
) -> None:
    found = REGISTRY.resolve("search", {"q": answer, "t": "skill"})
    assert isinstance(found, Bound) and found.action.package == "skill"
    assert not found.others, "the search for skills asks the skills alone"
    reply = found.run(host.Call(conn, me))
    assert name in named(reply)[:3], reply
    assert reply.splitlines()[-1] == READ_ONE
    assert "[reticula]" not in reply and "[skill]" not in reply


def test_every_skill_says_which_questions_it_answers() -> None:
    assert {name for name, _ in ANSWERS} == set(NAMES)
    assert len(ANSWERS) == len(set(ANSWERS)) >= 18


def test_skill_list_lists_six(conn: Conn, me: Account) -> None:
    reply = call(conn, me, "get", path="skill/list")
    assert reply.splitlines() == [
        *(line_of(skill) for skill in REGISTRY.skills.values()),
        READ_ONE,
    ]
    assert named(reply) == NAMES


@pytest.mark.parametrize("name", NAMES)
def test_skill_get_returns_the_guide_and_its_calls_are_accepted(
    conn: Conn, me: Account, name: str
) -> None:
    text = call(conn, me, "get", path="skill/get", name=name)
    file = SKILLS_DIR / f"{name}.md"
    # the guide without its header, which is for the search
    assert text == split(file.read_text(encoding="utf-8"))[1]
    assert text.startswith("# How to ") and "answers:" not in text
    assert file.read_text(encoding="utf-8").endswith(text + "\n")
    shown = list(REGISTRY.example_calls(text))
    for tool, arguments in shown:
        if tool == "search":
            assert "path" not in arguments, "a search has no path"
        else:
            assert next(iter(arguments)) == "path"
        assert isinstance(REGISTRY.resolve(tool, arguments), Bound), arguments
    # what the index says it uses is what it shows
    uses = []
    for tool, arguments in shown:
        path = "search" if tool == "search" else arguments["path"]
        if path not in uses:
            uses.append(path)
    assert tuple(uses) == REGISTRY.skills[name].uses


def test_the_guides_show_calls() -> None:
    # as the instruction files did: a threshold, so that a change of the
    # form in which a call is written does not empty the check above
    counts = {
        name: len(list(REGISTRY.example_calls(skill.text)))
        for name, skill in REGISTRY.skills.items()
    }
    assert sum(counts.values()) >= 12, counts
    assert counts["share-a-hub"] >= 6 and counts["organise-notes"] >= 4
    # the one guide that is about the app's own settings makes no call
    assert [name for name, n in counts.items() if n == 0] == ["use-reticula-as-memory"]


def test_a_guide_that_points_to_another_names_one_that_exists(
    conn: Conn, me: Account
) -> None:
    texts = {name: skill.text for name, skill in REGISTRY.skills.items()}
    texts["starter"] = bootstrap.starter_instruction().text
    pointed = [
        (where, arguments["name"])
        for where, text in texts.items()
        for tool, arguments in REGISTRY.example_calls(text)
        if tool != "search" and arguments["path"] == "skill/get"
    ]
    assert ("share-a-hub", "find-a-person") in pointed
    for where, name in pointed:
        if name == "<name>":  # a blank to fill, in the starter
            assert where == "starter"
            continue
        assert call(conn, me, "get", path="skill/get", name=name) == texts[name], where


def test_a_skill_that_does_not_exist_is_not_found(conn: Conn, me: Account) -> None:
    with pytest.raises(DispatchError) as refused:
        call(conn, me, "get", path="skill/get", name="howto-share-a-hub")
    assert refused.value.code == "NotFound"
    assert refused.value.render() == (
        "[error:NotFound] no skill is called 'howto-share-a-hub'\n"
        'hint: get {"path": "skill/list"} lists them'
    )


# ---------------------------------------------------------------------- start


def test_start_lists_the_guides_with_the_call_that_reads_one(
    conn: Conn, me: Account
) -> None:
    reply = call(conn, me, "get", path="reticula/start")
    assert reply == content_handlers.start(conn, me)
    lines = reply.splitlines()
    head = 'How-to guides of this server (read one with get {"path": "skill/get", "name": "<name>"}):'
    at = lines.index(head)
    assert lines.count(head) == 1
    listed = lines[at + 1 : at + 6]
    # exactly the registry's skills, by name, each with what it is for; but
    # for the guide of a connection's first conversation, which the first
    # start points to and no start lists
    assert listed == [
        f"- {skill.name}: {skill.summary}"
        for skill in REGISTRY.skills.values()
        if skill.name != content_handlers.ONBOARDING_GUIDE
    ]
    assert content_handlers.ONBOARDING_GUIDE in REGISTRY.skills
    assert not lines[at + 6].startswith("- ")
    assert host.guides() == [(s.name, s.summary) for s in REGISTRY.skills.values()]
    # the call the reply shows is one the registry accepts, with the blank
    # and with each name the reply lists, and it answers with that guide
    ((tool, arguments),) = REGISTRY.example_calls(head)
    assert (tool, arguments) == ("get", {"path": "skill/get", "name": "<name>"})
    assert isinstance(REGISTRY.resolve(tool, arguments), Bound)
    for line in listed:
        name = line[2:].split(":")[0]
        found = REGISTRY.resolve(tool, {**arguments, "name": name})
        assert isinstance(found, Bound)
        text = found.run(host.Call(conn, me))
        assert text == REGISTRY.skills[name].text and len(text) > 500
    # every call the whole reply names is accepted
    for tool, arguments in REGISTRY.example_calls(reply):
        assert isinstance(REGISTRY.resolve(tool, arguments), Bound), arguments
    assert len(lines) <= 60


def test_start_names_the_guides_between_the_hubs_and_the_next_line(
    conn: Conn, me: Account
) -> None:
    hub = mk_hub(conn, me, "Dogs")
    mk_note(conn, me, "Mira walks the dog at seven", hub=hub)
    lines = content_handlers.start(conn, me).splitlines()
    at = lines.index(f"How-to guides of this server (read one with {calls.guide()}):")
    # an empty line sets them off from the hubs, whose names people chose
    assert lines[at - 1] == "" and lines[at - 2].startswith('- "Dogs"')
    # an account with notes: the list is followed by the last line at once
    assert lines[at + 6 :] == [lines[-1]] and lines[-1].startswith("next: ")


# ------------------------------------------------- a plain search and the skills


def test_a_plain_search_names_a_guide_that_fits_after_the_notes(
    conn: Conn, me: Account
) -> None:
    mk_note(conn, me, "How we share a hub with the vet", title="Vet hub")
    asked = "share a hub with someone"
    reply = call(conn, me, "search", q=asked)
    notes, guides = reply.split("\n\n[skill]\n")
    assert notes == "[reticula]\n" + search_handlers.search(conn, me, query=asked)
    assert "Vet hub" in notes
    assert reply.count("[reticula]") == reply.count("[skill]") == 1
    lines = guides.splitlines()
    # first what these lines are and how one is read, then the guides
    assert lines[0] == UNASKED
    assert lines[1] == line_of(REGISTRY.skills["share-a-hub"])
    # only what fits well, three at most: not every guide with "hub" in it
    assert 1 <= len(named(guides)) <= 3 and len(lines) == len(named(guides)) + 1
    assert "organise-notes" not in named(guides)
    # the call it begins with reads the guide it names
    ((tool, arguments),) = REGISTRY.example_calls(lines[0])
    text = call(conn, me, tool, **{**arguments, "name": named(guides)[0]})
    assert text.startswith("# How to share a hub")


def test_a_plain_search_that_fits_no_guide_is_the_search_of_the_notes(
    conn: Conn, me: Account
) -> None:
    mk_note(conn, me, "The labrador sleeps on the sofa", title="Labrador")
    mk_hub(conn, me, "Dog care")
    # no word of a guide, and one word of several: one is too little
    for asked in ("labrador", "zzzz", "hub", "share", "notes about the dog"):
        reply = call(conn, me, "search", q=asked)
        assert reply == search_handlers.search(conn, me, query=asked), asked
        assert "[reticula]" not in reply and "[skill]" not in reply, asked
        assert "skill/get" not in reply and not named(reply), asked
    assert "Labrador" in call(conn, me, "search", q="labrador")


def test_a_search_for_another_kind_names_no_guide(conn: Conn, me: Account) -> None:
    mk_hub(conn, me, "Share a hub with someone")
    asked = "share a hub with someone"
    for kind in ("hub", "note", "person", "instruction"):
        reply = call(conn, me, "search", q=asked, t=kind)
        assert reply == search_handlers.search(conn, me, query=asked, kind=kind)
        assert "[skill]" not in reply and "skill/get" not in reply, kind


def test_a_search_for_skills_names_the_guide_and_no_note(
    conn: Conn, me: Account
) -> None:
    mk_note(conn, me, "share share share", title="Share everything")
    reply = call(conn, me, "search", q="share", t="skill")
    lines = reply.splitlines()
    assert lines[0] == line_of(REGISTRY.skills["share-a-hub"])
    assert lines[-1] == READ_ONE and len(named(reply)) == len(lines) - 1
    assert "Share everything" not in reply
    assert "[reticula]" not in reply and "[skill]" not in reply
    # one word is enough when the guides are asked for; none is no match
    assert call(conn, me, "search", q="labrador", t="skill") == (
        'No skill matches.\nnext: get {"path": "skill/list"} lists them all'
    )


def test_a_search_for_instructions_finds_the_starter_and_no_how_to(
    conn: Conn, me: Account
) -> None:
    accounts.ensure_system_account(conn)
    bootstrap.ensure_shipped_content(conn, api)
    reply = call(conn, me, "search", q="", t="instruction")
    assert reply.splitlines()[0].startswith("list kind=instruction: 1 of 1,")
    assert '"Starting instruction"' in reply and "How to" not in reply


# ------------------------------------------------------------ over the wire


def test_a_connected_assistant_finds_and_reads_a_guide(fresh_db_url: str) -> None:
    """Through the server as it runs: the skills from the generated index,
    the calls in the activity log by their paths."""
    with connect(fresh_db_url) as conn:
        me = accounts.create_account(conn, "ada@example.com", PASSWORD, "ada")
        token = accounts.mint_token(conn, me, "test")
        conn.commit()

    async def work(session: Any, init: Any) -> list[str]:
        said = []
        for tool, arguments in (
            ("get", {"path": "reticula/start"}),
            ("search", {"q": "share a hub with someone"}),
            ("search", {"q": "how do I link two notes?", "t": "skill"}),
            ("get", {"path": "skill/get", "name": "tag-and-link-notes"}),
            ("get", {"path": "skill/get?"}),
        ):
            result = await session.call_tool(tool, arguments)
            said.append(result.content[0].text)
        return said

    with start_live(fresh_db_url) as live:
        started, plain, asked, guide, helped = run_mcp(live, token, work)
    # the log is written when the server stops, at the latest
    rows = live.sql(
        "SELECT tool, outcome FROM activity WHERE account_id = %s ORDER BY at",
        (me.id,),
    )
    for skill in REGISTRY.skills.values():
        # every guide but the one the first start of a connection points to
        listed = f"- {skill.name}: {skill.summary}" in started.splitlines()
        assert listed == (skill.name != content_handlers.ONBOARDING_GUIDE)
    assert plain.startswith("[reticula]\n")
    assert plain.split("\n\n[skill]\n")[1].splitlines()[1] == line_of(
        REGISTRY.skills["share-a-hub"]
    )
    assert named(asked)[0] == "tag-and-link-notes"
    assert guide == REGISTRY.skills["tag-and-link-notes"].text
    assert "name" in helped and "share-a-hub" in helped
    # help runs nothing and is no line of the log
    assert [(r["tool"], r["outcome"]) for r in rows] == [
        ("reticula/start", "ok"),
        ("search", "ok"),
        ("search", "ok"),
        ("skill/get", "ok"),
    ]
