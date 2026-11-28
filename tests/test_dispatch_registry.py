"""The dispatcher on a toy plugin: paths, risk levels, reflection, help."""

from __future__ import annotations

from typing import Literal

import pytest

from reticula_mcp.dispatch import (
    CREATE,
    DESTROY,
    READ,
    Bound,
    Call,
    Help,
    Plugin,
    Registry,
    action,
    lenient,
    searches,
)
from reticula_mcp.dispatch.docs import parse
from reticula_mcp.dispatch.registry import MAX_CALLS, label, repaired, report
from reticula_mcp.dispatch.skills import Skills, example_calls
from reticula_mcp.errors import ReticulaError

CALLS: list[tuple[str, dict]] = []


class Flipper(Plugin):
    """Flips things over, for the tests."""

    @action(READ)
    def look(self, call: Call, *, thing: str, times: int = 1) -> str:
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
        call: Call,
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
    def smash(self, call: Call) -> str:
        """Smash the coin."""
        CALLS.append(("smash", {}))
        return "gone"

    def internal(self, call: Call) -> str:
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
    return found.run(None, None)


def refused(registry: Registry, tool: str, arguments: dict) -> ReticulaError:
    with pytest.raises(ReticulaError) as caught:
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
        register(action(READ)(lambda self, call, *, path: ""))
    with pytest.raises(TypeError, match="'calls'"):
        register(action(READ)(lambda self, call, *, calls: ""))
    with pytest.raises(TypeError, match="type hint"):
        register(action(READ)(lambda self, call, *, thing: ""))
    with pytest.raises(TypeError, match="named parameter"):
        register(action(READ)(lambda self, call, **rest: ""))
    with pytest.raises(TypeError, match="call context"):
        register(action(READ)(lambda self: ""))
    with pytest.raises(ValueError, match="risk level"):
        action("write")
    with pytest.raises(TypeError, match="list of kind names"):
        action(READ, kinds="coin")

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

        @action(READ)
        def go(self, call: Call) -> str:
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
    with pytest.raises(ReticulaError) as caught:
        registry.batch(arguments)
    assert caught.value.code == "BadInput"
    assert CALLS == []


def test_the_limit_of_calls_in_one_is_allowed(registry):
    calls = [{"path": "flipper/look", "thing": "c"}] * MAX_CALLS
    assert len(registry.batch({"calls": calls}).calls) == MAX_CALLS


def test_a_call_inside_a_list_cannot_hold_a_list(registry):
    err = refused(registry, "get", {"path": "flipper/look", "calls": []})
    assert err.code == "BadInput" and '"calls"' in err.message


def test_the_answers_of_several_calls_are_reported_together():
    assert label({"path": " flipper/look "}) == "flipper/look"
    assert label({"thing": "coin"}) == label({"path": 5}) == "(no path)"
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
    def find(self, call: Call, *, q: str, year: int | None = None) -> str:
        """Find coins.

        Args:
            q: Words, e.g. "silver".
            year: The year struck, e.g. 1921.
        """
        CALLS.append(("coins", {"q": q, "year": year}))
        return f"coins for {q}"

    @action(READ)
    def look(self, call: Call) -> str:
        """Look."""
        return "looked"


class Drawer(Plugin):
    """Everything else."""

    @searches()
    def find(self, call: Call, *, q: str, t: str | None = None, n: int = 3) -> str:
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
    assert run(shelves.resolve("get", {"path": "search", "t": "coin", "q": "x"})) == (
        "coins for x"
    )
    # a kind nobody names goes to the package that takes any, which is told it
    run(shelves.resolve("get", {"path": "search", "t": " Stamp ", "q": "x"}))
    assert CALLS == [
        ("coins", {"q": "x", "year": None}),
        ("drawer", {"q": "x", "t": " Stamp ", "n": 3}),
    ]


def test_a_search_without_a_kind_asks_every_package_that_takes_the_arguments(shelves):
    answer = run(shelves.resolve("get", {"path": "search", "q": "silver"}))
    # the package that takes any kind first, each under its name
    assert answer == "[drawer]\nthings for silver\n\n[coins]\ncoins for silver"
    CALLS.clear()
    # `year` is only the coins' and `n` only the drawer's
    assert run(shelves.resolve("get", {"path": "search", "q": "s", "year": 1921})) == (
        "coins for s"
    )
    assert run(shelves.resolve("get", {"path": "search", "q": "s", "n": 1})) == (
        "things for s"
    )
    assert [name for name, _ in CALLS] == ["coins", "drawer"]


def test_a_search_nobody_can_take_is_refused_with_a_signature(shelves):
    err = refused(shelves, "get", {"path": "search", "query": "silver"})
    assert err.code == "BadInput" and "unknown argument `query`" in err.message
    assert err.hint.startswith("search(q, t=null, n=3)")
    # with a kind, the refusal is that package's
    err = refused(shelves, "get", {"path": "search", "t": "coin", "q": "s", "n": 1})
    assert "unknown argument `n`" in err.message
    assert err.hint.startswith("search(q, year=null)")
    # one kind per call
    err = refused(shelves, "get", {"path": "search", "t": ["coin", "medal"], "q": "s"})
    assert "one kind" in err.message and '"calls"' in (err.hint or "")
    for tool in ("create", "destroy", "share"):
        err = refused(shelves, tool, {"path": "search", "q": "s"})
        assert "goes through the `get` tool" in err.message


def test_a_kind_nobody_finds(registry):
    class Only(Plugin):
        """Only coins."""

        @searches(kinds=["coin"])
        def find(self, call: Call, *, q: str) -> str:
            """Find."""
            return q

    err = refused(registry, "get", {"path": "search", "q": "x"})
    assert err.code == "NotFound"  # the flipper has no search
    registry.register("only", Only)
    err = refused(registry, "get", {"path": "search", "t": "stamp", "q": "x"})
    assert err.code == "NotFound" and err.hint == "kinds: coin"


def test_a_search_is_no_path_of_its_package(shelves):
    assert sorted(shelves.packages["coins"].actions) == ["look"]
    assert refused(shelves, "get", {"path": "coins/find", "q": "x"}).code == "NotFound"
    assert (
        refused(shelves, "get", {"path": "coins/search", "q": "x"}).code == "NotFound"
    )
    with pytest.raises(ValueError, match="path of the search"):
        Registry().register("search", Coins)

    class Twice(Plugin):
        """Two searches."""

        @searches()
        def one(self, call: Call, *, q: str) -> str:
            """One."""
            return q

        @searches()
        def two(self, call: Call, *, q: str) -> str:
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

    assert 'Search: the path "search" searches all of them' in ask("?")
    text = ask("search?")
    assert text.startswith("search (tool: get): one search over everything installed.")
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
    assert 'found through the path "search": coin, medal' in ask("coins/?")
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

        @action(READ)
        def look(self, call: Call, *, thing: str) -> str:
            """Look."""
            return thing

    found = Registry()
    found.register("skill", Skills)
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
    with pytest.raises(ReticulaError) as caught:
        ask(path="skill/get", name="nope")
    assert caught.value.code == "NotFound"
    # found through the one search, by the kind or with everything else
    assert ask(path="search", t="skill", q="dust").startswith("- dust-the-shelf")
    assert "No skill matches" in ask(path="search", t="skill", q="zzz")
    assert ask(path="search", q="dust").startswith("- dust-the-shelf")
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
