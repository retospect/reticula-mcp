#!/usr/bin/env python
"""Regenerate tests/contract/: the tools an MCP client sees and the paths
behind them. Run after a deliberate change to an action's arguments:

    uv run python scripts/gen_contract.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reticula_mcp.dispatch import TOOLS, build_registry, mcp_tools

HERE = Path(__file__).resolve().parent.parent / "tests" / "contract"


def plain(schema: dict[str, Any]) -> dict[str, Any]:
    """Names and types, what a client depends on; not the prose."""
    properties = {
        name: {k: v for k, v in declared.items() if k != "description"}
        for name, declared in schema.get("properties", {}).items()
    }
    return {**schema, "properties": properties}


def main() -> None:
    tools = {
        name: {"schema": plain(mcp_tools.SCHEMA), "annotations": mcp_tools.hints(risk)}
        for risk, name in TOOLS.items()
    }
    for name, value in (
        ("tools.json", tools),
        ("actions.json", build_registry().contract()),
    ):
        text = json.dumps(value, indent=1, ensure_ascii=False) + "\n"
        (HERE / name).write_text(text, encoding="utf-8")
        print(f"wrote {HERE / name}")


if __name__ == "__main__":
    main()
