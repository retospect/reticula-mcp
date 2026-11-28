"""The dispatcher on a toy plugin: paths, risk levels, reflection, help."""

from __future__ import annotations

from typing import Any, Literal

import pytest

from reticula_mcp.dispatch import (
    CREATE,
    DESTROY,
    GET,
    Bound,
    DispatchError,
    Help,
    Plugin,
    Registry,
    Tool,
    action,
    lenient,
    searches,
    standard_tools,
)
from reticula_mcp.dispatch import registry as registry_module
from reticula_mcp.dispatch.docs import parse
from reticula_mcp.dispatch.registry import MAX_CALLS, label, repaired, report
from reticula_mcp.dispatch.skills import example_calls

CALLS: list[tuple[str, dict]] = []


class Flipper(Plugin):
    """Flips things over, for the tests."""

    @action(GET)
    def look(self, call: Any, *, thing: str, times: int = 1) -> str:
        """Look at a thing.

        Args:
            thing: What to look at, e.g. "coin".
            times: How often, e.g. 2.

        Returns:
            What was seen.

        Example:
            get {"path": "flipper/look", "thing": "coin"}
        """
        # internal: this comment must never reach the help
        CALLS.append(("look", {"thing": thing, "times": times}))
        return f"saw {thing} x{times}"

    @action(CREATE, kinds=["coin"])
    def flip(
        self,
        call: Any,
        *,
        side: Literal["heads", "tails"],
        tags: list[str] | None = None,
    ) -> str:
        """Flip a coin.

        Args:
            side: The side to land on, e.g. "heads".
            tags: Labels, e.g. ["lucky"].

        Returns:
            The side.

        Example:
            create {"path": "flipper/flip", "side": "heads"}
        """
        CALLS.append(("flip", {"side": side, "tags": tags}))
        return side

    @action(DESTROY)
    def smash(self, call: Any) -> str:
        """Smash the coin."""
        CALLS.append(("smash", {}))
        return "gone"

    def internal(self, call: Any) -> str:
        return "never published"

    def _helper(self) -> str:
        return "never published"


@pytest.fixture
def registry() -> Registry:
    CALLS.clear()
    found = Registry()
    found.register("flipper", Flipper)
    return found


def run(found: Help | Bound) -> str:
    assert isinstance(found, Bound)
    return found.run(None)


def refused(registry: Registry, tool: str, arguments: dict) -> DispatchError:
    with pytest.raises(DispatchError) as caught:
        registry.resolve(tool, arguments)
    assert CALLS == []  # a refused call reaches no function
    return caught.value


def test_a_path_calls_the_function_with_flat_arguments(registry):
    answer = run(registry.resolve("get", {"path": "flipper/look", "thing": "coin"}))
    assert answer == "saw coin x1"
    assert CALLS == [("look", {"thing": "coin", "times": 1})]


def test_only_tagged_methods_are_actions(registry):
    assert sorted(registry.packages["flipper"].actions) == ["flip", "look", "smash"]
    for name in ("internal", "_helper", "skills_dir"):
        err = refused(registry, "get", {"path": f"flipper/{name}"})
        assert err.code == "NotFound"


def test_a_path_through_the_wrong_tool_is_refused_and_names_the_right_one(registry):
    for tool in ("get", "destroy", "share"):
        err = refused(registry, tool, {"path": "flipper/flip", "side": "heads"})
        assert err.code == "BadInput"
        assert "`create`" in err.message and f"`{tool}`" in err.message
    err = refused(registry, "create", {"path": "flipper/smash"})
    assert "`destroy`" in err.message


def test_a_package_that_is_not_installed_says_so(registry):
    err = refused(registry, "get", {"path": "pcb/route"})
    assert err.code == "NotFound" and "'pcb'" in err.message
    assert err.hint == "installed: flipper"


@pytest.mark.parametrize(
    "path", [None, "", "  ", 5, "flipper", "a/b/c", "/look", "flipper/"]
)
def test_a_path_is_package_then_action(registry, path):
    err = refused(registry, "get", {"path": path, "thing": "coin"})
    assert err.code == "BadInput" and "<package>/<action>" in err.message


def test_unknown_missing_and_wrongly_typed_arguments_come_from_the_signature(registry):
    err = refused(registry, "get", {"path": "flipper/look", "times": "often", "x": 1})
    assert err.code == "BadInput"
    assert "unknown argument `x`" in err.message
    assert "`thing` is missing" in err.message
    assert "`times`" in err.message and "integer" in err.message
    assert err.hint.startswith("flipper/look(thing, times=1)")
    # a string is not taken for a number's name, a number not for a string
    err = refused(registry, "get", {"path": "flipper/look", "thing": 5})
    assert "`thing`" in err.message and "string" in err.message
    # a fixed set of values is enforced and listed
    err = refused(registry, "create", {"path": "flipper/flip", "side": "edge"})
    assert '"heads", "tails"' in err.message


def test_values_are_converted_as_the_hints_say(registry):
    run(registry.resolve("get", {"path": "flipper/look", "thing": "c", "times": "3"}))
    # a list sent as its JSON text, as some clients do
    run(
        registry.resolve(
            "create", {"path": "flipper/flip", "side": "tails", "tags": '["a", "b"]'}
        )
    )
    assert CALLS == [
        ("look", {"thing": "c", "times": 3}),
        ("flip", {"side": "tails", "tags": ["a", "b"]}),
    ]


@pytest.mark.parametrize("tool", ["get", "create", "destroy", "share"])
def test_a_question_mark_returns_help_on_any_tool_and_calls_nothing(registry, tool):
    for path in ("?", "flipper/?", "flipper?", "flipper/smash?", "flipper/flip/side?"):
        found = registry.resolve(tool, {"path": path, "side": "heads", "junk": 1})
        assert isinstance(found, Help) and found.text
    assert CALLS == []


def test_help_walks_from_packages_to_one_argument(registry):
    def ask(path: str) -> str:
        found = registry.resolve("get", {"path": path})
        assert isinstance(found, Help)
        return found.text

    assert "- flipper: Flips things over, for the tests." in ask("?")
    package = ask("flipper/?")
    assert "through `get`:\n- flipper/look: Look at a thing." in package
    assert "through `create`:\n- flipper/flip: Flip a coin." in package
    assert "through `destroy`:\n- flipper/smash: Smash the coin." in package
    assert "internal" not in package and "_helper" not in package
    one = ask("flipper/flip?")
    assert one.startswith("flipper/flip (tool: create): Flip a coin.")
    assert "Works on: coin" in one
    assert '- side (one of "heads", "tails"; required): The side to land on' in one
    assert '- tags (list of string; default null): Labels, e.g. ["lucky"].' in one
    assert 'Example: create {"path": "flipper/flip", "side": "heads"}' in one
    assert ask("flipper/flip/?") == one
    assert ask("flipper/look/times?") == (
        "flipper/look/times (integer; default 1): How often, e.g. 2."
    )
    assert "Arguments: none" in ask("flipper/smash?")
    # the comment block below a docstring is not part of the help
    assert "internal" not in ask("flipper/look?")


def test_help_for_what_is_not_there(registry):
    assert refused(registry, "get", {"path": "pcb/?"}).code == "NotFound"
    assert refused(registry, "get", {"path": "flipper/fly?"}).code == "NotFound"
    err = refused(registry, "get", {"path": "flipper/look/speed?"})
    assert err.code == "NotFound" and err.hint == "flipper/look(thing, times=1)"
    err = refused(registry, "get", {"path": "flipper/look/times/more?"})
    assert err.code == "BadInput"


def test_what_cannot_be_an_action_is_refused_when_it_is_registered():
    def register(method):
        cls = type("Bad", (Plugin,), {"go": method})
        Registry().register("bad", cls)

    with pytest.raises(TypeError, match="'path'"):
        register(action(GET)(lambda self, call, *, path: ""))
    with pytest.raises(TypeError, match="'calls'"):
        register(action(GET)(lambda self, call, *, calls: ""))
    with pytest.raises(TypeError, match="type hint"):
        register(action(GET)(lambda self, call, *, thing: ""))
    with pytest.raises(TypeError, match="named parameter"):
        register(action(GET)(lambda self, call, **rest: ""))
    with pytest.raises(TypeError, match="call context"):
        register(action(GET)(lambda self: ""))
    with pytest.raises(TypeError, match="name of a tool"):
        action(None)
    with pytest.raises(ValueError, match="takes no action"):
        action("search")
    with pytest.raises(TypeError, match="list of kind names"):
        action(GET, kinds="coin")

    registry = Registry()
    registry.register("flipper", Flipper)
    with pytest.raises(ValueError, match="registered already"):
        registry.register("flipper", Flipper)
    with pytest.raises(ValueError, match="lower case"):
        registry.register("Flip/per", Flipper)
    with pytest.raises(TypeError, match="not a Plugin"):
        registry.register("thing", dict)


def test_an_action_that_returns_no_text_fails(registry):
    class Odd(Plugin):
        """Odd."""

        @action(GET)
        def go(self, call: Any) -> str:
            """Go."""
            return 5  # type: ignore[return-value]

    registry.register("odd", Odd)
    with pytest.raises(TypeError, match="odd/go returned int"):
        run(registry.resolve("get", {"path": "odd/go"}))


def test_google_docstrings_are_read_into_their_parts():
    doc = parse(
        """Do a thing,
        in one sentence.

        More about it.

        Args:
            first: The first, e.g. "a".
                It goes on here.
            second (int): The second.

        Returns:
            Some text,
            on two lines.

        Example:
            get {"path": "x/y"}
        """
    )
    assert doc.summary == "Do a thing, in one sentence."
    assert doc.body == "More about it."
    assert doc.args == {
        "first": 'The first, e.g. "a". It goes on here.',
        "second": "The second.",
    }
    assert doc.returns == "Some text, on two lines."
    assert doc.example == 'get {"path": "x/y"}'
    assert parse(None).summary == ""


def test_example_calls_are_found_by_their_one_shape():
    text = (
        'First get {"path": "a/b", "q": "x {y}"} and then\n'
        'create {"path": "a/c", "tags": ["t"]}. To get a note, share {"path": "a/d"}'
    )
    assert list(example_calls(text)) == [
        ("get", {"path": "a/b", "q": "x {y}"}),
        ("create", {"path": "a/c", "tags": ["t"]}),
        ("share", {"path": "a/d"}),
    ]
    with pytest.raises(ValueError, match="not JSON"):
        list(example_calls('get {"path": "a/b",}'))
    with pytest.raises(ValueError, match="no path"):
        list(example_calls('get {"q": "x"}'))
    # a search takes none
    assert list(example_calls('Then search {"q": "x", "t": "coin"}.')) == [
        ("search", {"q": "x", "t": "coin"})
    ]
    # a host's own tools are looked for when it names them
    assert list(example_calls('get {"q": 1} read {"path": "a/b"}', ("read",))) == [
        ("read", {"path": "a/b"})
    ]
    # several calls in one are an example each
    assert list(
        example_calls('create {"calls": [{"path": "a/b"}, {"path": "a/c"}]}')
    ) == [
        ("create", {"path": "a/b"}),
        ("create", {"path": "a/c"}),
    ]
    with pytest.raises(ValueError, match="no path"):
        list(example_calls('create {"calls": [{"path": "a/b"}, {"x": 1}]}'))


def test_several_calls_in_one_are_taken_apart(registry):
    one = {"path": "flipper/look", "thing": "coin"}
    assert registry.batch(one) is None
    calls = [one, {"path": "flipper/look", "thing": "cup"}]
    found = registry.batch({"calls": calls})
    assert found.calls == calls and found.repairs == ()
    # a list sent as its JSON text, and a call sent as its JSON text
    found = registry.batch({"calls": '[{"path": "flipper/look?"}]'})
    assert found.calls == [{"path": "flipper/look?"}] and found.repairs == ()
    found = registry.batch({"calls": [one, "{path: 'flipper/look', thing=cup}"]})
    assert found.calls == calls
    assert found.repairs == (
        "call 2 (unquoted key `path`, single quotes, unquoted key `thing`,"
        " `=` for `:`, unquoted text `cup`)",
    )
    assert CALLS == []  # taking apart calls nothing


@pytest.mark.parametrize(
    "arguments",
    [
        {"calls": []},
        {"calls": "flipper/look"},
        {"calls": '[{"path": "flipper/look" "thing": "coin"}]'},
        {"calls": [{"path": "flipper/look"}, "[1, 2"]},
        {"calls": {"path": "flipper/look"}},
        {"calls": [{"path": "flipper/look"}, "flipper/look"]},
        {"calls": [{"path": "flipper/look"}], "path": "flipper/look"},
        {"calls": [{"path": "flipper/look"}], "thing": "coin"},
        {"calls": [{"path": "flipper/look", "thing": "c"}] * (MAX_CALLS + 1)},
    ],
)
def test_a_list_of_calls_that_is_not_one_is_refused_whole(registry, arguments):
    with pytest.raises(DispatchError) as caught:
        registry.batch(arguments)
    assert caught.value.code == "BadInput"
    assert CALLS == []


def test_a_refused_list_of_calls_shows_the_form_of_its_tool(registry):
    mixed = {"calls": [{"path": "flipper/look"}], "thing": "coin"}
    with pytest.raises(DispatchError) as caught:
        registry.batch(mixed, "get")
    assert caught.value.message == (
        '"calls" stands alone: each call inside it has its own "path" and arguments'
    )
    assert caught.value.hint == '{"calls": [{"path": "<package>/<action>", ...}, ...]}'
    # a search has no path, and the refusal of a list of searches names none
    not_lists: tuple[dict[str, Any], ...] = (
        {"calls": [{"q": "coin"}], "q": "cup"},
        {"calls": []},
        {"calls": {"q": "coin"}},
        {"calls": '[{"q": "coin" "t": "cup"}]'},
    )
    for arguments in not_lists:
        with pytest.raises(DispatchError) as caught:
            registry.batch(arguments, "search")
        assert "path" not in caught.value.render(), arguments
        assert caught.value.hint == '{"calls": [{"q": "<words>", ...}, ...]}'
    with pytest.raises(DispatchError) as caught:
        registry.batch({"calls": [{"q": "coin"}], "q": "cup"}, "search")
    assert caught.value.message == (
        '"calls" stands alone: each call inside it has its own "q" and arguments'
    )


def test_the_limit_of_calls_in_one_is_allowed(registry):
    calls = [{"path": "flipper/look", "thing": "c"}] * MAX_CALLS
    assert len(registry.batch({"calls": calls}).calls) == MAX_CALLS


def test_a_call_inside_a_list_cannot_hold_a_list(registry):
    err = refused(registry, "get", {"path": "flipper/look", "calls": []})
    assert err.code == "BadInput" and '"calls"' in err.message


def test_the_answers_of_several_calls_are_reported_together():
    assert label({"path": " flipper/look "}) == "flipper/look"
    assert label({"thing": "coin"}) == label({"path": 5}) == "(no path)"
    # the search tool takes no path: its calls are called the search
    assert label({"q": "coin"}, "search") == "search"
    assert label({"q": "coin"}, "get") == "(no path)"
    assert report([("a/b", "one"), ("a/c", "two\nlines")]) == (
        "2 calls, each on its own: 2 ok.\n\n[1] a/b\none\n\n[2] a/c\ntwo\nlines"
    )
    mixed = report(
        [
            ("a/b", "one"),
            ("a/c", "[error:BadInput] no\nhint: x"),
            ("(no path)", "[error:BadInput] y"),
        ]
    )
    assert mixed.startswith(
        "3 calls, each on its own: 1 ok, 2 failed (2, 3)."
        " A failed call did not stop or undo the others.\n\n[1] a/b\none\n\n"
        "[2] a/c\n[error:BadInput] no\nhint: x\n\n[3] (no path)\n"
    )


# --- the one search -----------------------------------------------------------


class Coins(Plugin):
    """Coins."""

    @searches(kinds=["coin", "medal"])
    def find(self, call: Any, *, q: str, year: int | None = None) -> str:
        """Find coins.

        Args:
            q: Words, e.g. "silver".
            year: The year struck, e.g. 1921.
        """
        CALLS.append(("coins", {"q": q, "year": year}))
        return f"coins for {q}"

    @action(GET)
    def look(self, call: Any) -> str:
        """Look."""
        return "looked"


class Drawer(Plugin):
    """Everything else."""

    @searches()
    def find(self, call: Any, *, q: str, t: str | None = None, n: int = 3) -> str:
        """Find anything.

        Args:
            q: Words, e.g. "silver".
            t: The kind, e.g. "stamp".
            n: How many, e.g. 2.
        """
        CALLS.append(("drawer", {"q": q, "t": t, "n": n}))
        return f"things for {q}"


@pytest.fixture
def shelves() -> Registry:
    CALLS.clear()
    found = Registry()
    found.register("coins", Coins)
    found.register("drawer", Drawer)
    return found


def test_a_search_with_a_kind_goes_to_the_package_that_finds_it(shelves):
    assert run(shelves.resolve("search", {"t": "coin", "q": "x"})) == ("coins for x")
    # a kind nobody names goes to the package that takes any, which is told it
    run(shelves.resolve("search", {"t": " Stamp ", "q": "x"}))
    assert CALLS == [
        ("coins", {"q": "x", "year": None}),
        ("drawer", {"q": "x", "t": " Stamp ", "n": 3}),
    ]


def test_a_search_without_a_kind_asks_every_package_that_takes_the_arguments(shelves):
    answer = run(shelves.resolve("search", {"q": "silver"}))
    # the package that takes any kind first, each under its name
    assert answer == "[drawer]\nthings for silver\n\n[coins]\ncoins for silver"
    CALLS.clear()
    # `year` is only the coins' and `n` only the drawer's
    assert run(shelves.resolve("search", {"q": "s", "year": 1921})) == ("coins for s")
    assert run(shelves.resolve("search", {"q": "s", "n": 1})) == ("things for s")
    assert [name for name, _ in CALLS] == ["coins", "drawer"]


def test_a_search_nobody_can_take_is_refused_with_a_signature(shelves):
    err = refused(shelves, "search", {"query": "silver"})
    assert err.code == "BadInput" and "unknown argument `query`" in err.message
    assert err.hint.startswith("search(q, t=null, n=3)")
    # with a kind, the refusal is that package's
    err = refused(shelves, "search", {"t": "coin", "q": "s", "n": 1})
    assert "unknown argument `n`" in err.message
    assert err.hint.startswith("search(q, year=null)")
    # one kind per call
    err = refused(shelves, "search", {"t": ["coin", "medal"], "q": "s"})
    assert "one kind" in err.message
    # the hint names the call to send, with kinds that are found here
    assert err.hint == (
        'for several kinds send several calls: search {"calls":'
        ' [{"q": "<words>", "t": "coin"}, {"q": "<words>", "t": "medal"}]}'
    )
    hinted = list(shelves.example_calls(err.hint))
    assert [tool for tool, _ in hinted] == ["search", "search"]
    for tool, arguments in hinted:
        assert isinstance(shelves.resolve(tool, arguments), Bound)


def test_the_search_is_a_tool_of_its_own_and_takes_no_path(shelves):
    # one way to search: as a path of another tool it is refused, and the
    # refusal names the call to send
    for tool in ("get", "create", "destroy", "share"):
        err = refused(shelves, tool, {"path": "search", "q": "s", "t": "coin"})
        assert err.code == "BadInput" and "a tool of its own" in err.message
        assert err.hint == 'nothing was done; send search {"q": "s", "t": "coin"}'
    # the one use of a path on the search tool is help
    assert isinstance(shelves.resolve("search", {"path": "?"}), Help)
    assert isinstance(shelves.resolve("search", {"path": "search?"}), Help)
    assert isinstance(shelves.resolve("search", {"path": " coins/look? "}), Help)
    # any other is refused, and the refusal names the search to send
    for path in ("search", "", "  ", "coins", "coins/nothing", "a/b/c", 5):
        err = refused(shelves, "search", {"path": path, "t": "coin", "q": "x"})
        assert err.code == "BadInput", path
        assert err.message == "the `search` tool takes no path", path
        assert err.hint == 'nothing was done; send search {"t": "coin", "q": "x"}'
        ((tool, arguments),) = shelves.example_calls(err.hint)
        assert isinstance(shelves.resolve(tool, arguments), Bound)
    err = refused(shelves, "search", {"path": "search"})
    assert err.hint == 'nothing was done; send search {"q": "<words>"}'
    # but for an action's path, which is told the tool it goes through
    err = refused(shelves, "search", {"path": "coins/look"})
    assert "goes through the `get` tool, not `search`" in err.message
    with pytest.raises(ValueError, match="no tool 'read'"):
        shelves.resolve("read", {"path": "coins/look"})


def test_a_kind_nobody_finds(registry):
    class Only(Plugin):
        """Only coins."""

        @searches(kinds=["coin"])
        def find(self, call: Any, *, q: str) -> str:
            """Find."""
            return q

    err = refused(registry, "search", {"q": "x"})
    assert err.code == "NotFound"  # the flipper has no search
    registry.register("only", Only)
    err = refused(registry, "search", {"t": "stamp", "q": "x"})
    assert err.code == "NotFound" and err.hint == "kinds: coin"


def test_a_search_is_no_path_of_its_package(shelves):
    assert sorted(shelves.packages["coins"].actions) == ["look"]
    assert refused(shelves, "get", {"path": "coins/find", "q": "x"}).code == "NotFound"
    assert (
        refused(shelves, "get", {"path": "coins/search", "q": "x"}).code == "NotFound"
    )
    with pytest.raises(ValueError, match="is the search, not a package"):
        Registry().register("search", Coins)

    class Twice(Plugin):
        """Two searches."""

        @searches()
        def one(self, call: Any, *, q: str) -> str:
            """One."""
            return q

        @searches()
        def two(self, call: Any, *, q: str) -> str:
            """Two."""
            return q

    with pytest.raises(TypeError, match="two searches"):
        Registry().register("twice", Twice)
    with pytest.raises(TypeError, match="list of kind names"):
        searches(kinds="coin")


def test_help_for_the_search(shelves):
    def ask(path: str) -> str:
        found = shelves.resolve("share", {"path": path})
        assert isinstance(found, Help)
        return found.text

    assert 'Search: the `search` tool searches all of them, search {"q":' in ask("?")
    assert "`search` takes no path." in ask("?")
    text = ask("search?")
    assert text.startswith(
        "search (a tool of its own, it takes no path): one search over everything"
        " installed."
    )
    assert (
        'For several kinds send several calls: search {"calls":'
        ' [{"q": "<words>", "t": "coin"}, {"q": "<words>", "t": "medal"}]}'
    ) in text
    # every call the help shows is one the search takes
    for shown in (text, ask("?")):
        found = list(shelves.example_calls(shown))
        assert found and {tool for tool, _ in found} == {"search"}
        for tool, arguments in found:
            assert isinstance(shelves.resolve(tool, arguments), Bound)
    # where no package names a kind, the kinds are blanks to fill
    plain = Registry()
    plain.register("drawer", Drawer)
    blank = plain.resolve("get", {"path": "search?"})
    assert isinstance(blank, Help)
    assert (
        'search {"calls": [{"q": "<words>", "t": "<kind>"},'
        ' {"q": "<words>", "t": "<another kind>"}]}'
    ) in blank.text
    assert "Kinds: coin, medal (coins); any other (drawer)" in text
    assert "[drawer] Find anything." in text and "[coins] Find coins." in text
    assert "- year (integer; default null): The year struck, e.g. 1921." in text
    assert ask("search/year?") == (
        "search/year for coins (integer; default null): The year struck, e.g. 1921."
    )
    assert ask("search/t?").splitlines() == [
        "Kinds: coin, medal (coins); any other (drawer)",
        'search/t for drawer (string; default null): The kind, e.g. "stamp".',
    ]
    assert "found through the `search` tool: coin, medal" in ask("coins/?")
    assert refused(shelves, "get", {"path": "search/colour?"}).code == "NotFound"
    assert CALLS == []


# --- JSON sent as text ----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "value", "repairs"),
    [
        ('{"a": [1, 2.5, -3e2], "b": {"c": null, "d": true}}', None, ()),
        (
            '{"t"="mem", hops=2',
            {"t": "mem", "hops": 2},
            ("`=` for `:`", "unquoted key `hops`", "missing closing `}`"),
        ),
        (
            "[{'path': 'search', q: dog,}]",
            [{"path": "search", "q": "dog"}],
            (
                "single quotes",
                "unquoted key `q`",
                "unquoted text `dog`",
                "a trailing comma",
            ),
        ),
        (
            '{"a": True, "b": False, "c": None}',
            {"a": True, "b": False, "c": None},
            ("`True` for `true`", "`False` for `false`", "`None` for `null`"),
        ),
        ('["two\nlines"]', ["two\nlines"], ("a line break inside a string",)),
        ("['it\\'s', \"q\\u00e9\"]", ["it's", "qé"], ("single quotes",)),
        ("[[1, 2], [3", [[1, 2], [3]], ("missing closing `]`",)),
    ],
)
def test_json_as_text_is_read_and_the_repairs_are_named(text, value, repairs):
    import json

    found, repaired_ = lenient.loads(text)
    assert found == (json.loads(text) if value is None else value)
    assert repaired_ == repairs


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        '{"a" 1}',
        "[1 2]",
        '{"a": 1} x',
        '{"a": }',
        '["open',
        "{1: 2}",
        '["\\x"]',
    ],
)
def test_json_as_text_that_would_need_a_guess_is_refused(text):
    with pytest.raises(ValueError, match="at character"):
        lenient.loads(text)


def test_an_argument_sent_as_json_text_is_repaired_and_noted(registry):
    found = registry.resolve(
        "create", {"path": "flipper/flip", "side": "heads", "tags": "['a', b]"}
    )
    assert isinstance(found, Bound)
    assert found.params["tags"] == ["a", "b"]
    assert found.repairs == ("`tags` (single quotes, unquoted text `b`)",)
    # a text argument is never read as JSON, whatever it looks like
    found = registry.resolve("get", {"path": "flipper/look", "thing": "{'a': b}"})
    assert isinstance(found, Bound)
    assert found.params["thing"] == "{'a': b}" and found.repairs == ()
    # what cannot be repaired is refused by the argument's type
    err = refused(
        registry, "create", {"path": "flipper/flip", "side": "heads", "tags": "[a b]"}
    )
    assert "`tags`" in err.message


def test_an_answer_says_what_was_repaired():
    assert repaired((), "the answer") == "the answer"
    assert repaired(("`tags` (single quotes)", "call 2 (a trailing comma)"), "ok") == (
        "note: JSON sent as text was repaired: `tags` (single quotes); call 2 (a"
        " trailing comma). Check that the call below did what you meant.\nok"
    )


# --- skills ---------------------------------------------------------------------


def with_skills(tmp_path, files: dict[str, str]) -> Registry:
    """A registry with the skill package and one plugin whose skills are
    ``files``."""
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")

    class Shelf(Plugin):
        """A shelf."""

        @classmethod
        def skills_dir(cls):
            return tmp_path

        @action(GET)
        def look(self, call: Any, *, thing: str) -> str:
            """Look."""
            return thing

    found = Registry()
    found.register("shelf", Shelf)
    return found


def test_a_plugins_skills_are_listed_read_and_found(tmp_path):
    registry = with_skills(
        tmp_path,
        {
            "dust-the-shelf.md": "# Dust the shelf\n\nFirst look:"
            ' get {"path": "shelf/look", "thing": "dust"}',
            "plain.md": "no heading, no calls",
        },
    )
    assert sorted(registry.skills) == ["dust-the-shelf", "plain"]
    assert registry.skills["plain"].title == "plain"

    def ask(**arguments) -> str:
        return run(registry.resolve("get", arguments))

    listed = ask(path="skill/list")
    assert "- dust-the-shelf (shelf): Dust the shelf" in listed
    assert ask(path="skill/get", name="dust-the-shelf").startswith("# Dust the shelf")
    with pytest.raises(DispatchError) as caught:
        ask(path="skill/get", name="nope")
    assert caught.value.code == "NotFound"
    # found through the one search, by the kind or with everything else

    def search(**arguments) -> str:
        return run(registry.resolve("search", arguments))

    assert search(t="skill", q="dust").startswith("- dust-the-shelf")
    assert "No skill matches" in search(t="skill", q="zzz")
    assert search(q="dust").startswith("- dust-the-shelf")
    # the help of an action names the skills whose calls use it
    assert "Skills that use it: dust-the-shelf" in registry.help("shelf/look")
    assert "skills: dust-the-shelf, plain" in registry.help("shelf")


def test_the_skills_are_not_searched_where_no_plugin_ships_one(tmp_path):
    registry = with_skills(tmp_path, {})
    assert registry.skills == {} and registry.searchers() == []
    assert run(registry.resolve("get", {"path": "skill/list"})) == (
        "No skills are installed here."
    )


def test_two_plugins_cannot_ship_a_skill_of_one_name(tmp_path):
    registry = with_skills(tmp_path, {"same.md": "# Same"})

    class Other(Plugin):
        """Another."""

        @classmethod
        def skills_dir(cls):
            return tmp_path

    with pytest.raises(ValueError, match="'same' exists already"):
        registry.register("other", Other)


# --- the tools are the host's -------------------------------------------------


def test_the_standard_tools_and_the_search():
    registry = Registry()
    assert list(registry.tools) == ["get", "create", "destroy", "share", "search"]
    assert [t.name for t in registry.host_tools] == [
        "get",
        "create",
        "destroy",
        "share",
    ]
    marks = {t.name: (t.writes, t.destructive) for t in registry.tools.values()}
    assert marks == {
        "get": (False, False), "create": (True, False), "destroy": (True, True),
        "share": (True, True), "search": (False, False),
    }  # fmt: skip
    assert registry.read_tool == "get"
    assert all(t.description for t in registry.tools.values())
    # a host says a tool in its own words, by its name
    told = standard_tools({"get": "Read the shelf."})
    assert told[0] == Tool("get", "Read the shelf.", writes=False)
    assert Registry(told, search="Search the shelf.").tools["search"].description == (
        "Search the shelf."
    )
    with pytest.raises(ValueError, match="not a standard tool: read"):
        standard_tools({"read": "x"})


def test_a_host_names_its_own_tools():
    class Notes(Plugin):
        """Notes."""

        @action("read")
        def show(self, call: Any) -> str:
            """Show."""
            return "shown"

        @action("write")
        def add(self, call: Any, *, text: str) -> str:
            """Add."""
            return text

    tools = [Tool("write", "Writes."), Tool("read", "Reads.", writes=False)]
    registry = Registry(tools)
    registry.register("notes", Notes)
    assert list(registry.tools) == ["write", "read", "search"]
    assert run(registry.resolve("read", {"path": "notes/show"})) == "shown"
    bound = registry.resolve("write", {"path": "notes/add", "text": "x"})
    assert isinstance(bound, Bound) and bound.tool.writes
    err = refused(registry, "read", {"path": "notes/add", "text": "x"})
    assert "goes through the `write` tool, not `read`" in err.message
    assert "Tools: `write` (writes), `read` (reads)." in registry.help("")
    # the skills are read through the first tool that only reads, and say so
    assert registry.read_tool == "read"
    assert registry.action("skill", "list").tool == "read"
    assert 'Example: read {"path": "skill/get", "name"' in registry.help("skill/get")
    assert list(registry.example_calls('read {"path": "notes/show"} get {"x": 1}')) == [
        ("read", {"path": "notes/show"})
    ]


def test_a_tag_for_a_tool_the_host_does_not_have_stops_the_registration():
    class Notes(Plugin):
        """Notes."""

        @action("write")
        def add(self, call: Any) -> str:
            """Add."""
            return ""

    with pytest.raises(ValueError) as caught:
        Registry().register("notes", Notes)
    assert str(caught.value) == (
        "notes/add is tagged for the tool 'write', which this host does not have;"
        " its tools are get, create, destroy, share"
    )


def test_what_a_host_cannot_list():
    with pytest.raises(ValueError, match="dispatcher's own tool"):
        Registry([Tool("get", "x", writes=False), Tool("search", "x", writes=False)])
    with pytest.raises(ValueError, match="listed twice"):
        Registry([Tool("get", "x", writes=False), Tool("get", "y")])
    with pytest.raises(ValueError, match="lower case"):
        Registry([Tool("Get", "x", writes=False)])
    with pytest.raises(ValueError, match="one tool that only reads"):
        Registry([Tool("write", "x")])


def test_a_plugin_that_cannot_be_loaded_stops_the_start(monkeypatch):
    class Point:
        def __init__(self, name: str, loaded: Any) -> None:
            self.name, self.value, self.loaded = name, f"{name}:Plugin", loaded

        def load(self) -> Any:
            if isinstance(self.loaded, Exception):
                raise self.loaded
            return self.loaded

    def installed(*points: Point):
        monkeypatch.setattr(registry_module, "entry_points", lambda group: points)

    installed(Point("flipper", Flipper))
    registry = Registry()
    registry.load_entry_points("anything")
    assert "flipper" in registry.packages
    # one that cannot be imported, and one whose class is not a plugin
    installed(Point("flipper", Flipper), Point("gone", ImportError("no module x")))
    with pytest.raises(RuntimeError) as caught:
        Registry().load_entry_points("anything")
    assert str(caught.value) == (
        "the plugin 'gone' (gone:Plugin) cannot be loaded: no module x"
    )
    installed(Point("odd", dict))
    with pytest.raises(RuntimeError, match=r"the plugin 'odd' .* is not a Plugin"):
        Registry().load_entry_points("anything")
