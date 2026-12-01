"""How a reply names a follow-up call: the tool and its JSON, as an assistant
sends it.

``call("link", ref="3f9a2c", to="<hub>")`` gives
``create {"path": "reticula/link", "ref": "3f9a2c", "to": "<hub>"}``, and
``call("search", q="dog")`` gives ``search {"q": "dog"}``. Every
``next:`` line and every hint of an error that names a call is written with
it, so there is one form, the form of the skills and of the help. A value in
angle brackets is a blank for the assistant to fill.

The tool of an action is read off its tag (``plugins/reticula``) when a
call is named: nothing repeats it here.
"""

from __future__ import annotations

import json
from typing import Any

SEARCH = "search"


def tool(action: str) -> str:
    """The tool an action of the shipped plugin goes through, as its tag
    says. The plugin is imported here, when it is asked for: it imports the
    lanes' handlers, which import this module. So a call that is not the
    search is named inside a function, never where a module is loaded."""
    if action == SEARCH:
        return SEARCH  # the dispatcher's own tool, and no path of the plugin
    from mcp_dispatch.tags import TAG_ATTR

    from reticula_mcp.plugins.reticula import Reticula

    tagged = getattr(getattr(Reticula, action, None), TAG_ATTR, None)
    if tagged is None:
        raise KeyError(f"reticula has no action {action!r}")
    return str(tagged.tool)


def call(action: str, /, **args: Any) -> str:
    """The call as text: ``<tool> {"path": ..., <arguments>}``. The search
    is a tool of its own and takes no path: ``search {<arguments>}``."""
    if action != SEARCH:
        args = {"path": f"reticula/{action}", **args}
    return f"{tool(action)} " + json.dumps(args, ensure_ascii=False)


def guide(name: str = "<name>") -> str:
    """The call that reads a how-to guide (a skill of an installed plugin)."""
    return "get " + json.dumps({"path": "skill/get", "name": name})


def cut(text: str, limit: int = 100) -> str:
    """One line of a person's text for use as an argument of a named call:
    whitespace collapsed, cut at ``limit``."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"
