"""Skills: how-to guides a plugin ships beside its code, and the package that
reads them.

A skill says which paths to call, in which order and why. It holds no
parameter lists: those come from the actions' signatures and docstrings
(registry.py). Every example call in a skill has one shape, the tool followed
by its JSON, so they can be found and checked against the signatures.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from reticula_mcp.dispatch.errors import NOT_FOUND, DispatchError
from reticula_mcp.dispatch.tags import (
    CREATE,
    DESTROY,
    GET,
    SEARCH,
    SHARE,
    Plugin,
    action,
    searches,
)

#: the tools whose calls are looked for in a text unless a registry says
#: which it has (``Registry.example_calls``)
STANDARD_NAMES = (GET, CREATE, DESTROY, SHARE, SEARCH)
_WORD_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Skill:
    name: str
    package: str
    title: str
    text: str


def load(package: str, directory: Path) -> list[Skill]:
    """The ``*.md`` files of a directory; the first heading is the title."""
    out = []
    for file in sorted(directory.glob("*.md")):
        text = file.read_text(encoding="utf-8").strip()
        first = text.splitlines()[0] if text else ""
        title = first.lstrip("# ").strip() if first.startswith("#") else file.stem
        out.append(Skill(file.stem, package, title, text))
    return out


@lru_cache(maxsize=32)
def _call_re(tools: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(rf"\b({'|'.join(map(re.escape, tools))}) (?=\{{)")


def example_calls(
    text: str, tools: Iterable[str] = STANDARD_NAMES
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every ``<tool> {...json...}`` in a text, as (tool, arguments).

    What follows a tool's name and an opening brace must be a JSON object: a
    call with its ``path`` (the search tool takes none), or ``calls``, a list
    of such objects, which gives one example per call. Anything else raises
    ``ValueError``, so a broken example fails the build and is not skipped.
    """
    decoder = json.JSONDecoder()
    for found in _call_re(tuple(tools)).finditer(text):
        tool = found.group(1)
        try:
            value, _ = decoder.raw_decode(text, found.end())
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"the example after {tool!r} is not JSON: "
                f"{text[found.start() : found.start() + 80]!r}"
            ) from exc
        # several calls in one: each is an example of its own
        for one in value.get("calls", [value]):
            if tool != SEARCH and "path" not in one:
                raise ValueError(f"an example call has no path: {one!r}")
            yield tool, one


_LIST_DOC = """List every how-to guide installed here.

Returns:
    One line per guide: its name, the package it came with and its title.

Example:
    {read} {{"path": "skill/list"}}
"""

_GET_DOC = """Read one how-to guide.

Args:
    name: The guide's name, as `skill/list` shows it, e.g. "remember-and-find".

Returns:
    The guide's text. Its example calls are checked against the actions.

Example:
    {read} {{"path": "skill/get", "name": "remember-and-find"}}
"""


def skills_plugin(read: str) -> type[Plugin]:
    """The skill package of a host whose reading tool is called ``read``."""
    read_one = f'next: {read} {{"path": "skill/get", "name": "<name>"}} reads one'
    list_all = f'{read} {{"path": "skill/list"}}'

    class Skills(Plugin):
        """How-to guides: which calls to make for a task, in which order, and why."""

        @action(read)
        def list(self, call: Any) -> str:
            skills = self.registry.skills
            if not skills:
                return "No skills are installed here."
            lines = [f"- {s.name} ({s.package}): {s.title}" for s in skills.values()]
            return "\n".join([*lines, read_one])

        list.__doc__ = _LIST_DOC.format(read=read)

        @action(read)
        def get(self, call: Any, *, name: str) -> str:
            skill = self.registry.skills.get(name.strip().lower())
            if skill is None:
                raise DispatchError(
                    NOT_FOUND,
                    f"no skill is called {name!r}",
                    hint=f"{list_all} lists them",
                )
            return skill.text

        get.__doc__ = _GET_DOC.format(read=read)

        @searches(kinds=["skill"])
        def search(self, call: Any, *, q: str, limit: int = 5) -> str:
            """Find the how-to guides for a task, by its words.

            Args:
                q: The task in plain words, e.g. "share a hub with a colleague".
                limit: How many guides at most, e.g. 3.

            Returns:
                The best matches, one line each: name, package and title.

            Example:
                search {"t": "skill", "q": "delete a note"}
            """
            words = set(_WORD_RE.findall(q.lower()))
            scored = []
            for skill in self.registry.skills.values():
                title = set(_WORD_RE.findall(f"{skill.name} {skill.title}".lower()))
                body = set(_WORD_RE.findall(skill.text.lower()))
                score = 3 * len(words & title) + len(words & body)
                if score:
                    scored.append((score, skill))
            if not scored:
                return f"No skill matches.\nnext: {list_all} lists them all"
            scored.sort(key=lambda pair: (-pair[0], pair[1].name))
            lines = [
                f"- {s.name} ({s.package}): {s.title}"
                for _, s in scored[: max(1, limit)]
            ]
            return "\n".join([*lines, read_one])

    return Skills
