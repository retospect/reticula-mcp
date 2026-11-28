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
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reticula_mcp.dispatch.tags import READ, TOOLS, Call, Plugin, action, searches
from reticula_mcp.errors import NOT_FOUND, ReticulaError

_CALL_RE = re.compile(rf"\b({'|'.join(TOOLS.values())}) (?=\{{)")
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


def example_calls(text: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every ``<tool> {...json...}`` in a text, as (tool, arguments).

    What follows a tool name and an opening brace must be a JSON object with a
    ``path``, or with ``calls``, a list of such objects, which gives one
    example per call: anything else raises ``ValueError``, so a broken example fails
    the build and is not skipped.
    """
    decoder = json.JSONDecoder()
    for found in _CALL_RE.finditer(text):
        try:
            value, _ = decoder.raw_decode(text, found.end())
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"the example after {found.group(1)!r} is not JSON: "
                f"{text[found.start() : found.start() + 80]!r}"
            ) from exc
        # several calls in one: each is an example of its own
        for one in value.get("calls", [value]):
            if "path" not in one:
                raise ValueError(f"an example call has no path: {one!r}")
            yield found.group(1), one


class Skills(Plugin):
    """How-to guides: which calls to make for a task, in which order, and why."""

    @action(READ)
    def list(self, call: Call) -> str:
        """List every how-to guide installed here.

        Returns:
            One line per guide: its name, the package it came with and its title.

        Example:
            get {"path": "skill/list"}
        """
        skills = call.registry.skills
        if not skills:
            return "No skills are installed here."
        lines = [f"- {s.name} ({s.package}): {s.title}" for s in skills.values()]
        lines.append('next: get {"path": "skill/get", "name": "<name>"} reads one')
        return "\n".join(lines)

    @action(READ)
    def get(self, call: Call, *, name: str) -> str:
        """Read one how-to guide.

        Args:
            name: The guide's name, as `skill/list` shows it, e.g. "remember-and-find".

        Returns:
            The guide's text. Its example calls are checked against the actions.

        Example:
            get {"path": "skill/get", "name": "remember-and-find"}
        """
        skill = call.registry.skills.get(name.strip().lower())
        if skill is None:
            raise ReticulaError(
                NOT_FOUND,
                f"no skill is called {name!r}",
                hint='get {"path": "skill/list"} lists them',
            )
        return skill.text

    @searches(kinds=["skill"])
    def search(self, call: Call, *, q: str, limit: int = 5) -> str:
        """Find the how-to guides for a task, by its words.

        Args:
            q: The task in plain words, e.g. "share a hub with a colleague".
            limit: How many guides at most, e.g. 3.

        Returns:
            The best matches, one line each: name, package and title.

        Example:
            get {"path": "search", "t": "skill", "q": "delete a note"}
        """
        words = set(_WORD_RE.findall(q.lower()))
        scored = []
        for skill in call.registry.skills.values():
            title = set(_WORD_RE.findall(f"{skill.name} {skill.title}".lower()))
            body = set(_WORD_RE.findall(skill.text.lower()))
            score = 3 * len(words & title) + len(words & body)
            if score:
                scored.append((score, skill))
        if not scored:
            return 'No skill matches.\nnext: get {"path": "skill/list"} lists them all'
        scored.sort(key=lambda pair: (-pair[0], pair[1].name))
        lines = [
            f"- {s.name} ({s.package}): {s.title}" for _, s in scored[: max(1, limit)]
        ]
        lines.append('next: get {"path": "skill/get", "name": "<name>"} reads one')
        return "\n".join(lines)
