"""The ``reticula`` package: notes, hubs and the account, as actions.

The actions are the lanes' handlers themselves, each tagged where it is
defined: ``content/handlers.py``, ``graph/handlers.py`` and
``search/handlers.py``. Their signatures are what an assistant sends and
their docstrings what an assistant reads (``reticula/<action>?``); see
``uv run mcp-dispatch guide`` and
``agent_instructions/write-a-published-method.md``.
"""

from __future__ import annotations

from mcp_dispatch import Plugin

from reticula_mcp.content import handlers as content_handlers
from reticula_mcp.graph import handlers as graph_handlers
from reticula_mcp.search import handlers as search_handlers


class Reticula(Plugin):
    """Notes and hubs: the person's long-term memory, and the hubs they share."""

    modules = (content_handlers, graph_handlers, search_handlers)
