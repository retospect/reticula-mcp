#!/usr/bin/env python
"""Regenerate tests/contract/: the tools an MCP client sees and the paths
behind them. Run after a deliberate change to an action's arguments:

    uv run python scripts/gen_contract.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_dispatch import Action, Registry, mcp_tools

from reticula_mcp import host

HERE = Path(__file__).resolve().parent.parent / "tests" / "contract"


def plain(schema: dict[str, Any]) -> dict[str, Any]:
    """Names and types, what a client depends on; not the prose."""
    properties = {
        name: {k: v for k, v in declared.items() if k != "description"}
        for name, declared in schema.get("properties", {}).items()
    }
    return {**schema, "properties": properties}


def action_contract(registry: Registry) -> dict[str, Any]:
    """Retain the public API snapshot independently of dispatch's checks."""

    def describe(action: Action) -> dict[str, Any]:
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

    by_path = {
        action.path: describe(action)
        for action in sorted(registry.actions(), key=lambda a: a.path)
    }
    by_path["search"] = {a.package: describe(a) for a in registry.searchers()}
    return by_path


def main() -> None:
    registry = host.build_registry()
    tools = {
        tool.name: {
            "schema": plain(mcp_tools.schema(tool, example_path=host.EXAMPLE_PATH)),
            "annotations": mcp_tools.hints(tool),
        }
        for tool in mcp_tools.listed(registry)
    }
    for name, value in (
        ("tools.json", tools),
        ("actions.json", action_contract(registry)),
    ):
        text = json.dumps(value, indent=1, ensure_ascii=False) + "\n"
        (HERE / name).write_text(text, encoding="utf-8")
        print(f"wrote {HERE / name}")


if __name__ == "__main__":
    main()
