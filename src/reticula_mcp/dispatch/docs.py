"""Google-style docstrings, read into the parts the help prints.

Only the docstring is read, never a comment: what an action's author writes
in a comment block below the docstring cannot reach an assistant.
"""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass, field

_SECTIONS = {
    "Args:": "args",
    "Returns:": "returns",
    "Example:": "example",
    "Examples:": "example",
}
_ARG_RE = re.compile(r"^(\*{0,2}\w+)\s*(?:\([^)]*\))?:\s*(.*)$")


@dataclass(frozen=True)
class Doc:
    summary: str = ""
    body: str = ""
    args: dict[str, str] = field(default_factory=dict)
    returns: str = ""
    example: str = ""


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _args(lines: list[str]) -> dict[str, str]:
    """One entry per parameter; a deeper-indented line continues the entry."""
    out: dict[str, str] = {}
    lines = [line for line in lines if line.strip()]
    if not lines:
        return out
    base = min(_indent(line) for line in lines)
    name: str | None = None
    for line in lines:
        found = _ARG_RE.match(line.strip()) if _indent(line) == base else None
        if found:
            name = found.group(1).lstrip("*")
            out[name] = found.group(2).strip()
        elif name is not None:
            out[name] = f"{out[name]} {line.strip()}".strip()
    return out


def parse(text: str | None) -> Doc:
    lines = inspect.cleandoc(text or "").splitlines()
    parts: dict[str, list[str]] = {"head": []}
    current = "head"
    for line in lines:
        section = _SECTIONS.get(line.strip()) if _indent(line) == 0 else None
        if section:
            current = section
            parts.setdefault(current, [])
        else:
            parts[current].append(line)
    head = "\n".join(parts["head"]).strip()
    summary, _, body = head.partition("\n\n")
    return Doc(
        summary=" ".join(summary.split()),
        body="\n".join(" ".join(p.split()) for p in body.split("\n\n")).strip(),
        args=_args(parts.get("args", [])),
        returns=" ".join(" ".join(parts.get("returns", [])).split()),
        example=inspect.cleandoc("\n".join(parts.get("example", []))).strip(),
    )
