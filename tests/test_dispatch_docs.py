"""What an assistant reads about the installed actions is checked, not reviewed:
every published action is documented in full, every example call (in a
docstring, a shipped instruction or a reply) is a call the dispatcher would
accept today, and the paths with their arguments are pinned."""

from __future__ import annotations

import ast
import inspect
import json
import re
from pathlib import Path

import pytest

import reticula_mcp
from reticula_mcp import calls, host
from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.dispatch import Action, Bound, Help
from reticula_mcp.dispatch.skills import example_calls
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.search import handlers as search_handlers

REGISTRY = host.build_registry()
# every published method: the actions, and each package's part of the search
ACTIONS = REGISTRY.actions() + [
    p.search for p in REGISTRY.packages.values() if p.search is not None
]
CONTRACT = Path(__file__).parent / "contract"
SRC = Path(reticula_mcp.__file__).parent
INSTRUCTIONS = sorted((SRC / "content" / "instructions").glob("*.md"))

MAX_DOC = 2000  # characters of one action's docstring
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
    # own for it. No plugin ships a skill, so the skills are not searched.
    assert [(a.package, a.kinds) for a in REGISTRY.searchers()] == [("reticula", ())]
    assert REGISTRY.skills == {}


def test_the_paths_and_their_arguments_are_pinned():
    # A deliberate change: uv run python scripts/gen_contract.py
    pinned = json.loads((CONTRACT / "actions.json").read_text())
    assert json.loads(json.dumps(REGISTRY.contract())) == pinned


def test_every_package_says_what_it_is():
    for package in REGISTRY.packages.values():
        assert package.doc.summary, package.name


@pytest.mark.parametrize("action", ACTIONS, ids=ids)
def test_an_action_is_documented_in_full(action):
    doc = action.doc
    assert doc.summary, "the first line says what the action does"
    assert len(doc.summary) <= 100
    assert [p.name for p in action.params] == list(doc.args), (
        "Args has one entry per argument, in the order of the signature"
    )
    for p in action.params:
        assert p.text, f"{p.name} needs a description"
        # a fixed set of values is listed by the help itself and a yes/no
        # argument names its values; any other shows an example
        fixed = "one of" in p.type_text() or "true" in p.text
        assert fixed or "e.g." in p.text, f"{p.name} needs an example"
    assert doc.returns, "Returns says what comes back"
    text = inspect.getdoc(action.fn) or ""
    assert len(text) <= MAX_DOC
    assert not INTERNALS.search(text), INTERNALS.search(text)


@pytest.mark.parametrize("action", ACTIONS, ids=ids)
def test_the_example_of_an_action_is_a_call_it_accepts(action):
    found = list(example_calls(action.doc.example))
    assert len(found) == 1, "one example call, as <tool> {json}"
    tool, arguments = found[0]
    assert tool == action.tool
    if action.search:
        assert tool == "search" and "path" not in arguments, "a search has no path"
    else:
        assert arguments["path"] == action.path
        assert next(iter(arguments)) == "path", "the path is written first"
    assert isinstance(REGISTRY.resolve(tool, arguments), Bound)


@pytest.mark.parametrize("file", INSTRUCTIONS, ids=lambda f: f.stem)
def test_every_call_in_a_shipped_instruction_is_accepted(file):
    text = file.read_text(encoding="utf-8")
    for tool, arguments in example_calls(text):
        if tool == "search":
            assert "path" not in arguments, "a search has no path"
        else:
            assert next(iter(arguments)) == "path"
        assert isinstance(REGISTRY.resolve(tool, arguments), Bound), arguments
    assert not OLD_CALL.search(text), OLD_CALL.search(text)


def test_the_instructions_show_calls():
    shown = {f.stem for f in INSTRUCTIONS if list(example_calls(f.read_text()))}
    assert {"starter", "howto-share-a-hub", "howto-organise-notes"} <= shown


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
    # calls.TOOLS repeats the plugin's tags, so that a handler can name a call
    # without loading the dispatcher
    package = REGISTRY.packages["reticula"]
    tagged = {name: action.tool for name, action in package.actions.items()}
    tagged["search"] = package.search.tool
    assert tagged == calls.TOOLS
    assert calls.call("link", ref="3f9a2c", to="<hub>") == (
        'create {"path": "reticula/link", "ref": "3f9a2c", "to": "<hub>"}'
    )
    assert calls.call("search", q="é", t="hub") == 'search {"q": "é", "t": "hub"}'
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


# An action is a thin wrapper over the handler of its name: the same
# arguments in the same order with the same defaults, but for the three that
# are written short.
SHORT = {"query": "q", "kind": "t", "depth": "hops"}
WRAPPED = {
    "start": content_handlers.start, "search": search_handlers.search,
    "get": search_handlers.get, "put": graph_handlers.put,
    "edit": graph_handlers.edit, "link": graph_handlers.link,
    "delete": graph_handlers.delete, "share": graph_handlers.share,
}  # fmt: skip


@pytest.mark.parametrize("name", WRAPPED)
def test_an_action_takes_the_arguments_of_the_handler_of_its_name(name):
    package = REGISTRY.packages["reticula"]
    action = package.search if name == "search" else package.actions[name]
    assert action is not None
    declared = list(inspect.signature(WRAPPED[name]).parameters.values())
    assert [p.name for p in declared[:2]] == ["conn", "viewer"], name
    rest = declared[2:]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in rest), name
    assert [p.name for p in action.params] == [SHORT.get(p.name, p.name) for p in rest]
    for ours, theirs in zip(action.params, rest, strict=True):
        if theirs.default is inspect.Parameter.empty:
            assert ours.required, ours.name
        else:
            assert ours.default == theirs.default, ours.name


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
