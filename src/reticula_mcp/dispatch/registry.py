"""The dispatcher: a path names a package and an action; the call is made by
reflection.

``resolve(tool, arguments)`` takes what arrived on one of the four tools. The
reserved key ``path`` says where the call goes; every other key is a flat
argument of the action. A path that ends in ``?`` is answered with help
generated from the signatures and docstrings, on any tool, and calls nothing.
Otherwise the arguments are checked against the action's type hints and the
call is handed back, bound, for the caller to run inside its transaction.

Several calls can come in one: ``{"calls": [{...}, {...}]}`` holds n full
calls for the same tool. ``batch`` takes them apart and ``report`` puts their
answers together; each is resolved and run as if it had come alone, so no
action deals with lists of calls.

There is one search, the path ``search``: ``t`` names one kind and the call
goes to the package that finds that kind; without ``t`` every package is
asked whose search takes the arguments given. Several kinds are several
calls. Short argument names (``t``, ``q``) are the only names: there are no
aliases.

JSON that arrives as text (a list of calls, a list argument) is read with
the usual slips repaired (lenient.py), and the answer says what was repaired.

Plugins are found through the Python entry point group ``reticula.plugins``:
the entry point's name is the package, the first part of the path, and its
value is the plugin class. The dispatcher reflects the tagged methods and the
skills itself; a plugin makes no register call.
"""

from __future__ import annotations

import inspect
import json
import logging
import re
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Any

from pydantic import TypeAdapter, ValidationError

from reticula_mcp.accounts import Account
from reticula_mcp.db.pool import Conn
from reticula_mcp.dispatch import lenient
from reticula_mcp.dispatch import skills as skill_files
from reticula_mcp.dispatch.docs import Doc, parse
from reticula_mcp.dispatch.skills import Skill, Skills
from reticula_mcp.dispatch.tags import READ, TAG_ATTR, TOOLS, Call, Plugin, Tag
from reticula_mcp.errors import BAD_INPUT, NOT_FOUND, ReticulaError

log = logging.getLogger("reticula_mcp.dispatch")

GROUP = "reticula.plugins"
PATH_KEY = "path"
CALLS_KEY = "calls"
#: the keys of a call that are the dispatcher's own, never an action's argument
RESERVED = (PATH_KEY, CALLS_KEY)
MAX_CALLS = 20  # in one batch
SEARCH_PATH = "search"  # the one search; no package may take the name
KIND_KEY = "t"  # the kind a search is for
SKILL_PACKAGE = "skill"

_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
_REQUIRED: Any = inspect.Parameter.empty


@dataclass(frozen=True)
class Param:
    name: str
    adapter: TypeAdapter[Any]
    default: Any  # _REQUIRED when the parameter has none
    text: str  # its line of the docstring's Args section

    @property
    def required(self) -> bool:
        return self.default is _REQUIRED

    def type_text(self) -> str:
        return _type_text(self.adapter.json_schema())


@dataclass(frozen=True)
class Action:
    package: str
    name: str
    risk: str
    kinds: tuple[str, ...]
    fn: Callable[..., Any]
    params: tuple[Param, ...]
    doc: Doc
    search: bool = False

    @property
    def path(self) -> str:
        return SEARCH_PATH if self.search else f"{self.package}/{self.name}"

    @property
    def tool(self) -> str:
        return TOOLS[self.risk]

    def signature(self) -> str:
        parts = [
            p.name if p.required else f"{p.name}={json.dumps(p.default)}"
            for p in self.params
        ]
        return f"{self.path}({', '.join(parts)})"


@dataclass(frozen=True)
class Package:
    name: str
    plugin: Plugin
    doc: Doc
    actions: dict[str, Action]
    search: Action | None = None  # its part of the one search


@dataclass(frozen=True)
class Help:
    """The answer to a path that ends in ``?``: nothing was called."""

    text: str


@dataclass(frozen=True)
class Bound:
    """A checked call, not yet made."""

    registry: Registry
    action: Action
    params: dict[str, Any]
    #: what was repaired to read an argument sent as JSON text
    repairs: tuple[str, ...] = ()
    #: a search of several packages: the others, asked after this one
    others: tuple[Bound, ...] = ()

    def run(self, conn: Conn, viewer: Account) -> str:
        if not self.others:
            return self._answer(conn, viewer)
        return "\n\n".join(
            f"[{one.action.package}]\n{one._answer(conn, viewer)}"
            for one in (self, *self.others)
        )

    def _answer(self, conn: Conn, viewer: Account) -> str:
        answer = self.action.fn(Call(conn, viewer, self.registry), **self.params)
        if not isinstance(answer, str):
            raise TypeError(f"{self.action.path} returned {type(answer).__name__}")
        return answer


@dataclass(frozen=True)
class Batch:
    """Several calls that came in one."""

    calls: list[Mapping[str, Any]]
    repairs: tuple[str, ...] = ()


def _type_text(schema: Mapping[str, Any]) -> str:
    """A parameter's type in a few words, from its JSON schema."""
    if "enum" in schema:
        return "one of " + ", ".join(json.dumps(v) for v in schema["enum"])
    if "const" in schema:
        return json.dumps(schema["const"])
    if "anyOf" in schema:
        options = [_type_text(s) for s in schema["anyOf"] if s.get("type") != "null"]
        return " or ".join(dict.fromkeys(options))
    kind = schema.get("type", "any")
    if kind == "array":
        return f"list of {_type_text(schema.get('items', {}))}"
    bounds = [
        f"{word} {schema[key]}"
        for key, word in (
            ("minimum", "at least"),
            ("maximum", "at most"),
            ("exclusiveMinimum", "more than"),
            ("exclusiveMaximum", "less than"),
        )
        if key in schema
    ]
    return f"{kind}, {', '.join(bounds)}" if bounds else str(kind)


def _reflect(package: str, name: str, fn: Callable[..., Any], tag: Tag) -> Action:
    """An action from a bound method: its parameters after the call context."""
    where = f"{package}/{name}"
    declared = list(inspect.signature(fn).parameters.values())
    if not declared:
        raise TypeError(f"{where} takes no call context: def {name}(self, call, ...)")
    hints = typing.get_type_hints(fn, include_extras=True)
    doc = parse(fn.__doc__)
    params = []
    for p in declared[1:]:
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD, p.POSITIONAL_ONLY):
            raise TypeError(f"{where}: {p.name} must be a named parameter")
        if p.name in RESERVED:
            raise TypeError(f"{where}: no parameter may be called {p.name!r}")
        if p.name not in hints:
            raise TypeError(f"{where}: {p.name} needs a type hint")
        params.append(
            Param(
                p.name, TypeAdapter(hints[p.name]), p.default, doc.args.get(p.name, "")
            )
        )
    return Action(
        package, name, tag.risk, tag.kinds, fn, tuple(params), doc, search=tag.search
    )


class Registry:
    """The packages installed here, their actions and their skills."""

    def __init__(self) -> None:
        self.packages: dict[str, Package] = {}
        self.skills: dict[str, Skill] = {}
        self._used_by: dict[str, list[str]] | None = None

    # ------------------------------------------------------------ registration

    def register(self, name: str, plugin_cls: type[Plugin]) -> Package:
        """Reflect a plugin class under ``name``, the first part of its paths."""
        if not _NAME_RE.match(name):
            raise ValueError(f"a package name is lower case, a-z 0-9 _ -: {name!r}")
        if name in self.packages:
            raise ValueError(f"package {name!r} is registered already")
        if name == SEARCH_PATH:
            raise ValueError(
                f"{SEARCH_PATH!r} is the path of the search, not a package"
            )
        if not (isinstance(plugin_cls, type) and issubclass(plugin_cls, Plugin)):
            raise TypeError(f"package {name!r}: {plugin_cls!r} is not a Plugin class")
        plugin = plugin_cls()
        actions = {}
        search: Action | None = None
        for attr, member in inspect.getmembers(plugin, callable):
            tag = getattr(member, TAG_ATTR, None)
            if not isinstance(tag, Tag):
                continue
            if not tag.search:
                actions[attr] = _reflect(name, attr, member, tag)
            elif search is None:
                search = _reflect(name, attr, member, tag)
            else:
                raise TypeError(f"package {name!r} has two searches; it gets one")
        package = Package(name, plugin, parse(plugin_cls.__doc__), actions, search)
        directory = plugin_cls.skills_dir()
        found = skill_files.load(name, directory) if directory else []
        for skill in found:
            if skill.name in self.skills:
                raise ValueError(
                    f"package {name!r}: a skill called {skill.name!r} exists already"
                    f" (from {self.skills[skill.name].package!r})"
                )
        self.packages[name] = package
        self.skills.update({skill.name: skill for skill in found})
        self._used_by = None
        return package

    def load_entry_points(self, group: str = GROUP) -> None:
        """Register every installed plugin. One that fails to load is logged
        and left out: its paths then answer "not installed here"."""
        for ep in sorted(entry_points(group=group), key=lambda e: e.name):
            try:
                self.register(ep.name, ep.load())
            except Exception:
                log.exception("plugin %s (%s) was not loaded", ep.name, ep.value)

    # ------------------------------------------------------------------ lookup

    def package(self, name: str) -> Package:
        found = self.packages.get(name)
        if found is None:
            raise ReticulaError(
                NOT_FOUND,
                f"no package {name!r} is installed here",
                hint="installed: " + ", ".join(sorted(self.packages)),
            )
        return found

    def action(self, package: str, name: str) -> Action:
        found = self.package(package).actions.get(name)
        if found is None:
            raise ReticulaError(
                NOT_FOUND,
                f"{package} has no action {name!r}",
                hint=f'the path "{package}/?" lists its actions',
            )
        return found

    def actions(self) -> list[Action]:
        return [a for p in self.packages.values() for a in p.actions.values()]

    def searchers(self) -> list[Action]:
        """Each package's part of the search: those that take any kind first,
        then by package name. The skill package takes part only when there is a
        skill to find."""
        found = [
            p.search
            for p in self.packages.values()
            if p.search is not None
            # the skills are asked only where a plugin ships some
            and (p.name != SKILL_PACKAGE or self.skills)
        ]
        return sorted(found, key=lambda a: (bool(a.kinds), a.package))

    def contract(self) -> dict[str, Any]:
        """What a caller depends on, as plain data: every path with its tool
        and, in order, its arguments with their JSON schema and default.
        ``tests/contract/actions.json`` pins it (``scripts/gen_contract.py``)."""

        def one(action: Action) -> dict[str, Any]:
            return {
                "tool": action.tool,
                "kinds": list(action.kinds),
                "arguments": {
                    p.name: {
                        "schema": p.adapter.json_schema(),
                        **({} if p.required else {"default": p.default}),
                    }
                    for p in action.params
                },
            }

        out = {a.path: one(a) for a in sorted(self.actions(), key=lambda a: a.path)}
        out[SEARCH_PATH] = {a.package: one(a) for a in self.searchers()}
        return out

    def used_by(self, path: str) -> list[str]:
        """The skills whose example calls name this path."""
        if self._used_by is None:
            index: dict[str, list[str]] = {}
            for skill in self.skills.values():
                for _, arguments in skill_files.example_calls(skill.text):
                    names = index.setdefault(str(arguments[PATH_KEY]), [])
                    if skill.name not in names:
                        names.append(skill.name)
            self._used_by = index
        return self._used_by.get(path, [])

    # ---------------------------------------------------------------- the call

    def batch(self, arguments: Mapping[str, Any]) -> Batch | None:
        """The calls of ``{"calls": [...]}``, each to be resolved as if it had
        come alone; ``None`` when the arguments are one call. The list, or a
        call in it, may come as JSON text."""
        if CALLS_KEY not in arguments:
            return None
        form = f'{{"{CALLS_KEY}": [{{"{PATH_KEY}": "<package>/<action>", ...}}, ...]}}'
        if len(arguments) > 1:
            raise ReticulaError(
                BAD_INPUT,
                f'"{CALLS_KEY}" stands alone: each call inside it has its own'
                f' "{PATH_KEY}" and arguments',
                hint=form,
            )
        calls = arguments[CALLS_KEY]
        repairs: list[str] = []

        def read(text: str, what: str) -> Any:
            try:
                value, repaired = lenient.loads(text)
            except ValueError as exc:
                raise ReticulaError(
                    BAD_INPUT, f"{what} is not JSON: {exc}", hint=form
                ) from exc
            if repaired:
                repairs.append(f"{what} ({', '.join(repaired)})")
            return value

        if isinstance(calls, str):
            calls = read(calls, f'"{CALLS_KEY}"')
        if isinstance(calls, list):
            calls = [
                read(one, f"call {n}") if isinstance(one, str) else one
                for n, one in enumerate(calls, 1)
            ]
        if (
            not isinstance(calls, list)
            or not calls
            or not all(isinstance(one, Mapping) for one in calls)
        ):
            raise ReticulaError(
                BAD_INPUT, f'"{CALLS_KEY}" is a list of one or more calls', hint=form
            )
        if len(calls) > MAX_CALLS:
            raise ReticulaError(
                BAD_INPUT,
                f"{len(calls)} calls in one; the limit is {MAX_CALLS}",
                hint="nothing was done; send them in smaller lists",
            )
        return Batch(calls, tuple(repairs))

    def resolve(self, tool: str, arguments: Mapping[str, Any]) -> Help | Bound:
        """What a call on ``tool`` asks for: help, or a checked call to run."""
        args = dict(arguments)
        if CALLS_KEY in args:
            raise ReticulaError(
                BAD_INPUT,
                f'a call inside "{CALLS_KEY}" is one call: it cannot hold'
                f' "{CALLS_KEY}" itself',
            )
        path = args.pop(PATH_KEY, None)
        if not isinstance(path, str) or not path.strip():
            raise ReticulaError(
                BAD_INPUT,
                'a call needs a "path": "<package>/<action>"',
                hint='the path "?" lists what is installed',
            )
        path = path.strip()
        if path.endswith("?"):
            return Help(self.help(path[:-1]))
        if path == SEARCH_PATH:
            return self._resolve_search(tool, args)
        parts = path.split("/")
        if len(parts) != 2 or not all(parts):
            raise ReticulaError(
                BAD_INPUT,
                f'a path is "<package>/<action>", not {path!r}',
                hint='the path "?" lists what is installed',
            )
        action = self.action(parts[0], parts[1])
        self._through(tool, action.path, action.tool)
        return self.bind(action, args)

    def _through(self, tool: str, path: str, right: str) -> None:
        if tool != right:
            raise ReticulaError(
                BAD_INPUT,
                f"{path} goes through the `{right}` tool, not `{tool}`",
                hint=f"nothing was done; send the same call with `{right}`",
            )

    def _resolve_search(self, tool: str, args: dict[str, Any]) -> Bound:
        """The one search: to the package that finds the kind ``t``, or,
        without ``t``, to every package whose search takes these arguments."""
        self._through(tool, SEARCH_PATH, TOOLS[READ])
        searchers = self.searchers()
        if not searchers:
            raise ReticulaError(NOT_FOUND, "nothing installed here can be searched")
        kind = args.get(KIND_KEY)
        if kind is None:
            bound, refusal = [], None
            for action in searchers:
                try:
                    bound.append(self._bind_search(action, args))
                except ReticulaError as exc:
                    refusal = refusal or exc
            if not bound and refusal is not None:
                raise refusal
        else:
            if not isinstance(kind, str) or not kind.strip():
                raise ReticulaError(
                    BAD_INPUT,
                    f'`{KIND_KEY}` is one kind, e.g. "note"',
                    hint="for several kinds send several calls: "
                    f'{{"{CALLS_KEY}": [{{"{PATH_KEY}": "{SEARCH_PATH}", "{KIND_KEY}":'
                    ' "note", "q": "..."}, {...}]}',
                )
            key = kind.strip().lower()
            chosen = [a for a in searchers if key in a.kinds] or [
                a for a in searchers if not a.kinds
            ]
            if not chosen:
                raise ReticulaError(
                    NOT_FOUND,
                    f"nothing installed here finds the kind {kind!r}",
                    hint="kinds: " + ", ".join(k for a in searchers for k in a.kinds),
                )
            bound = [self._bind_search(action, args) for action in chosen]
        return Bound(
            self,
            bound[0].action,
            bound[0].params,
            tuple(r for one in bound for r in one.repairs),
            tuple(bound[1:]),
        )

    def _bind_search(self, action: Action, args: Mapping[str, Any]) -> Bound:
        """``t`` chose the package; it is passed on only to a search that
        filters by it."""
        if KIND_KEY not in {p.name for p in action.params}:
            args = {k: v for k, v in args.items() if k != KIND_KEY}
        return self.bind(action, args)

    def bind(self, action: Action, args: Mapping[str, Any]) -> Bound:
        """The call with its arguments as the action's type hints want them,
        or ``BadInput`` naming every argument that is unknown, missing or of
        the wrong type."""
        known = {p.name: p for p in action.params}
        problems = [f"unknown argument `{name}`" for name in args if name not in known]
        out: dict[str, Any] = {}
        repairs = []
        for p in action.params:
            if p.name not in args:
                if p.required:
                    problems.append(f"`{p.name}` is missing")
                continue
            try:
                out[p.name], repaired = _validate(p, args[p.name])
                if repaired:
                    repairs.append(f"`{p.name}` ({', '.join(repaired)})")
            except ValidationError as exc:
                first = exc.errors(include_url=False)[0]
                problems.append(f"`{p.name}`: {first['msg']} ({p.type_text()})")
        if problems:
            raise ReticulaError(
                BAD_INPUT,
                f"{action.path}: " + "; ".join(problems),
                hint=f'{action.signature()}; the path "{action.path}?" explains them',
            )
        return Bound(self, action, out, tuple(repairs))

    # -------------------------------------------------------------------- help

    def help(self, path: str) -> str:
        """Help for a path without its question mark: everything installed,
        one package, one action, or one parameter of an action."""
        parts = [part for part in path.strip().split("/") if part]
        if not parts:
            return self._help_root()
        if parts[0] == SEARCH_PATH and len(parts) <= 2:
            return self._help_search(parts[1] if len(parts) == 2 else None)
        if len(parts) == 1:
            return self._help_package(self.package(parts[0]))
        action = self.action(parts[0], parts[1])
        if len(parts) == 2:
            return self._help_action(action)
        if len(parts) == 3:
            for p in action.params:
                if p.name == parts[2]:
                    return f"{action.path}/{p.name} {_param_text(p)}"
            raise ReticulaError(
                NOT_FOUND,
                f"{action.path} has no argument {parts[2]!r}",
                hint=action.signature(),
            )
        raise ReticulaError(
            BAD_INPUT,
            f"help goes as deep as <package>/<action>/<argument>?, not {path!r}",
        )

    def _help_root(self) -> str:
        lines = ["Packages installed here:"]
        lines += [
            f"- {p.name}: {p.doc.summary}"
            for p in sorted_by_name(self.packages)
            # the skills are named only where a plugin ships some
            if p.name != SKILL_PACKAGE or self.skills
        ]
        if self.searchers():
            lines.append(
                f'Search: the path "{SEARCH_PATH}" searches all of them; "{SEARCH_PATH}?"'
                " shows its arguments."
            )
        lines += [
            "",
            'A call is one tool and one JSON object: "path" is "<package>/<action>",'
            " every other key is an argument of that action.",
            "Tools: "
            + ", ".join(f"`{tool}` ({risk})" for risk, tool in TOOLS.items())
            + ". Each action goes through one of them.",
            f'Several calls at once: {{"{CALLS_KEY}": [{{...}}, {{...}}]}} holds up to'
            f" {MAX_CALLS} calls for one tool. Each runs on its own and all are"
            " answered together.",
            'next: "<package>/?" lists a package\'s actions; "<package>/<action>?"'
            " shows its arguments. A path ending in ? runs nothing.",
        ]
        return "\n".join(lines)

    def _help_package(self, package: Package) -> str:
        lines = [f"{package.name}: {package.doc.summary}"]
        for risk, tool in TOOLS.items():
            found = [a for a in sorted_by_name(package.actions) if a.risk == risk]
            if found:
                lines.append(f"through `{tool}`:")
                lines += [f"- {a.path}: {a.doc.summary}" for a in found]
        if package.search is not None:
            kinds = ", ".join(package.search.kinds) or "any kind"
            lines.append(f'found through the path "{SEARCH_PATH}": {kinds}')
        own = [s.name for s in self.skills.values() if s.package == package.name]
        if own:
            lines.append("skills: " + ", ".join(own))
        lines.append(f'next: "{package.name}/<action>?" shows an action\'s arguments')
        return "\n".join(lines)

    def _help_search(self, param: str | None) -> str:
        searchers = self.searchers()
        if not searchers:
            raise ReticulaError(NOT_FOUND, "nothing installed here can be searched")
        if param is not None:
            lines = [
                f"{SEARCH_PATH}/{p.name} for {a.package} {_param_text(p)}"
                for a in searchers
                for p in a.params
                if p.name == param
            ]
            if param == KIND_KEY:
                lines.insert(0, self._kinds_line(searchers))
            if not lines:
                raise ReticulaError(
                    NOT_FOUND,
                    f"{SEARCH_PATH} has no argument {param!r}",
                    hint="; ".join(a.signature() for a in searchers),
                )
            return "\n".join(lines)
        lines = [
            f"{SEARCH_PATH} (tool: {TOOLS[READ]}): one search over everything"
            f" installed. `{KIND_KEY}` names one kind and the package that finds it"
            f" answers; without `{KIND_KEY}` every package answers whose search takes"
            " the arguments given.",
            self._kinds_line(searchers),
            f'For several kinds send several calls: {{"{CALLS_KEY}": [{{"{PATH_KEY}":'
            f' "{SEARCH_PATH}", "{KIND_KEY}": "<kind>", "q": "..."}}, {{...}}]}}',
        ]
        for action in searchers:
            lines.append(f"[{action.package}] {action.doc.summary}")
            lines += self._action_lines(action)
        return "\n".join(lines)

    def _kinds_line(self, searchers: list[Action]) -> str:
        return "Kinds: " + "; ".join(
            f"{', '.join(a.kinds) if a.kinds else 'any other'} ({a.package})"
            for a in sorted(searchers, key=lambda a: (not a.kinds, a.package))
        )

    def _help_action(self, action: Action) -> str:
        lines = [f"{action.path} (tool: {action.tool}): {action.doc.summary}"]
        return "\n".join(lines + self._action_lines(action))

    def _action_lines(self, action: Action) -> list[str]:
        lines = []
        if action.doc.body:
            lines.append(action.doc.body)
        if action.kinds and not action.search:
            lines.append("Works on: " + ", ".join(action.kinds))
        if action.params:
            lines.append("Arguments:")
            lines += [_param_line(p) for p in action.params]
        else:
            lines.append("Arguments: none")
        if action.doc.returns:
            lines.append(f"Returns: {action.doc.returns}")
        if action.doc.example:
            lines.append(f"Example: {action.doc.example}")
        used = self.used_by(action.path)
        if used and not action.search:
            lines.append("Skills that use it: " + ", ".join(used))
        return lines


def label(arguments: Mapping[str, Any]) -> str:
    """What a call of a batch is called in the report: its path."""
    path = arguments.get(PATH_KEY)
    return path.strip() if isinstance(path, str) and path.strip() else "(no path)"


def report(answers: list[tuple[str, str]]) -> str:
    """The answers of a batch as one text: (label, answer) in the order sent."""
    failed = [n for n, (_, text) in enumerate(answers, 1) if text.startswith("[error:")]
    head = f"{len(answers)} calls, each on its own: {len(answers) - len(failed)} ok"
    if failed:
        head += (
            f", {len(failed)} failed ({', '.join(map(str, failed))})."
            " A failed call did not stop or undo the others."
        )
    else:
        head += "."
    parts = [head]
    parts += [f"[{n}] {name}\n{text}" for n, (name, text) in enumerate(answers, 1)]
    return "\n\n".join(parts)


def repaired(repairs: tuple[str, ...], answer: str) -> str:
    """An answer led by what was repaired to read the call, if anything was."""
    if not repairs:
        return answer
    return (
        f"note: JSON sent as text was repaired: {'; '.join(repairs)}."
        " Check that the call below did what you meant.\n" + answer
    )


def sorted_by_name(things: Mapping[str, Any]) -> list[Any]:
    return [things[name] for name in sorted(things)]


def _param_text(p: Param) -> str:
    need = "required" if p.required else f"default {json.dumps(p.default)}"
    return f"({p.type_text()}; {need}): {p.text}".rstrip()


def _param_line(p: Param) -> str:
    return f"- {p.name} {_param_text(p)}"


def _validate(p: Param, value: Any) -> tuple[Any, tuple[str, ...]]:
    """The value as the hint wants it, and what was repaired to read it."""
    try:
        return p.adapter.validate_python(value), ()
    except ValidationError:
        # A list or an object sent as its JSON text, perhaps not quite JSON.
        if not (isinstance(value, str) and value.lstrip()[:1] in ("[", "{")):
            raise
        try:
            parsed, repairs = lenient.loads(value)
        except ValueError:
            pass
        else:
            return p.adapter.validate_python(parsed), repairs
        raise


def build_registry() -> Registry:
    """The registry of a running server: the skill package, which is core's,
    and every plugin installed under the entry point group."""
    registry = Registry()
    registry.register(SKILL_PACKAGE, Skills)
    registry.load_entry_points()
    return registry
