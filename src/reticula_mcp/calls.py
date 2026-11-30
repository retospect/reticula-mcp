"""How a reply names a follow-up call: the tool and its JSON, as an assistant
sends it.

``call("link", ref="3f9a2c", to="<hub>")`` gives
``create {"path": "reticula/link", "ref": "3f9a2c", "to": "<hub>"}``, and
``call("search", q="dog")`` gives ``search {"q": "dog"}``. Every
``next:`` line and every hint of an error that names a call is written with
it, so there is one form, the form of the skills and of the help. A value in
angle brackets is a blank for the assistant to fill.

``TOOLS`` repeats what the plugin's tags say (``plugins/reticula``); a test
compares the two. It stands here so that a lane's handler can name a call
without loading the dispatcher.
"""

from __future__ import annotations

import json
from typing import Any

SEARCH = "search"

#: action -> the tool it goes through
TOOLS = {
    "start": "get",
    "profile": "get",
    "get": "get",
    "access": "get",
    SEARCH: "search",
    "put": "create",
    "edit": "create",
    "link": "create",
    "rename": "create",
    "delete": "destroy",
    "share": "share",
}


def call(action: str, /, **args: Any) -> str:
    """The call as text: ``<tool> {"path": ..., <arguments>}``. The search
    is a tool of its own and takes no path: ``search {<arguments>}``."""
    if action != SEARCH:
        args = {"path": f"reticula/{action}", **args}
    return f"{TOOLS[action]} " + json.dumps(args, ensure_ascii=False)


def guide(name: str = "<name>") -> str:
    """The call that reads a how-to guide (a skill of an installed plugin)."""
    return "get " + json.dumps({"path": "skill/get", "name": name})


def cut(text: str, limit: int = 100) -> str:
    """One line of a person's text for use as an argument of a named call:
    whitespace collapsed, cut at ``limit``."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"
