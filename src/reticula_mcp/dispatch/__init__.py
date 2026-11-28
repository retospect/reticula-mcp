"""One dispatcher behind a few tools: paths, plugins, help by reflection.

A plugin author needs :class:`Plugin`, :func:`action`, :func:`searches`,
:class:`Call` and the risk levels. The server needs :func:`build_registry` and
:meth:`Registry.resolve`.
"""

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
    READ,
    SHARE,
    TOOLS,
    Call,
    Plugin,
    action,
    searches,
)

__all__ = [
    "CREATE",
    "DESTROY",
    "GROUP",
    "READ",
    "SHARE",
    "TOOLS",
    "Action",
    "Bound",
    "Call",
    "Help",
    "Plugin",
    "Registry",
    "action",
    "build_registry",
    "searches",
]
