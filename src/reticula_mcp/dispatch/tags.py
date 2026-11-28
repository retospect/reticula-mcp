"""What a plugin author imports: the tag, the parent class, the per-call context.

A plugin is a class deriving from :class:`Plugin`. A method is published, as an
action, only if it carries :func:`action`; every other method is internal. An
action is ``def name(self, call: Call, *, <typed parameters>) -> str``. One
method may carry :func:`searches` instead: the package's part of the search.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

from reticula_mcp.accounts import Account
from reticula_mcp.db.pool import Conn

if TYPE_CHECKING:
    from reticula_mcp.dispatch.registry import Registry

READ = "read"
CREATE = "create"
DESTROY = "destroy"
SHARE = "share"

#: risk level -> the tool its actions are called through
TOOLS = {READ: "get", CREATE: "create", DESTROY: "destroy", SHARE: "share"}

TAG_ATTR = "__reticula_action__"

F = TypeVar("F", bound=Callable[..., Any])


@dataclass(frozen=True)
class Tag:
    risk: str
    kinds: tuple[str, ...]
    search: bool = False  # the package's part of the one search, not a path


def action(risk: str, kinds: Sequence[str] = ()) -> Callable[[F], F]:
    """Publish a method as an action of its plugin.

    ``risk`` is the risk level (READ, CREATE, DESTROY or SHARE) and decides the
    tool the action is called through. ``kinds`` names the kinds of node the
    action works on, as strings; empty means any.
    """
    if risk not in TOOLS:
        raise ValueError(f"unknown risk level {risk!r}; one of {', '.join(TOOLS)}")
    if isinstance(kinds, str):
        raise TypeError("kinds is a list of kind names, not one string")

    def tag(fn: F) -> F:
        setattr(fn, TAG_ATTR, Tag(risk, tuple(kinds)))
        return fn

    return tag


def searches(kinds: Sequence[str] = ()) -> Callable[[F], F]:
    """Make a method its package's part of the one search (the path ``search``).

    ``kinds`` names the kinds it finds: a search with ``t`` set to one of them
    comes here. Empty means every kind no other package names. The method is
    not an action of its own: there is one way to search. It takes ``q`` and
    whatever else it offers; ``t`` reaches it only if it has that argument.
    """
    if isinstance(kinds, str):
        raise TypeError("kinds is a list of kind names, not one string")

    def tag(fn: F) -> F:
        setattr(fn, TAG_ATTR, Tag(READ, tuple(kinds), search=True))
        return fn

    return tag


@dataclass(frozen=True)
class Call:
    """What the dispatcher adds to every call; the caller never supplies it.

    ``conn`` is inside the one transaction of the call, which the dispatcher's
    caller owns: an action never commits or rolls back.
    """

    conn: Conn
    viewer: Account
    registry: Registry


class Plugin:
    """Parent of every plugin: a namespace for a package's actions.

    One instance is made when the server starts and serves every caller, so it
    holds nothing about any call. Skills are markdown files in ``skills/``
    beside the module that defines the class.
    """

    @classmethod
    def skills_dir(cls) -> Path | None:
        found = Path(inspect.getfile(cls)).parent / "skills"
        return found if found.is_dir() else None
