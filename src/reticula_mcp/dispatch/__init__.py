"""One dispatcher behind a few tools: paths, plugins, help by reflection.

A plugin author needs :class:`Plugin`, :func:`action`, :func:`searches` and
the names of the tools. A host needs :class:`Tool` or :func:`standard_tools`,
:func:`build_registry` and :meth:`Registry.resolve`.
"""

from reticula_mcp.dispatch.errors import BAD_INPUT, NOT_FOUND, DispatchError
from reticula_mcp.dispatch.registry import (
    GROUP,
    Action,
    Bound,
    Help,
    Registry,
    build_registry,
)
from reticula_mcp.dispatch.tags import (
    CREATE,
    DESTROY,
    GET,
    SEARCH,
    SHARE,
    Plugin,
    Tool,
    action,
    searches,
    standard_tools,
)

__all__ = [
    "BAD_INPUT",
    "CREATE",
    "DESTROY",
    "GET",
    "GROUP",
    "NOT_FOUND",
    "SEARCH",
    "SHARE",
    "Action",
    "Bound",
    "DispatchError",
    "Help",
    "Plugin",
    "Registry",
    "Tool",
    "action",
    "build_registry",
    "searches",
    "standard_tools",
]
