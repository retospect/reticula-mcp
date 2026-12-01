"""What an assistant reads about the installed actions is checked, not reviewed:
every published action is documented in full (the check of mcp-dispatch),
every example call (in a docstring, the shipped instruction, a skill or a
reply) is a call the dispatcher would accept today. Nothing is pinned in a
file: the scenario tests call the actions and say what holds."""

from __future__ import annotations

import ast
import inspect
import json
import re
from pathlib import Path

import pytest
from mcp_dispatch import Action, Bound, Help, check
from mcp_dispatch.skills import example_calls

import reticula_mcp
from reticula_mcp import calls, host, server
from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.plugins.reticula import Reticula
from reticula_mcp.search import handlers as search_handlers

REGISTRY = host.build_registry()
# every published method: the actions, and each package's part of the search
ACTIONS = REGISTRY.actions() + [
    p.search for p in REGISTRY.packages.values() if p.search is not None
]
SRC = Path(reticula_mcp.__file__).parent
INSTRUCTIONS = sorted((SRC / "content" / "instructions").glob("*.md"))
# the how-to guides: skills of the shipped plugin (notes up to 0.5.0)
SKILLS = sorted((SRC / "plugins" / "reticula" / "skills").glob("*.md"))
GUIDES = [
    "find-a-person", "organise-notes", "report-a-problem", "share-a-hub",
    "tag-and-link-notes", "use-reticula-as-memory",
]  # fmt: skip

# names of the code's insides have no place in what an assistant reads
INTERNALS = re.compile(r"\.py\b|reticula_mcp|handlers?\b|\bconn\b|\bSQL\b|\btable\b")
# a call as the nine tools of 0.5.0 took it: put(hub=...), search(query="...")
OLD_CALL = re.compile(
    r"\b(start|profile|search|get|put|edit|link|delete|share)\((\)|[a-z_]+=|ref\b|hub\b)"
)


def ids(action: Action) -> str:
    return f"{action.package}:{action.path}"


def test_the_shipped_packages_are_installed_through_the_entry_point():
    assert sorted(REGISTRY.packages) == ["reticula", "skill"]
    assert sorted(REGISTRY.packages["reticula"].actions) == [
        "access", "delete", "edit", "get", "link", "profile", "put", "rename",
        "share", "start",
    ]  # fmt: skip
    assert sorted(REGISTRY.packages["skill"].actions) == ["get", "list"]
    # the search is one tool; a package has its part of it and no path of its
    # own for it. The shipped plugin ships skills, so the skills are searched
    # too: by the kind "skill", which is theirs alone.
    assert [(a.package, a.kinds) for a in REGISTRY.searchers()] == [
        ("reticula", ()),
        ("skill", ("skill",)),
    ]
    assert list(REGISTRY.skills) == GUIDES == [f.stem for f in SKILLS]
    assert {s.package for s in REGISTRY.skills.values()} == {"reticula"}
    for skill in REGISTRY.skills.values():
        assert skill.file in SKILLS and skill.title and skill.summary, skill.name


def test_every_package_says_what_it_is():
    for package in REGISTRY.packages.values():
        assert package.doc.summary, package.name


def test_everything_an_assistant_reads_passes_the_check_of_the_library():
    # `uv run mcp-dispatch check` in CI terms: every action documented in
    # full, every example a call its action accepts, every page of help made,
    # and the calls that the texts of the host itself name.
    assert check.plugins(REGISTRY), "the shipped plugin was not found"
    texts = {
        "the instructions": host.INSTRUCTIONS,
        "the search's description": host.SEARCH_DESCRIPTION,
        **{f"the description of `{name}`": d for name, d in host.DESCRIPTIONS.items()},
        **{
            f"instructions/{f.name}": f.read_text(encoding="utf-8")
            for f in INSTRUCTIONS
        },
    }
    assert check.problems(host.dispatch(), texts=texts) == []
    # the same for the plugin class alone, as a package's own tests run it
    assert check.integrity({"reticula": Reticula}, tools=host.TOOLS) == []
    # what `uv run mcp-dispatch check` then prints
    assert check.summary(host.dispatch()).startswith(
        "ok: 1 package, 11 published methods, 6 skills. "
    )


def test_the_host_tells_a_client_what_the_server_tells_it():
    assert host.dispatch().initial_message == host.INSTRUCTIONS == server.INSTRUCTIONS


@pytest.mark.parametrize("action", ACTIONS, ids=ids)
def test_a_docstring_names_nothing_of_the_codes_insides(action):
    text = inspect.getdoc(action.fn) or ""
    assert not INTERNALS.search(text), INTERNALS.search(text)


@pytest.mark.parametrize("action", ACTIONS, ids=ids)
def test_the_example_of_an_action_goes_through_its_tool_with_its_path_first(action):
    ((tool, arguments),) = example_calls(action.doc.example)
    assert tool == action.tool
    if action.search:
        assert tool == "search" and "path" not in arguments, "a search has no path"
    else:
        assert next(iter(arguments)) == "path" and arguments["path"] == action.path
    assert isinstance(REGISTRY.resolve(tool, arguments), Bound)


@pytest.mark.parametrize("file", INSTRUCTIONS + SKILLS, ids=lambda f: f.stem)
def test_every_call_in_a_shipped_instruction_or_skill_is_accepted(file):
    text = file.read_text(encoding="utf-8")
    for tool, arguments in example_calls(text):
        if tool == "search":
            assert "path" not in arguments, "a search has no path"
        else:
            assert next(iter(arguments)) == "path"
        assert isinstance(REGISTRY.resolve(tool, arguments), Bound), arguments
    assert not OLD_CALL.search(text), OLD_CALL.search(text)


def test_the_instructions_show_calls():
    assert [f.stem for f in INSTRUCTIONS] == ["starter"]
    shown = {
        f.stem for f in INSTRUCTIONS + SKILLS if list(example_calls(f.read_text()))
    }
    assert {"starter", "share-a-hub", "organise-notes"} <= shown
    # all but the one guide that is about the app's settings and makes no call
    assert shown == {"starter", *GUIDES} - {"use-reticula-as-memory"}


def test_the_texts_a_client_reads_first_show_calls_that_are_accepted():
    texts = [host.INSTRUCTIONS, *host.DESCRIPTIONS.values(), host.SEARCH_DESCRIPTION]
    for text in texts:
        assert not OLD_CALL.search(text)
    assert list(host.DESCRIPTIONS) == ["get", "create", "destroy", "share"]
    for tool, text in host.DESCRIPTIONS.items():
        # the example of a tool's description goes through that tool
        (example,) = re.findall(r"e\.g\. (\{.*?\})\. End the path", text)
        assert isinstance(REGISTRY.resolve(tool, json.loads(example)), Bound)


def test_the_searches_a_client_reads_first_are_accepted():
    # the search takes no path: what its description and the instructions
    # show of it is the arguments alone
    for text in (host.SEARCH_DESCRIPTION, host.INSTRUCTIONS):
        shown = [json.loads(found) for found in re.findall(r'\{"q": .*?\}', text)]
        assert shown, text
        for arguments in shown:
            assert isinstance(REGISTRY.resolve("search", arguments), Bound), arguments
    # the one path the description names is help, which runs nothing
    assert '{"path": "search?"}' in host.SEARCH_DESCRIPTION
    assert isinstance(REGISTRY.resolve("search", {"path": "search?"}), Help)


def test_a_reply_names_a_call_through_the_tool_of_its_action():
    # the tool is read off the action's tag when a call is named: no table
    # repeats it
    package = REGISTRY.packages["reticula"]
    for name, action in package.actions.items():
        assert calls.tool(name) == action.tool, name
    assert calls.tool("search") == package.search.tool == "search"
    with pytest.raises(KeyError):
        calls.tool("no-such-action")
    assert calls.call("link", ref="3f9a2c", to="<hub>") == (
        'create {"path": "reticula/link", "ref": "3f9a2c", "to": "<hub>"}'
    )
    assert calls.call("search", q="é", t="hub") == 'search {"q": "é", "t": "hub"}'
    # the call that reads a how-to guide goes through the skill package's get
    assert calls.guide() == 'get {"path": "skill/get", "name": "<name>"}'
    assert calls.guide("share-a-hub") == (
        'get {"path": "skill/get", "name": "share-a-hub"}'
    )
    for shown in (calls.guide(), calls.guide("share-a-hub")):
        ((tool, arguments),) = REGISTRY.example_calls(shown)
        found = REGISTRY.resolve(tool, arguments)
        assert isinstance(found, Bound) and found.action.path == "skill/get"
        assert tool == found.action.tool == REGISTRY.read_tool
    assert calls.cut("a  b\nc", 100) == "a b c" and calls.cut("abcdef", 4) == "abc…"


def _strings(tree: ast.AST) -> list[tuple[int, str]]:
    """The text of every string in a module that is not a docstring."""
    docs = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        )
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    return [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docs
    ]


def test_no_text_of_the_server_names_a_call_in_the_old_form():
    # Replies and hints name a call as it is sent, through calls.call. A
    # string in the code that still says put(hub=...) would teach a call
    # that no tool takes.
    found = [
        f"{file.relative_to(SRC)}:{line}: {text.strip()[:80]}"
        for file in sorted(SRC.rglob("*.py"))
        for line, text in _strings(ast.parse(file.read_text(encoding="utf-8")))
        if OLD_CALL.search(text)
    ]
    assert found == []


# An action is the handler itself, tagged where it is defined: the function
# the scenario tests call is the function the dispatcher runs.
SHORT = {"query": "q", "kind": "t", "depth": "hops"}
HANDLERS = {
    "start": content_handlers.start, "profile": content_handlers.profile,
    "rename": content_handlers.rename, "search": search_handlers.search,
    "get": search_handlers.get, "put": graph_handlers.put,
    "edit": graph_handlers.edit, "link": graph_handlers.link,
    "delete": graph_handlers.delete, "share": graph_handlers.share,
    "access": graph_handlers.access,
}  # fmt: skip


@pytest.mark.parametrize("name", HANDLERS)
def test_an_action_is_the_handler_of_its_name_and_no_wrapper(name):
    package = REGISTRY.packages["reticula"]
    action = package.search if name == "search" else package.actions[name]
    assert action is not None and action.fn is HANDLERS[name]
    # the host hands it the connection and the viewer, by those names
    assert action.hands == ("conn", "viewer")


def test_every_published_method_is_a_handler_of_a_lane():
    package = REGISTRY.packages["reticula"]
    assert sorted([*package.actions, "search"]) == sorted(HANDLERS)
    assert Reticula.modules == (content_handlers, graph_handlers, search_handlers)
    # the class defines no action of its own: nothing wraps a handler
    assert not [n for n, m in vars(Reticula).items() if callable(m)]


def test_every_call_that_is_shown_to_an_assistant_runs(conn, make_account, monkeypatch):
    # The example of each action and each call a guide names, run once as an
    # account, each in a part of the transaction that is rolled back. A call
    # that its action refuses (a blank such as "<hub>" names nothing) has
    # reached the handler, which is what is asked: a handler that asks the
    # host for a thing it does not hand over, or raises, is named here.
    from contextlib import contextmanager

    from reticula_mcp.errors import ReticulaError
    from tests.search_support import use_hash_embedder

    use_hash_embedder(monkeypatch)
    me = make_account()

    @contextmanager
    def one():
        with conn.transaction(force_rollback=True):
            yield host.Call(conn, me)

    dispatch = host.dispatch()
    shown = check.shown_calls(dispatch.registry)
    assert len(shown) > 30
    assert {where for where, _, _ in shown} >= {
        f"reticula/{name}" for name in HANDLERS if name != "search"
    }
    assert check.run_problems(dispatch, one, refusals=(ReticulaError,)) == []


def test_the_short_names_are_the_only_names():
    for action in ACTIONS:
        assert not set(SHORT) & {p.name for p in action.params}, action.path


def test_which_tool_each_action_goes_through():
    tools = {name: a.tool for name, a in REGISTRY.packages["reticula"].actions.items()}
    assert tools == {
        "start": "get", "profile": "get", "get": "get", "access": "get",
        "put": "create", "edit": "create", "link": "create", "rename": "create",
        "delete": "destroy", "share": "share",
    }  # fmt: skip
    assert REGISTRY.action("reticula", "profile").params == ()
